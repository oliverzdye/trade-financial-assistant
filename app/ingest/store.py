"""采集存储：来源 / 任务 / 文档（原始+解析分离）/ 去重 / 变化检测 / 审核关联。"""
import os
import re
import json
import hashlib
import datetime as dt
import threading
from .. import config, database as db

_now = lambda: dt.datetime.now().isoformat(timespec="seconds")
_WRITE_LOCK = threading.RLock()


def init_ingest():
    conn = db.get_conn()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS ingest_sources (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, kind TEXT NOT NULL,
        domain TEXT NOT NULL, list_url TEXT, adapter TEXT NOT NULL,
        enabled INTEGER DEFAULT 1, frequency INTEGER DEFAULT 86400, concurrency INTEGER DEFAULT 2,
        timeout INTEGER DEFAULT 20, retries INTEGER DEFAULT 3, verified INTEGER DEFAULT 0,
        last_run TEXT, last_status TEXT, fail_reason TEXT);
    CREATE TABLE IF NOT EXISTS ingest_jobs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, source_id INTEGER, kind TEXT, status TEXT DEFAULT 'pending',
        progress INTEGER DEFAULT 0, success INTEGER DEFAULT 0, failed INTEGER DEFAULT 0,
        fail_reason TEXT, started_at TEXT, finished_at TEXT, created_at TEXT);
    CREATE TABLE IF NOT EXISTS ingest_documents (
        id INTEGER PRIMARY KEY AUTOINCREMENT, source_id INTEGER, url TEXT NOT NULL,
        url_hash TEXT NOT NULL, content_hash TEXT NOT NULL, source_kind TEXT,
        title TEXT, doc_no TEXT, issuer TEXT, author TEXT, journal TEXT, volume TEXT, pages TEXT, doi TEXT,
        publish_date TEXT, file_date TEXT, effective_date TEXT,
        snapshot_path TEXT, content_text TEXT, content_md TEXT,
        extractor TEXT, extractor_version TEXT, parse_warnings TEXT,
        status TEXT DEFAULT 'new', related_topic TEXT, related_project TEXT,
        version INTEGER DEFAULT 1, is_latest INTEGER DEFAULT 1, created_at TEXT, reviewed_at TEXT);
    CREATE INDEX IF NOT EXISTS idx_docs_urlhash ON ingest_documents(url_hash);
    CREATE INDEX IF NOT EXISTS idx_docs_status ON ingest_documents(status);
    """)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(ingest_documents)").fetchall()}
    for col in ("labels", "taxpolicy", "abolishdate", "level"):
        if col not in cols:
            conn.execute(f"ALTER TABLE ingest_documents ADD COLUMN {col} TEXT DEFAULT ''")
    conn.commit()


# ---------- 去重与变化检测 ----------
def normalize_url(url: str) -> str:
    u = (url or "").strip()
    u = re.sub(r"#.*$", "", u)
    u = re.sub(r"\?utm_[^&]*&?", "?", u).rstrip("?&")
    return u


def _hash(s: str) -> str:
    return hashlib.sha256((s or "").encode("utf-8")).hexdigest()


def url_hash(url: str) -> str:
    return _hash(normalize_url(url))


def content_hash(raw: bytes | str) -> str:
    return _hash(raw if isinstance(raw, str) else raw.hex())


# ---------- 来源 ----------
def seed_sources():
    init_ingest()
    conn = db.get_conn()
    defaults = [
        ("国家税务总局法规库", "gov", "fgk.chinatax.gov.cn", "https://fgk.chinatax.gov.cn/", "gov_fgk", 1),
        ("财政部会计准则与实施解释", "gov", "kjs.mof.gov.cn", "accounting", "catalog", 1),
        ("外汇局货物贸易管理与解读", "gov", "www.safe.gov.cn", "treasury", "catalog", 1),
        ("税务与加工贸易定向原文", "gov", "www.chinatax.gov.cn", "tax", "catalog", 1),
        ("国资监管原文与官方转载", "gov", "sasac.gov.cn", "sasac", "catalog", 1),
        ("毕马威研发费用专题解读", "firm", "kpmg.com", "firm", "catalog", 1),
        ("巨潮企业公开披露", "disclosure", "static.cninfo.com.cn", "disclosure", "catalog", 1),
        ("注册会计师公开期刊", "journal", "www.cicpa.org.cn", "journal", "catalog", 1),
        *((f"财政部会计司{name}", "gov", "kjs.mof.gov.cn", url, "policy_list", 1)
          for url, name in config.ACCOUNTING_POLICY_LISTS.items()),
        ("外汇局政策法规", "gov", "www.safe.gov.cn", "https://www.safe.gov.cn/safe/zcfg/index.html", "policy_list", 1),
        ("司法部规章库（国资监管）", "gov", "www.moj.gov.cn", "https://www.moj.gov.cn/pub/sfbgw/flfggz/flfggzbmgz/index.html", "policy_list", 1),
    ]
    for name, kind, domain, url, adapter, verified in defaults:
        conn.execute(
            "INSERT INTO ingest_sources (name, kind, domain, list_url, adapter, verified) "
            "SELECT ?,?,?,?,?,? WHERE NOT EXISTS (SELECT 1 FROM ingest_sources WHERE name=?)",
            (name, kind, domain, url, adapter, verified, name))
    conn.commit()


def list_sources():
    return [dict(r) for r in db.get_conn().execute("SELECT * FROM ingest_sources ORDER BY id").fetchall()]


def set_source(rid, **kw):
    sets, vals = [], []
    for k in ("enabled", "frequency", "concurrency", "timeout", "retries", "verified"):
        if k in kw and kw[k] is not None:
            sets.append(f"{k}=?"); vals.append(kw[k])
    if not sets:
        return
    vals.append(rid)
    db.get_conn().execute(f"UPDATE ingest_sources SET {','.join(sets)} WHERE id=?", vals)
    db.get_conn().commit()


def get_enabled_sources():
    return [dict(r) for r in db.get_conn().execute(
        "SELECT * FROM ingest_sources WHERE enabled=1").fetchall()]


# ---------- 任务 ----------
def create_job(source_id, kind):
    cur = db.get_conn().execute(
        "INSERT INTO ingest_jobs (source_id, kind, status, created_at) VALUES (?,?, 'running', ?)",
        (source_id, kind, _now()))
    db.get_conn().commit()
    return cur.lastrowid


def update_job(jid, **kw):
    sets, vals = [], []
    for k in ("status", "progress", "success", "failed", "fail_reason", "finished_at"):
        if k in kw and kw[k] is not None:
            sets.append(f"{k}=?"); vals.append(kw[k])
    if not sets:
        return
    vals.append(jid)
    db.get_conn().execute(f"UPDATE ingest_jobs SET {','.join(sets)} WHERE id=?", vals)
    if kw.get('finished_at'):
        db.get_conn().execute("UPDATE ingest_sources SET last_run=?,last_status=?,fail_reason=? WHERE id=(SELECT source_id FROM ingest_jobs WHERE id=?)",
                             (kw['finished_at'], kw.get('status'), kw.get('fail_reason', ''), jid))
    db.get_conn().commit()


def list_jobs(limit=50):
    return [dict(r) for r in db.get_conn().execute(
        "SELECT * FROM ingest_jobs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]


# ---------- 文档（去重 + 快照 + 变化检测） ----------
def _snapshot(source_kind: str, url: str, raw: bytes) -> str | None:
    try:
        os.makedirs(config.INGEST_SNAPSHOT_DIR, exist_ok=True)
        ext = ".pdf" if raw.startswith(b"%PDF") else ".html"
        fn = f"{url_hash(url)}-{content_hash(raw)[:16]}{ext}"
        path = os.path.join(config.INGEST_SNAPSHOT_DIR, fn)
        import tempfile
        with tempfile.NamedTemporaryFile(dir=config.INGEST_SNAPSHOT_DIR, delete=False) as f:
            f.write(raw)
            temporary = f.name
        os.replace(temporary, path)
        return path
    except OSError as e:
        print(f"[ingest] snapshot save failed: {e}")
        return None


def save_document(source_id, source_kind, url, raw: bytes, meta: dict, extractor="", extractor_version="") -> dict:
    """去重入库：同 URL 同内容 → 跳过；同 URL 不同内容 → 新版本并保留历史。

    空内容不入库：避免产生 0 字节快照与恒等的内容哈希（旧缺陷会让变化检测失效）。
    """
    if not raw or not (meta.get("content_text") or meta.get("content_md") or "").strip():
        raise ValueError("原始文件或解析正文为空，不登记为成功")
    uh, ch = url_hash(url), content_hash(raw)
    with _WRITE_LOCK:
        conn = db.get_conn()
        row = conn.execute("SELECT * FROM ingest_documents WHERE url_hash=? ORDER BY id DESC LIMIT 1",
                           (uh,)).fetchone()
        # Ignore navigation/style/nonce changes; keep metadata changes as real versions.
        identity_fields = ('title', 'doc_no', 'issuer', 'author', 'journal', 'pages',
                           'publish_date', 'file_date', 'effective_date')
        same_body = row and re.sub(r'\s+', ' ', row['content_text'] or '').strip() == re.sub(r'\s+', ' ', meta.get('content_text') or meta.get('content_md') or '').strip()
        if same_body and all((row[k] or '') == (meta.get(k) or '') for k in identity_fields):
            return {"skipped": True, "reason": "duplicate", "doc_id": row["id"]}
        new_version = (row["version"] + 1) if row else 1
        snap = _snapshot(source_kind, url, raw)
        if not snap:
            raise ValueError("原文快照保存失败，不登记为成功")
        if row:
            conn.execute("UPDATE ingest_documents SET is_latest=0 WHERE url_hash=?", (uh,))
        warnings = json.dumps(meta.get("parse_warnings", []), ensure_ascii=False)
        cur = conn.execute(
            """INSERT INTO ingest_documents
        (source_id, url, url_hash, content_hash, source_kind, title, doc_no, issuer, author,
         journal, volume, pages, doi, publish_date, file_date, effective_date, snapshot_path,
         content_text, content_md, extractor, extractor_version, parse_warnings, status, version, is_latest,
         created_at, labels, taxpolicy, abolishdate, level)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'new',?,1,?,?,?,?,?)""",
            (source_id, url, uh, ch, source_kind, meta.get("title"), meta.get("doc_no"), meta.get("issuer"),
             meta.get("author"), meta.get("journal"), meta.get("volume"), meta.get("pages"), meta.get("doi"),
             meta.get("publish_date"), meta.get("file_date"), meta.get("effective_date"), snap,
             meta.get("content_text"), meta.get("content_md"), extractor, extractor_version, warnings,
             new_version, _now(), meta.get("labels") or "", meta.get("taxpolicy") or "",
             meta.get("abolishdate") or "", meta.get("level") or ""))
        conn.commit()
        return {"skipped": False, "doc_id": cur.lastrowid}


# ---------- 审核队列与关联 ----------
def list_documents(status=None, limit=100, include_sensitive=True, *, by_publication=False, by_review=False):
    fields = """id, source_id, url, url_hash, content_hash, source_kind, title, doc_no,
        issuer, author, journal, volume, pages, doi, publish_date, file_date,
        effective_date, extractor, extractor_version, parse_warnings, status,
        related_topic, related_project, version, is_latest, created_at, reviewed_at,
        LENGTH(COALESCE(content_text, content_md, '')) AS body_length"""
    if include_sensitive:
        fields += ", snapshot_path, content_text, content_md"
    sql = f"SELECT {fields} FROM ingest_documents AS doc WHERE "
    if status == "approved":
        sql += """NOT EXISTS (
            SELECT 1 FROM ingest_documents AS newer
            WHERE newer.url_hash=doc.url_hash AND newer.id>doc.id AND newer.status='approved'
        )"""
    else:
        sql += "is_latest=1"
    params = []
    if status:
        sql += " AND status=?"; params.append(status)
    if by_review:
        sql += " ORDER BY reviewed_at DESC, id DESC"
    elif by_publication:
        sql += " ORDER BY COALESCE(date(publish_date), date(file_date)) DESC, id DESC"
    else:
        sql += " ORDER BY id DESC"
    sql += " LIMIT ?"
    params.append(limit)
    rows = [dict(r) for r in db.get_conn().execute(sql, params).fetchall()]
    for r in rows:
        r["parse_warnings"] = json.loads(r["parse_warnings"] or "[]")
    return rows


def document_preview(doc_id):
    row = db.get_conn().execute(
        """SELECT SUBSTR(COALESCE(NULLIF(content_text, ''), content_md, ''), 1, 6001) AS text
           FROM ingest_documents WHERE id=?""", (doc_id,)
    ).fetchone()
    if row is None:
        return None
    return {"excerpt": row["text"][:6000], "truncated": len(row["text"]) > 6000}


# 研究匹配规则（非官方分类）：依据官方标题/主题标签/正文关键词，把采集法规关联到三类业务与专业领域。
# 前端标注为「研究匹配」，不冒充发文机关的官方分类。
BUSINESS_RULES = {
    "A": ("进出口", "出口", "退税", "关税", "增值税", "消费税", "海关", "报关", "保税", "转口",
          "期货", "套期", "大宗", "煤炭", "焦炭", "原油", "成品油", "液化", "跨境", "外贸", "贸易"),
    "B": ("研发", "加计扣除", "高新技术企业", "技术转让", "技术开发", "电池", "新能源", "试制",
          "样品", "知识产权", "无形资产", "集成电路", "软件企业"),
    "C": ("关联交易", "转让定价", "委托加工", "集团", "内部交易", "资产重组", "加工贸易",
          "同期资料", "资产划转", "企业合并", "总分机构"),
}
FIELD_RULES = {
    "treasury": ("退税", "收付汇", "外汇", "资金", "结算", "保证金", "授信", "税款缴纳", "国库"),
    "accounting": ("会计准则", "收入确认", "列报", "资产计量", "存货", "财务报告", "会计处理"),
    "sasac": ("国资委", "中央企业", "央企", "国有资产", "责任追究", "主业", "违规经营投资"),
}


def classify_regulation(*parts) -> tuple[list[str], list[str]]:
    text = " ".join(str(p or "") for p in parts)[:3000]
    businesses = [k for k, kws in BUSINESS_RULES.items() if any(w in text for w in kws)]
    fields = ["tax"] if any(w in text for w in ("税", "海关", "加计扣除")) else []
    fields += [k for k, kws in FIELD_RULES.items() if any(w in text for w in kws)]
    return businesses, fields


def published_accounting_urls():
    rows = db.get_conn().execute(
        """SELECT url FROM ingest_documents
           WHERE is_latest=1 AND status IN ('approved','rejected')"""
    )
    return {row["url"] for row in rows}


def publish_accounting_document(doc_id):
    with _WRITE_LOCK:
        row = db.get_conn().execute(
            "SELECT status FROM ingest_documents WHERE id=? AND is_latest=1", (doc_id,)
        ).fetchone()
        if row and row["status"] == "new":
            result = review_document(doc_id, "approve")
            if not result["ok"]:
                raise ValueError(result["error"])


def review_document(doc_id, action, related_topic="", related_project=""):
    with _WRITE_LOCK:
        return _review_document(doc_id, action, related_topic, related_project)


def _review_document(doc_id, action, related_topic="", related_project=""):
    """审核通过 → 关联研究库；拒绝 → 标记。"""
    conn = db.get_conn()
    doc = conn.execute("SELECT * FROM ingest_documents WHERE id=?", (doc_id,)).fetchone()
    if not doc:
        return {"ok": False, "error": "文档不存在"}
    if action == "approve":
        if doc["status"] == "approved":
            return {"ok": True, "already_published": True}
        doc = dict(doc)
        body = doc["content_md"] or doc["content_text"] or ""
        if not body.strip():
            return {"ok": False, "error": "该记录无正文快照（旧版空采集），请重新采集后再审核"}
        if doc["source_kind"] == "gov":
            # 真实正文按段落写入 clauses，法规详情页即可展示采集到的原文，而非空壳记录
            clauses = [x.strip() for x in re.split(r"\n{2,}", body) if x.strip()]
            businesses, fields = classify_regulation(
                doc["title"], doc.get("labels"), doc.get("taxpolicy"), body)
            origin = conn.execute("SELECT list_url FROM ingest_sources WHERE id=?",
                                  (doc["source_id"],)).fetchone()
            accounting_article = (
                bool(origin and origin["list_url"] in config.ACCOUNTING_POLICY_LISTS)
                or any(doc["url"].startswith(url) for url in config.ACCOUNTING_POLICY_LISTS)
            )
            if accounting_article and "accounting" not in fields:
                fields.append("accounting")
            is_draft = accounting_article and bool(re.search(r"征求意见|征询意见", doc["title"] or ""))
            abolished = (doc.get("abolishdate") or "").strip()
            db.upsert_regulation({
                "id": f"ingest-{doc_id}", "doc_no": doc["doc_no"] or "", "title": doc["title"] or "(未命名)",
                "issuer": doc["issuer"] or "", "level": doc.get("level") or "",
                "issue_date": doc["file_date"] or doc["publish_date"],
                "effective_date": doc["effective_date"] or "",
                # 源站未提供有效性字段时只标「待核实」，绝不臆断为现行有效
                "status": "已废止" if abolished else "征求意见" if is_draft else "待核实",
                "scope": "", "clauses": clauses, "source_url": doc["url"],
                "source_type": "采集（官方原文）", "verified": "captured",
                "businesses": businesses, "fields": fields})
        else:
            db.upsert_knowledge({
                "title": doc["title"] or "(未命名)", "ktype": {"firm":"外部专业意见", "disclosure":"企业公开披露", "journal":"期刊研究"}.get(doc["source_kind"], "期刊/资料"),
                "version": "", "scope": related_topic or "",
                "content": body, "internal": False,
                "source": f"采集原文：{doc['url']}", "related_project": related_project or ""})
        conn.execute("UPDATE ingest_documents SET status='approved', related_topic=?, related_project=?, reviewed_at=? WHERE id=?",
                     (related_topic, related_project, _now(), doc_id))
    else:
        conn.execute("UPDATE ingest_documents SET status='rejected', reviewed_at=? WHERE id=?", (_now(), doc_id))
    conn.commit()
    return {"ok": True}
