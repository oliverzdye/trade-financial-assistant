"""REST API：工作台 / 专题 / 规定 / 案例 / 项目 / 比较 / 报告 / 知识库 / AI 辅助"""
import os
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from .. import config, database as db
from ..data import seeds
from ..analysis import report as report_svc
from ..ai import assist as ai_svc

router = APIRouter(prefix="/api")


def _ensure():
    seeds.load_all()


# ---------- 元数据 ----------
@router.get("/meta")
def meta():
    _ensure()
    real_count = db.list_regulations(limit=500)["total"]
    return {"businesses": config.BUSINESSES, "fields": config.FIELDS,
            "verif_status": config.VERIF_STATUS, "review_status": config.REVIEW_STATUS,
            "report_kinds": config.REPORT_KINDS, "origin_levels": config.ORIGIN_LEVELS,
            "data_mode": config.DATA_MODE,
            "regulation_sources": config.REGULATION_SOURCES,
            "policy_feed_enabled": config.POLICY_FEED_ENABLED or (
                config.DATA_MODE == "real" and real_count > 0),
            "ai_enabled": bool(config.AI_API_KEY),
            "ai_model": config.AI_MODEL,
            "out_of_scope": config.OUT_OF_SCOPE}


# ---------- 数据来源核验 ----------
@router.get("/data/provenance")
def data_provenance():
    """逐模块给出真实采集 / 内置演示的条数、来源接口、样本 URL 与快照大小，供外部核验。"""
    _ensure()
    from ..ingest import store
    store.init_ingest()
    conn = db.get_conn()
    n = lambda sql, p=(): conn.execute(sql, p).fetchone()[0]
    snap_dir = config.INGEST_SNAPSHOT_DIR
    sizes = [os.path.getsize(os.path.join(snap_dir, f)) for f in os.listdir(snap_dir)
             if os.path.isfile(os.path.join(snap_dir, f))] if os.path.isdir(snap_dir) else []
    return {
        "data_mode": config.DATA_MODE,
        "db_path": "应用配置的数据目录（路径已隐藏）",
        "read_path": "前端 → GET /api/* → 研究数据查询 → SQLite",
        "capture_path": "POST /api/ingest/sources/{id}/run → 后台采集 → 正文提取 → 审核入库",
        "counts": {
            "regulations_real": n("SELECT COUNT(*) FROM regulations WHERE source_type LIKE '采集%'"),
            "regulations_demo": n("SELECT COUNT(*) FROM regulations WHERE source_type NOT LIKE '采集%'"),
            "regulations_inactive": n("SELECT COUNT(*) FROM regulations WHERE status IN ('已废止','全文废止','部分被条例替代','征求意见','失效')"),
            "knowledge_real": n("SELECT COUNT(*) FROM knowledge WHERE source LIKE '采集%'"),
            "knowledge_demo": n("SELECT COUNT(*) FROM knowledge WHERE source NOT LIKE '采集%'"),
            "topics_research_template": n("SELECT COUNT(*) FROM topics"),
            "cases_research_template": n("SELECT COUNT(*) FROM cases"),
            "projects_research_template": n("SELECT COUNT(*) FROM projects"),
            "ingest_documents": n("SELECT COUNT(*) FROM ingest_documents WHERE is_latest=1"),
            "ingest_pending": n("SELECT COUNT(*) FROM ingest_documents WHERE is_latest=1 AND status='new'"),
            "ingest_approved": n("SELECT COUNT(*) FROM ingest_documents WHERE is_latest=1 AND status='approved'"),
            "docs_with_body": n("SELECT COUNT(*) FROM ingest_documents WHERE is_latest=1 "
                                "AND LENGTH(COALESCE(content_text,''))>0"),
        },
        "snapshots": {"dir": os.path.abspath(snap_dir), "files": len(sizes),
                      "non_empty": sum(1 for s in sizes if s > 0), "total_bytes": sum(sizes)},
        "sources": store.list_sources(),
        "jobs": store.list_jobs(limit=3),
        "samples": {
            "regulations": [dict(r) for r in conn.execute(
                "SELECT id,title,doc_no,issuer,issue_date,source_url,source_type,verified,"
                "LENGTH(clauses) AS body_len FROM regulations WHERE source_type LIKE '采集%' "
                "ORDER BY id DESC LIMIT 5").fetchall()],
            "knowledge": [dict(r) for r in conn.execute(
                "SELECT id,title,ktype,source,LENGTH(content) AS body_len FROM knowledge "
                "WHERE source LIKE '采集%' ORDER BY id DESC LIMIT 5").fetchall()],
            "documents": [dict(r) for r in conn.execute(
                "SELECT id,title,url,source_kind,status,LENGTH(content_text) AS body_len,"
                "extractor,created_at FROM ingest_documents WHERE is_latest=1 "
                "ORDER BY id DESC LIMIT 5").fetchall()],
        },
        "verify": [
            "curl -s localhost:8001/api/data/provenance | python3 -m json.tool",
            "curl -s localhost:8001/api/regulations | python3 -c \"import json,sys;d=json.load(sys.stdin);print(d['total'],[r['source_url'] for r in d['items'][:3]])\"",
            "curl -s localhost:8001/api/dashboard | python3 -c \"import json,sys;print([u['url'] for u in json.load(sys.stdin)['updates']])\"",
            "对照 samples[].source_url 打开官方原文，核对标题/发布日期与页面展示一致",
        ],
    }


# ---------- 工作台 ----------
@router.get("/dashboard")
def dashboard():
    _ensure()
    d = db.dashboard()
    d["updates"] = report_svc.dashboard_updates()
    return d


# ---------- 专题研究库 ----------
@router.get("/topics")
def topics(business: str | None = Query(None), field: str | None = Query(None),
           q: str | None = Query(None)):
    _ensure()
    with db.worker_connection():
        return db.list_topics(business=business, field=field, q=q)


@router.get("/topics/{tid}")
def topic_detail(tid: str):
    _ensure()
    t = db.get_topic(tid)
    if not t:
        raise HTTPException(404, "专题不存在")
    return t


# ---------- 政策法规库 ----------
@router.get("/regulations")
def regulations(business: str | None = Query(None), field: str | None = Query(None),
                status: str | None = Query(None), q: str | None = Query(None),
                year: str | None = Query(None), effective_only: bool = Query(True),
                business_related: bool = Query(True), limit: int = Query(500, ge=1, le=1000), offset: int = Query(0, ge=0)):
    _ensure()
    with db.worker_connection():
        return db.list_regulations(business=business, field=field, status=status, q=q, limit=limit,
                                   year=year, effective_only=effective_only,
                                   business_related=business_related, offset=offset)


@router.get("/regulations/{rid}")
def regulation_detail(rid: str):
    _ensure()
    r = db.get_regulation(rid)
    if not r:
        raise HTTPException(404, "规定不存在")
    r["year"] = (r.get("issue_date") or "")[:4] or "未标注"
    r["origin"] = "captured" if (r.get("source_type") or "").startswith("采集") else "curated"
    r["effective_label"] = (config.ACTIVE_STATUS_LABEL if r.get("status") == config.ACTIVE_STATUS_LABEL
                            else "源站未标注废止 · 待核实" if r.get("status") == "待核实"
                            else r.get("status") or "未标注")
    # 版本关联：同一文号体系的其他版本 + 关联专题
    r["related_topics"] = [dict(x) for x in db.get_conn().execute(
        "SELECT t.id, t.title, tr.relation FROM topic_rules tr JOIN topics t ON t.id=tr.topic_id "
        "WHERE tr.regulation_id=?", (rid,)).fetchall()]
    r["version_note"] = (
        "本条由官方站点实时采集并保留原文快照，但文号/生效日期/版本链仍须以官方原文人工核实"
        if r.get("verified") == "captured" else
        "版本关联与有效状态为内置整理，未在线核实；业务适用版本须以官方原文核实"
        if r.get("verified") == "unverified" else "")
    return r


@router.get("/regulations/{rid}/check-version")
def check_version(rid: str, date: str = Query(..., description="业务发生日期 YYYY-MM-DD")):
    """按业务发生时间识别需要研究的适用版本（诚实输出：仅基于库内日期字段）"""
    _ensure()
    r = db.get_regulation(rid)
    if not r:
        raise HTTPException(404, "规定不存在")
    result = {"regulation": rid, "business_date": date, "applicable": None, "note": []}
    try:
        import datetime as dt
        d = dt.date.fromisoformat(date)
        eff = r.get("effective_date")
        result["applicable"] = bool(eff and dt.date.fromisoformat(eff) <= d)
        result["note"].append(f"生效日期 {eff or '未知'}；库内状态「{r.get('status')}」")
        if r.get("status") and r["status"] != "现行有效":
            result["note"].append("状态非现行有效，需核实是否被后续版本替代")
        result["note"].append("本结论仅基于库内日期字段，未在线核实版本链")
    except ValueError:
        raise HTTPException(400, "date 格式应为 YYYY-MM-DD")
    return result


# ---------- 行业案例库 ----------
@router.get("/cases")
def cases(business: str | None = Query(None), field: str | None = Query(None),
          case_type: str | None = Query(None), q: str | None = Query(None)):
    _ensure()
    with db.worker_connection():
        return db.list_cases(business=business, field=field, case_type=case_type, q=q)


@router.get("/cases/{cid}")
def case_detail(cid: str):
    _ensure()
    c = db.get_case(cid)
    if not c:
        raise HTTPException(404, "案例不存在")
    c["related_topics"] = [dict(x) for x in db.get_conn().execute(
        "SELECT t.id, t.title FROM topic_cases tc JOIN topics t ON t.id=tc.topic_id WHERE tc.case_id=?",
        (cid,)).fetchall()]
    return c


# ---------- 业务研究项目 ----------
class ProjectIn(BaseModel):
    title: str
    business: str
    description: str = ""
    source_topic_id: str | None = None


class ProjectPatch(BaseModel):
    title: str | None = None
    description: str | None = None
    status: str | None = None


@router.get("/projects")
def projects():
    _ensure()
    return db.list_projects()


@router.post("/projects")
def create_project(payload: ProjectIn):
    _ensure()
    if payload.business not in config.BUSINESSES:
        raise HTTPException(400, f"business 取值：{list(config.BUSINESSES)}")
    if not payload.title.strip():
        raise HTTPException(400, "标题不能为空")
    if payload.source_topic_id and not db.get_topic(payload.source_topic_id):
        raise HTTPException(400, "引用的研究专题不存在")
    pid = db.create_project(payload.title.strip(), payload.business, payload.description, payload.source_topic_id)
    return {"id": pid}


@router.get("/projects/{pid}")
def project_detail(pid: int):
    _ensure()
    p = db.get_project(pid)
    if not p:
        raise HTTPException(404, "项目不存在")
    return p


@router.patch("/projects/{pid}")
def project_patch(pid: int, payload: ProjectPatch):
    _ensure()
    if not db.get_project(pid):
        raise HTTPException(404, "项目不存在")
    db.update_project(pid, **payload.dict())
    return db.get_project(pid)


class FactIn(BaseModel):
    category: str
    key: str
    value: str = ""
    kind: str = "fact"
    note: str = ""


@router.post("/projects/{pid}/facts")
def add_fact(pid: int, payload: FactIn):
    _ensure()
    if not db.get_project(pid):
        raise HTTPException(404, "项目不存在")
    if payload.kind not in ("fact", "assumption", "pending"):
        raise HTTPException(400, "kind 取值 fact/assumption/pending")
    fid = db.add_fact(pid, payload.category, payload.key.strip(), payload.value, payload.kind, payload.note)
    return {"id": fid}


class FactPatch(BaseModel):
    key: str | None = None
    value: str | None = None
    kind: str | None = None
    note: str | None = None


@router.patch("/facts/{fid}")
def fact_patch(fid: int, payload: FactPatch):
    if payload.kind is not None and payload.kind not in ("fact", "assumption", "pending"):
        raise HTTPException(400, "kind 取值 fact/assumption/pending")
    if not db.get_conn().execute("SELECT 1 FROM project_facts WHERE id=?", (fid,)).fetchone():
        raise HTTPException(404, "业务资料不存在")
    db.update_fact(fid, **payload.dict())
    return {"ok": True}


@router.delete("/facts/{fid}")
def fact_delete(fid: int):
    if not db.get_conn().execute("SELECT 1 FROM project_facts WHERE id=?", (fid,)).fetchone():
        raise HTTPException(404, "业务资料不存在")
    db.delete_fact(fid)
    return {"ok": True}


class AnalysisIn(BaseModel):
    field: str
    content: str


@router.post("/projects/{pid}/analyses")
def save_analysis(pid: int, payload: AnalysisIn):
    _ensure()
    if not db.get_project(pid):
        raise HTTPException(404, "项目不存在")
    if payload.field not in config.FIELDS:
        raise HTTPException(400, f"field 取值：{list(config.FIELDS)}")
    db.save_analysis(pid, payload.field, payload.content)
    return {"ok": True}


class ComparisonIn(BaseModel):
    title: str
    schemes: list[dict]
    data_sufficient: bool = False
    assumptions: str = ""
    note: str = ""


@router.post("/projects/{pid}/comparisons")
def save_comparison(pid: int, payload: ComparisonIn):
    _ensure()
    if not db.get_project(pid):
        raise HTTPException(404, "项目不存在")
    if len(payload.schemes) < 2:
        raise HTTPException(400, "至少两个方案才能比较")
    for s in payload.schemes:
        if not s.get("name") or not isinstance(s.get("dimensions"), list):
            raise HTTPException(400, "每个方案需包含 name 与 dimensions")
    cid = db.save_comparison(pid, payload.title, payload.schemes,
                             payload.data_sufficient, payload.assumptions, payload.note)
    return {"id": cid}


@router.delete("/comparisons/{cid}")
def comparison_delete(cid: int):
    if not db.get_conn().execute("SELECT 1 FROM comparisons WHERE id=?", (cid,)).fetchone():
        raise HTTPException(404, "方案比较不存在")
    db.delete_comparison(cid)
    return {"ok": True}


# ---------- 报告中心 ----------
@router.get("/reports")
def reports(kind: str | None = Query(None)):
    _ensure()
    return db.list_reports(kind=kind)


@router.get("/reports/{rid}")
def report_detail(rid: int):
    _ensure()
    r = db.get_report(rid)
    if not r:
        raise HTTPException(404, "报告不存在")
    return r


class ReportPatch(BaseModel):
    title: str | None = None
    content: str | None = None
    review_status: str | None = None


@router.patch("/reports/{rid}")
def report_patch(rid: int, payload: ReportPatch):
    _ensure()
    if not db.get_report(rid):
        raise HTTPException(404, "报告不存在")
    if payload.review_status is not None and payload.review_status not in config.REVIEW_STATUS:
        raise HTTPException(400, f"review_status 取值：{list(config.REVIEW_STATUS)}")
    db.update_report(rid, content=payload.content, review_status=payload.review_status, title=payload.title)
    return db.get_report(rid)


class GenerateIn(BaseModel):
    kind: str
    ref_type: str
    ref_id: str
    bump_of: int | None = None


@router.post("/reports/generate")
def report_generate(payload: GenerateIn):
    _ensure()
    if payload.kind not in config.REPORT_KINDS:
        raise HTTPException(400, f"kind 取值：{list(config.REPORT_KINDS)}")
    if payload.ref_type == "topic" and not db.get_topic(payload.ref_id):
        raise HTTPException(404, "专题不存在")
    if payload.ref_type == "project":
        try:
            project_id = int(payload.ref_id)
        except ValueError:
            raise HTTPException(400, "项目编号无效")
        if not db.get_project(project_id):
            raise HTTPException(404, "项目不存在")
    if payload.ref_type not in ("topic", "project"):
        raise HTTPException(400, "ref_type 取值 topic/project")
    try:
        r = report_svc.generate(payload.kind, payload.ref_type, payload.ref_id, bump_of=payload.bump_of)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return r


@router.get("/reports/{rid}/export")
def report_export(rid: int):
    _ensure()
    r = db.get_report(rid)
    if not r:
        raise HTTPException(404, "报告不存在")
    fname = f"report-{r['id']}-v{r['version']}.md"
    return Response(content=r["content"], media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{fname}"'})


# ---------- 内部知识库 ----------
@router.get("/knowledge")
def knowledge(ktype: str | None = Query(None), q: str | None = Query(None)):
    _ensure()
    return db.list_knowledge(ktype=ktype, q=q)


# ---------- AI 辅助 ----------
class AssistIn(BaseModel):
    task: str
    context_type: str
    context_id: str = Field(min_length=1, max_length=100)
    question: str = Field(default="", max_length=600)


@router.post("/ai/assist")
def ai_assist(payload: AssistIn):
    _ensure()
    return ai_svc.assist(payload.task, payload.context_type, payload.context_id, payload.question)


# ---------- 采集子系统 ----------
class SourcePatch(BaseModel):
    enabled: bool | None = None
    frequency: int | None = None
    concurrency: int | None = None
    timeout: int | None = None
    retries: int | None = None
    verified: int | None = None


class ReviewIn(BaseModel):
    action: str = Field(pattern="^(approve|reject)$")
    related_topic: str = ""
    related_project: str = ""


class ImportIn(BaseModel):
    url: str = Field(min_length=1, max_length=2000)
    kind: str = Field(default="web", pattern="^(web|pdf)$")


@router.get("/ingest/components")
def ingest_components():
    from ..ingest import COMPONENTS
    return {"components": COMPONENTS}


@router.get("/ingest/sources")
def ingest_sources():
    from ..ingest import store
    return {"items": store.list_sources()}


@router.patch("/ingest/sources/{sid}")
def ingest_source_patch(sid: int, payload: SourcePatch):
    from ..ingest import store
    store.set_source(sid, **payload.dict())
    return {"ok": True}


@router.post("/ingest/sources/{sid}/run")
def ingest_source_run(sid: int):
    from ..ingest import runner
    try:
        jid = runner.submit(sid)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"job_id": jid}


@router.get("/ingest/jobs")
def ingest_jobs():
    from ..ingest import store
    return {"items": store.list_jobs()}


@router.post("/ingest/jobs/{jid}/stop")
def ingest_job_stop(jid: int):
    from ..ingest import runner
    try:
        return runner.stop(jid)
    except ValueError as e:
        raise HTTPException(404, str(e))


@router.get("/ingest/documents")
def ingest_documents(status: str | None = Query(None), limit: int = Query(500, le=2000)):
    from ..ingest import store
    return {"items": store.list_documents(status=status, limit=limit, include_sensitive=False)}


@router.get("/ingest/documents/{did}")
def ingest_document_preview(did: int):
    from ..ingest import store
    preview = store.document_preview(did)
    if preview is None:
        raise HTTPException(404, "资料不存在")
    return preview


@router.post("/ingest/documents/{did}/review")
def ingest_review(did: int, payload: ReviewIn):
    from ..ingest import store
    r = store.review_document(did, payload.action, payload.related_topic, payload.related_project)
    if not r.get("ok"):
        raise HTTPException(400, r.get("error"))
    return r


@router.post("/ingest/import")
def ingest_import(payload: ImportIn):
    """用户提交 URL 导入（仅白名单域名；SSRF 防护见 safety.py）。"""
    from ..ingest import store, adapters
    store.init_ingest()
    try:
        meta = adapters.pdf_fetch(payload.url) if payload.kind == "pdf" else adapters.web_detail(payload.url)
        r = store.save_document(None, meta['source_kind'], meta['url'], meta['raw'], meta,
                                extractor='pypdf' if meta['format']=='pdf' else 'trafilatura', extractor_version='2.0')
    except ValueError as e:
        raise HTTPException(400, str(e))
    except __import__("httpx").HTTPError as e:
        raise HTTPException(502, "来源连接失败：" + str(e)[:240])
    return {"ok": True, **r}
