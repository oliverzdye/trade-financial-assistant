"""SQLite 存储层：专题 / 规定 / 案例 / 研究项目 / 比较 / 报告 / 内部知识"""
from contextlib import contextmanager
import os
import re
import sqlite3
import json
import datetime as dt
import threading
import unicodedata
from . import config

_CONN = None
_DB_LOCK = threading.RLock()
_WORKER = threading.local()


_SEARCH_BRACKETS = str.maketrans("〔〕【】", "[][]")


def _search_text(value):
    return unicodedata.normalize("NFKC", value or "").casefold().translate(_SEARCH_BRACKETS)


def _search_rank(query, title, metadata, body, document_number=""):
    terms = _search_text(query).split()
    title = _search_text(title)
    metadata = _search_text(metadata)
    document_number = "".join(_search_text(document_number).split())
    if not terms:
        return 1
    if document_number and "".join(terms) == document_number:
        return 300
    body_terms = []
    rank = 300
    for term in terms:
        if term in title:
            continue
        if term in metadata or term in document_number:
            rank = min(rank, 200)
        else:
            body_terms.append(term)
    if body_terms:
        body = _search_text(body)
        counts = [body.count(term) for term in body_terms]
        return min(99, min(counts)) if all(counts) else 0
    return rank


def _open_connection():
    os.makedirs(os.path.dirname(config.DB_PATH), exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.create_function("research_rank", -1, _search_rank, deterministic=True)
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def get_conn() -> sqlite3.Connection:
    global _CONN
    worker_connection = getattr(_WORKER, "connection", None)
    if worker_connection is not None:
        return worker_connection
    if _CONN is None:
        with _DB_LOCK:
            if _CONN is None:
                _CONN = _open_connection()
    return _CONN


@contextmanager
def worker_connection():
    _WORKER.connection = _open_connection()
    try:
        yield
    finally:
        _WORKER.connection.close()
        del _WORKER.connection


def _j(x):
    return json.dumps(x, ensure_ascii=False) if isinstance(x, (dict, list)) else x


def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


def _mode_filter(sql: str, params: list, col: str, marker: str = "采集") -> tuple[str, list]:
    """Research views expose captured source records only."""
    sql += f" AND {col} LIKE ?"; params.append(f"{marker}%")
    return sql, params


def init_db():
    conn = get_conn()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS regulations (
        id TEXT PRIMARY KEY, doc_no TEXT, title TEXT NOT NULL, issuer TEXT, level TEXT,
        issue_date TEXT, effective_date TEXT, status TEXT, scope TEXT,
        clauses TEXT, source_url TEXT, source_type TEXT,
        verified TEXT DEFAULT 'unverified', businesses TEXT, fields TEXT, created_at TEXT);
    CREATE TABLE IF NOT EXISTS topics (
        id TEXT PRIMARY KEY, business TEXT NOT NULL, field TEXT NOT NULL,
        title TEXT NOT NULL, question TEXT, summary TEXT, content TEXT NOT NULL,
        demo INTEGER DEFAULT 0, created_at TEXT);
    CREATE TABLE IF NOT EXISTS topic_rules (
        topic_id TEXT, regulation_id TEXT, relation TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS topic_cases (topic_id TEXT, case_id TEXT, note TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS cases (
        id TEXT PRIMARY KEY, title TEXT NOT NULL, case_type TEXT, business TEXT, field TEXT,
        summary TEXT, structure TEXT, comparables TEXT, differences TEXT,
        source_url TEXT, source_type TEXT, verified TEXT DEFAULT 'unverified', created_at TEXT);
    CREATE TABLE IF NOT EXISTS projects (
        id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, business TEXT NOT NULL,
        description TEXT DEFAULT '', status TEXT DEFAULT '进行中',
        created_at TEXT, updated_at TEXT, source_topic_id TEXT);
    CREATE TABLE IF NOT EXISTS project_facts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER NOT NULL,
        category TEXT NOT NULL, key TEXT, value TEXT, kind TEXT DEFAULT 'fact', note TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS project_analyses (
        project_id INTEGER NOT NULL, field TEXT NOT NULL, content TEXT DEFAULT '',
        origin TEXT DEFAULT 'research', updated_at TEXT);
    CREATE TABLE IF NOT EXISTS comparisons (
        id INTEGER PRIMARY KEY AUTOINCREMENT, project_id INTEGER NOT NULL,
        title TEXT, schemes TEXT NOT NULL, data_sufficient INTEGER DEFAULT 0,
        assumptions TEXT, note TEXT, updated_at TEXT);
    CREATE TABLE IF NOT EXISTS reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL,
        ref_type TEXT, ref_id TEXT, title TEXT NOT NULL, content TEXT,
        version INTEGER DEFAULT 1, review_status TEXT DEFAULT 'draft',
        citations TEXT, engine TEXT DEFAULT 'template', created_at TEXT, updated_at TEXT);
    CREATE TABLE IF NOT EXISTS knowledge (
        id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, ktype TEXT,
        version TEXT, scope TEXT, content TEXT, internal INTEGER DEFAULT 1,
        source TEXT, related_project TEXT, created_at TEXT);
    CREATE INDEX IF NOT EXISTS idx_facts_project ON project_facts(project_id);
    CREATE INDEX IF NOT EXISTS idx_reports_ref ON reports(ref_type, ref_id);
    CREATE INDEX IF NOT EXISTS idx_reg_source ON regulations(source_type);
    CREATE INDEX IF NOT EXISTS idx_reg_issue ON regulations(issue_date);
    CREATE INDEX IF NOT EXISTS idx_reg_status ON regulations(status);
    """)
    with _DB_LOCK:
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(projects)")}
        if "source_topic_id" not in columns:
            conn.execute("ALTER TABLE projects ADD COLUMN source_topic_id TEXT")
    conn.commit()


# ---------- 规定 ----------
def upsert_regulation(r: dict):
    get_conn().execute(
        """INSERT OR REPLACE INTO regulations
        (id, doc_no, title, issuer, level, issue_date, effective_date, status, scope,
         clauses, source_url, source_type, verified, businesses, fields, created_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (r["id"], r.get("doc_no"), r["title"], r.get("issuer"), r.get("level"),
         r.get("issue_date"), r.get("effective_date"), r.get("status"), r.get("scope"),
         _j(r.get("clauses", [])), r.get("source_url"), r.get("source_type", "官方站点"),
         r.get("verified", "unverified"), _j(r.get("businesses", [])), _j(r.get("fields", [])),
         r.get("created_at", _now())))


def _reg_dedup_key(r: dict) -> str:
    """同文号（去空白/大小写）视为同一法规；无文号时退回标题。用于消除跨来源重复。"""
    doc = re.sub(r"\s+", "", r.get("doc_no") or "").upper()
    if doc:
        return "D:" + doc
    return "T:" + re.sub(r"\s+", "", r.get("title") or "").upper()


def _reg_priority(r: dict):
    # 采集原文优先于内置整理；其次取较新发布、正文更完整的版本
    return (1 if (r.get("source_type") or "").startswith("采集") else 0,
            r.get("issue_date") or "", r.get("clause_count") or 0)


def list_regulations(business=None, field=None, status=None, q=None, limit=500,
                     year=None, effective_only=True, business_related=True, offset=0) -> dict:
    """法规库统一查询：来源模式 → 生效过滤 → 去重 → 领域/年份/关键词筛选 → 按专业领域分组。

    单次 SQL + 内存分组，分页在筛选与去重后执行；facet 选项基于「除领域/年份外」的同一批数据，
    避免切换筛选条件时选项消失。
    """
    rank = ("research_rank(?, title, issuer, COALESCE(scope, '') || char(10) || COALESCE(clauses, ''), doc_no)"
            if q and q.strip() else "1")
    sql, params = f"""SELECT id, doc_no, title, issuer, level, issue_date, effective_date, status,
        source_url, source_type, verified, businesses, fields, created_at,
        json_array_length(COALESCE(clauses, '[]')) AS clause_count, {rank} AS search_rank
        FROM regulations WHERE search_rank > 0""", [q] if rank != "1" else []

    sql += " AND source_type LIKE ?"; params.append("采集%")

    if effective_only:
        marks = ",".join("?" for _ in config.INACTIVE_STATUSES)
        sql += f" AND COALESCE(status,'') NOT IN ({marks})"
        params.extend(config.INACTIVE_STATUSES)

    if business:
        sql += " AND businesses LIKE ?"; params.append(f'%"{business}"%')
    elif business_related:
        # 仅保留与三类业务相关的条目
        sql += " AND businesses IS NOT NULL AND businesses NOT IN ('', '[]')"
    rows = [dict(row) for row in get_conn().execute(sql, params)]
    for r in rows:
        r["businesses"] = json.loads(r["businesses"] or "[]")
        r["fields"] = json.loads(r["fields"] or "[]")

    # 去重：同文号/同标题只保留一条（采集原文优先）
    best = {}
    for r in rows:
        k = _reg_dedup_key(r)
        if k not in best or (r["search_rank"], _reg_priority(r)) > (best[k]["search_rank"], _reg_priority(best[k])):
            best[k] = r
    base = sorted(best.values(), key=lambda r: (r["search_rank"], r.get("issue_date") or "", r["id"]), reverse=True)

    for r in base:
        # 列表只回传元数据，正文留在 /regulations/{id} 详情接口，显著降低载荷与渲染开销
        r.pop("search_rank")
        r["clauses"] = []
        r.pop("scope", None)
        r["year"] = (r.get("issue_date") or "")[:4] or "未标注"
        r["origin"] = "captured" if (r.get("source_type") or "").startswith("采集") else "curated"
        st = r.get("status") or ""
        r["effective_label"] = (config.ACTIVE_STATUS_LABEL if st == config.ACTIVE_STATUS_LABEL
                                else "源站未标注废止 · 待核实" if st == "待核实" else st or "未标注")
        # 分组只用「主领域」，保证每条法规在页面上只出现一次；fields 仍保留多标签供筛选
        r["primary_field"] = next((k for k in config.FIELDS if k in r["fields"]), "other")

    def match(r):
        # 领域/年份/状态在去重后的同一批数据上过滤，facet 选项不随选择收窄
        return ((not year or r["year"] == year)
                and (not field or field in r["fields"])
                and (not status or r["status"] == status))

    matches = [r for r in base if match(r)]
    items = matches[offset:offset + limit]
    fcount = {k: 0 for k in config.FIELDS}
    ycount, scount, bcount = {}, {}, {}
    for r in base:
        for f in r["fields"]:
            if f in fcount:
                fcount[f] += 1
        ycount[r["year"]] = ycount.get(r["year"], 0) + 1
        st = r["status"] or "未标注"
        scount[st] = scount.get(st, 0) + 1
        for b in r["businesses"]:
            bcount[b] = bcount.get(b, 0) + 1

    groups = []
    for k, name in config.FIELDS.items():
        g = [r for r in items if r["primary_field"] == k]
        if g:
            groups.append({"field": k, "name": name, "count": len(g), "items": g})
    other = [r for r in items if r["primary_field"] == "other"]
    if other:
        groups.append({"field": "other", "name": "未分类", "count": len(other), "items": other})

    return {"total": len(matches), "base_total": len(base), "items": items, "groups": groups,
            "facets": {
                "years": sorted(({"year": y, "count": n} for y, n in ycount.items()),
                                key=lambda x: x["year"], reverse=True),
                "fields": [{"field": k, "name": name, "count": fcount[k]} for k, name in config.FIELDS.items()],
                "statuses": sorted(({"status": s, "count": n} for s, n in scount.items()),
                                   key=lambda x: -x["count"]),
                "businesses": sorted(({"business": b, "count": n} for b, n in bcount.items()),
                                     key=lambda x: x["business"]),
            }}


def get_regulation(rid: str) -> dict | None:
    r = get_conn().execute("SELECT * FROM regulations WHERE id=? AND verified IN ('captured','verified')", (rid,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["clauses"] = json.loads(d["clauses"] or "[]")
    d["businesses"] = json.loads(d["businesses"] or "[]")
    d["fields"] = json.loads(d["fields"] or "[]")
    return d


# ---------- 专题 ----------
def upsert_topic(t: dict):
    get_conn().execute(
        "INSERT OR REPLACE INTO topics (id, business, field, title, question, summary, content, demo, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (t["id"], t["business"], t["field"], t["title"], t.get("question"), t.get("summary"),
         _j(t["content"]), t.get("demo", 0), t.get("created_at", _now())))


def link_topic_rule(topic_id, regulation_id, relation=""):
    get_conn().execute("INSERT OR REPLACE INTO topic_rules (topic_id, regulation_id, relation) VALUES (?,?,?)",
                       (topic_id, regulation_id, relation))


def link_topic_case(topic_id, case_id, note=""):
    get_conn().execute("INSERT OR REPLACE INTO topic_cases (topic_id, case_id, note) VALUES (?,?,?)",
                       (topic_id, case_id, note))


def list_topics(business=None, field=None, q=None) -> dict:
    sql = "SELECT id, business, field, title, question, summary, demo FROM topics WHERE demo=0"
    params = []
    if business:
        sql += " AND business=?"; params.append(business)
    if field:
        sql += " AND field=?"; params.append(field)
    order = "business, field"
    if q and q.strip():
        rank = ("research_rank(?, title, COALESCE(question, '') || char(10) || COALESCE(summary, ''), content)")
        sql = sql.replace("demo FROM", f"demo, {rank} AS search_rank FROM", 1)
        sql += " AND search_rank > 0"
        params.insert(0, q)
        order = "search_rank DESC, " + order
    rows = [dict(row) for row in get_conn().execute(sql + " ORDER BY " + order, params)]
    for row in rows:
        row.pop("search_rank", None)
    return {"total": len(rows), "items": rows}


def get_topic(tid: str) -> dict | None:
    r = get_conn().execute("SELECT * FROM topics WHERE id=? AND demo=0", (tid,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["content"] = json.loads(d["content"])
    d["rules"] = [dict(x) for x in get_conn().execute(
        "SELECT r.*, tr.relation FROM topic_rules tr JOIN regulations r ON r.id=tr.regulation_id WHERE tr.topic_id=? AND r.verified IN ('captured','verified')", (tid,)).fetchall()]
    for x in d["rules"]:
        x["clauses"] = json.loads(x["clauses"] or "[]")
    d["case_refs"] = [dict(x) for x in get_conn().execute(
        "SELECT c.*, tc.note FROM topic_cases tc JOIN cases c ON c.id=tc.case_id WHERE tc.topic_id=? AND c.verified IN ('captured','verified')", (tid,)).fetchall()]
    from .topic_judgments import apply_judgments
    apply_judgments(d)
    return d


# ---------- 案例 ----------
def upsert_case(c: dict):
    get_conn().execute(
        """INSERT OR REPLACE INTO cases
        (id, title, case_type, business, field, summary, structure, comparables, differences,
         source_url, source_type, verified, created_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (c["id"], c["title"], c.get("case_type"), c.get("business"), c.get("field"),
         c.get("summary"), c.get("structure"), _j(c.get("comparables", [])),
         _j(c.get("differences", [])), c.get("source_url"), c.get("source_type", "公开披露"),
         c.get("verified", "unverified"), c.get("created_at", _now())))


def list_cases(business=None, field=None, case_type=None, q=None) -> dict:
    sql, params = "SELECT * FROM cases WHERE verified IN ('captured','verified')", []
    for col, val in [("business", business), ("field", field), ("case_type", case_type)]:
        if val:
            sql += f" AND {col}=?"; params.append(val)
    order = "case_type, id"
    if q and q.strip():
        rank = ("research_rank(?, title, summary, COALESCE(structure, '') || char(10) || "
                "COALESCE(comparables, '') || char(10) || COALESCE(differences, ''))")
        sql = sql.replace("SELECT *", f"SELECT *, {rank} AS search_rank", 1)
        sql += " AND search_rank > 0"
        params.insert(0, q)
        order = "search_rank DESC, " + order
    rows = [dict(row) for row in get_conn().execute(sql + " ORDER BY " + order, params)]
    for r in rows:
        r.pop("search_rank", None)
        r["comparables"] = json.loads(r["comparables"] or "[]")
        r["differences"] = json.loads(r["differences"] or "[]")
    return {"total": len(rows), "items": rows}


def get_case(cid: str) -> dict | None:
    r = get_conn().execute("SELECT * FROM cases WHERE id=? AND verified IN ('captured','verified')", (cid,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["comparables"] = json.loads(d["comparables"] or "[]")
    d["differences"] = json.loads(d["differences"] or "[]")
    return d


# ---------- 研究项目 ----------
def create_project(title, business, description="", source_topic_id=None) -> int:
    cur = get_conn().execute(
        "INSERT INTO projects (title, business, description, status, created_at, updated_at, source_topic_id) "
        "VALUES (?,?,?,?,?,?,?)",
        (title, business, description, "进行中", _now(), _now(), source_topic_id))
    get_conn().commit()
    return cur.lastrowid


def update_project(pid, **kw):
    cols, vals = [], []
    for k in ("title", "business", "description", "status"):
        if k in kw and kw[k] is not None:
            cols.append(f"{k}=?"); vals.append(kw[k])
    if not cols:
        return
    cols.append("updated_at=?"); vals.append(_now())
    vals.append(pid)
    get_conn().execute(f"UPDATE projects SET {','.join(cols)} WHERE id=?", vals)
    get_conn().commit()


def list_projects() -> dict:
    rows = [dict(r) for r in get_conn().execute("""
        SELECT p.*,
        (SELECT COUNT(*) FROM project_facts WHERE project_id=p.id AND kind='pending') AS pending_count,
        (SELECT COUNT(*) FROM project_facts WHERE project_id=p.id AND kind='fact' AND TRIM(value) <> '') AS fact_count,
        (SELECT COUNT(*) FROM project_analyses WHERE project_id=p.id AND TRIM(content) <> '') AS analysis_count,
        (SELECT COUNT(*) FROM comparisons WHERE project_id=p.id) AS comparison_count,
        (SELECT COUNT(*) FROM reports WHERE ref_type='project' AND ref_id=CAST(p.id AS TEXT)) AS report_count,
        (SELECT COUNT(*) FROM reports WHERE ref_type='project' AND ref_id=CAST(p.id AS TEXT) AND review_status='pending_review') AS review_count,
        (SELECT COUNT(*) FROM reports WHERE ref_type='project' AND ref_id=CAST(p.id AS TEXT) AND review_status='reviewed') AS reviewed_count
        FROM projects p ORDER BY p.updated_at DESC, p.id DESC
    """).fetchall()]
    return {"total": len(rows), "items": rows}


def get_project(pid: int) -> dict | None:
    r = get_conn().execute(
        "SELECT p.*, t.title AS source_topic_title FROM projects p "
        "LEFT JOIN topics t ON t.id=p.source_topic_id WHERE p.id=?", (pid,)).fetchone()
    if not r:
        return None
    p = dict(r)
    facts = [dict(x) for x in get_conn().execute(
        "SELECT * FROM project_facts WHERE project_id=? ORDER BY category, id", (pid,)).fetchall()]
    p["facts"] = facts
    p["facts_by"] = {k: [x for x in facts if x["kind"] == k] for k in ("fact", "assumption", "pending")}
    p["analyses"] = {x["field"]: dict(x) for x in get_conn().execute(
        "SELECT * FROM project_analyses WHERE project_id=?", (pid,)).fetchall()}
    p["comparisons"] = [dict(x) for x in get_conn().execute(
        "SELECT * FROM comparisons WHERE project_id=? ORDER BY updated_at DESC", (pid,)).fetchall()]
    for c in p["comparisons"]:
        c["schemes"] = json.loads(c["schemes"])
    p["reports"] = [dict(x) for x in get_conn().execute(
        "SELECT id, kind, title, version, review_status, engine, updated_at FROM reports "
        "WHERE ref_type='project' AND ref_id=? ORDER BY updated_at DESC", (str(pid),)).fetchall()]
    return p


def add_fact(pid, category, key, value, kind, note="") -> int:
    cur = get_conn().execute(
        "INSERT INTO project_facts (project_id, category, key, value, kind, note) VALUES (?,?,?,?,?,?)",
        (pid, category, key, value, kind, note))
    get_conn().execute("UPDATE projects SET updated_at=? WHERE id=?", (_now(), pid))
    get_conn().commit()
    return cur.lastrowid


def update_fact(fid, key=None, value=None, kind=None, note=None):
    sets, vals = [], []
    for col, v in [("key", key), ("value", value), ("kind", kind), ("note", note)]:
        if v is not None:
            sets.append(f"{col}=?"); vals.append(v)
    if not sets:
        return
    vals.append(fid)
    get_conn().execute(f"UPDATE project_facts SET {','.join(sets)} WHERE id=?", vals)
    get_conn().execute("UPDATE projects SET updated_at=? WHERE id=(SELECT project_id FROM project_facts WHERE id=?)",
                       (_now(), fid))
    get_conn().commit()


def delete_fact(fid):
    get_conn().execute("UPDATE projects SET updated_at=? WHERE id=(SELECT project_id FROM project_facts WHERE id=?)",
                       (_now(), fid))
    get_conn().execute("DELETE FROM project_facts WHERE id=?", (fid,))
    get_conn().commit()


def save_analysis(pid, field, content, origin="research"):
    get_conn().execute(
        "INSERT OR REPLACE INTO project_analyses (project_id, field, content, origin, updated_at) VALUES (?,?,?,?,?)",
        (pid, field, content, origin, _now()))
    get_conn().execute("UPDATE projects SET updated_at=? WHERE id=?", (_now(), pid))
    get_conn().commit()


def save_comparison(pid, title, schemes, data_sufficient, assumptions, note=""):
    updated_at = _now()
    cur = get_conn().execute(
        "INSERT INTO comparisons (project_id, title, schemes, data_sufficient, assumptions, note, updated_at) "
        "VALUES (?,?,?,?,?,?,?)",
        (pid, title, _j(schemes), 1 if data_sufficient else 0, assumptions, note, updated_at))
    get_conn().execute("UPDATE projects SET updated_at=? WHERE id=?", (updated_at, pid))
    get_conn().commit()
    return cur.lastrowid


def delete_comparison(cid):
    get_conn().execute("UPDATE projects SET updated_at=? WHERE id=(SELECT project_id FROM comparisons WHERE id=?)",
                       (_now(), cid))
    get_conn().execute("DELETE FROM comparisons WHERE id=?", (cid,))
    get_conn().commit()


# ---------- 报告 ----------
def save_report(kind, ref_type, ref_id, title, content, citations, engine="template", bump_of=None) -> int:
    now = _now()
    if bump_of:
        row = get_conn().execute("SELECT version, content FROM reports WHERE id=?", (bump_of,)).fetchone()
        version = (row["version"] + 1) if row else 1
        get_conn().execute(
            "UPDATE reports SET kind=?, title=?, content=?, version=?, citations=?, engine=?, review_status='draft', updated_at=? WHERE id=?",
            (kind, title, content, version, _j(citations), engine, now, bump_of))
        get_conn().commit()
        return bump_of
    cur = get_conn().execute(
        "INSERT INTO reports (kind, ref_type, ref_id, title, content, version, review_status, citations, engine, created_at, updated_at) "
        "VALUES (?,?,?,?,?,1,'draft',?,?,?,?)",
        (kind, ref_type, str(ref_id), title, content, _j(citations), engine, now, now))
    get_conn().commit()
    return cur.lastrowid


def list_reports(kind=None) -> dict:
    sql, params = "SELECT id, kind, ref_type, ref_id, title, version, review_status, engine, updated_at FROM reports WHERE 1=1", []
    if kind:
        sql += " AND kind=?"; params.append(kind)
    rows = [dict(r) for r in get_conn().execute(sql + " ORDER BY updated_at DESC", params).fetchall()]
    return {"total": len(rows), "items": rows}


def get_report(rid: int) -> dict | None:
    r = get_conn().execute("SELECT * FROM reports WHERE id=?", (rid,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["citations"] = json.loads(d["citations"] or "[]")
    return d


def update_report(rid, content=None, review_status=None, title=None):
    sets, vals = [], []
    if title is not None:
        sets.append("title=?"); vals.append(title)
    if content is not None:
        sets.append("content=?"); vals.append(content)
    # Editing reviewed content invalidates its previous review, even if a caller
    # supplies the previous status in the same request.
    if content is not None:
        sets.append("review_status=?"); vals.append("draft")
    elif review_status in config.REVIEW_STATUS:
        sets.append("review_status=?"); vals.append(review_status)
    if not sets:
        return
    sets.append("updated_at=?"); vals.append(_now())
    vals.append(rid)
    get_conn().execute(f"UPDATE reports SET {','.join(sets)} WHERE id=?", vals)
    get_conn().commit()


# ---------- 内部知识库 ----------
def upsert_knowledge(k: dict):
    get_conn().execute(
        "INSERT INTO knowledge (title, ktype, version, scope, content, internal, source, related_project, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (k["title"], k.get("ktype"), k.get("version"), k.get("scope"), k.get("content"),
         1 if k.get("internal", True) else 0, k.get("source", "集团内部"), k.get("related_project"), _now()))


def list_knowledge(ktype=None, q=None) -> dict:
    sql, params = "SELECT * FROM knowledge WHERE 1=1", []
    if ktype:
        sql += " AND ktype=?"; params.append(ktype)
    if q:
        sql += " AND (title LIKE ? OR content LIKE ?)"; params += [f"%{q}%"] * 2
    sql, params = _mode_filter(sql, params, "source")
    rows = [dict(r) for r in get_conn().execute(sql + " ORDER BY created_at DESC", params).fetchall()]
    return {"total": len(rows), "items": rows}


# ---------- 工作台聚合 ----------
def dashboard() -> dict:
    projects = list_projects()["items"][:5]
    pending = [dict(x) for x in get_conn().execute(
        "SELECT f.id, f.project_id, f.key, f.value, p.title FROM project_facts f "
        "JOIN projects p ON p.id=f.project_id WHERE f.kind='pending' ORDER BY f.id DESC LIMIT 12").fetchall()]
    topics = [dict(r) for r in get_conn().execute(
        "SELECT id, business, field, title, summary FROM topics ORDER BY created_at DESC LIMIT 6").fetchall()]
    return {"recent_projects": projects, "pending": pending, "topics": topics,
            "policy_feed_enabled": config.POLICY_FEED_ENABLED}
