"""采集运行器：后台线程执行（不阻塞请求），支持进度/成功/失败统计、停止、重试、停用。"""
import asyncio
import logging
from datetime import datetime
import threading
import time
from .. import config, database as db
from . import adapters, store

_ACTIVE: dict[int, bool] = {}  # job_id -> 是否应停止
_lock = threading.Lock()
_SOURCE_JOBS: dict[int, int] = {}


def _run_job(source: dict, jid: int, pages: int | None = None):
    adapter = source["adapter"]
    success = failed = 0
    fail_reasons = []
    try:
        if adapter == "gov_fgk":
            items = adapters.gov_fgk(source)
            total = max(1, len(items))
            for index, it in enumerate(items):
                if _should_stop(jid):
                    break
                raw = it.get("raw") or b""
                body = (it.get("content_text") or "").strip()
                if not raw or not body:
                    failed += 1
                    fail_reasons.append(f"{(it.get('title') or '?')[:24]}："
                                        f"{'；'.join(it.get('parse_warnings') or [])[:100]}")
                    continue
                r = store.save_document(source["id"], "gov", it["url"], raw, it,
                                        extractor="fgk_api+trafilatura", extractor_version="1.0")
                success += (0 if r.get("skipped") else 1)
                store.update_job(jid, progress=int((index + 1) * 100 / total), success=success, failed=failed)
        elif adapter in ("web_list", "web_detail", "pdf", "catalog", "policy_list"):
            catalog = {}
            if adapter in ("catalog", "policy_list"):
                catalog = {entry["url"]: entry for entry in adapters.catalog_entries()}
            if adapter == "catalog":
                links = [url for url, entry in catalog.items() if entry["group"] == source["list_url"]]
            elif adapter == "policy_list":
                links, errors = adapters.policy_list_pages(
                    source, config.INGEST_POLICY_PAGES if pages is None else pages, lambda: _should_stop(jid))
                failed += len(errors)
                fail_reasons.extend(errors)
                if failed and not links and not _should_stop(jid):
                    raise ValueError("栏目发现失败，详见分页错误")
            elif adapter == "web_list":
                links = adapters.web_list_links(source["list_url"], source["timeout"])[:40]
            else:
                links = [source["list_url"]]
            if not links and adapter != "policy_list":
                raise ValueError("未发现可采集详情链接，请检查栏目结构或使用定向来源清单")
            accounting = source["list_url"] in config.ACCOUNTING_POLICY_LISTS
            if accounting and pages == 0:
                covered = store.published_accounting_urls()
                links = [url for url in links if url not in covered]
            for index, url in enumerate(links):
                if _should_stop(jid):
                    break
                try:
                    options = {"timeout": source["timeout"], "retries": source["retries"]}
                    if url in catalog:
                        meta = adapters.catalog_detail(catalog[url], **options)
                    else:
                        meta = adapters.web_detail(url, **options)
                    if accounting and (not adapters.accounting_article_url(meta["url"]) or not meta["publish_date"]):
                        raise ValueError("会计司详情地址或发布日期无法核实")
                    if not meta["title"] or len(meta["content_text"].strip()) < (1 if accounting else 40):
                        raise ValueError("详情缺少标题或正文过短，请核对是否为附件或拦截页")
                    r = store.save_document(source["id"], meta['source_kind'], meta['url'], meta['raw'], meta,
                                            extractor='pypdf' if meta['format']=='pdf' else 'trafilatura', extractor_version='2.0')
                    if accounting and source["verified"]:
                        store.publish_accounting_document(r["doc_id"])
                    success += 0 if r.get('skipped') else 1
                except Exception as e:
                    failed += 1
                    fail_reasons.append(f"{url}: {str(e)[:120]}")
                store.update_job(jid, progress=int((index+1)*100/len(links)), success=success, failed=failed)
                time.sleep(0.3)
        else:
            raise ValueError(f"未知适配器：{adapter}")
        status = "stopped" if _should_stop(jid) else "done" if failed == 0 else "done_with_errors"
    except Exception as e:
        status = "failed"
        fail_reasons.append(str(e)[:200])
    with _lock:
        _ACTIVE.pop(jid, None)
        _SOURCE_JOBS.pop(source["id"], None)
    if not _job_was_stopped(jid):
        store.update_job(jid, status=status, success=success, failed=failed,
                     progress=100, fail_reason="；".join(fail_reasons[:5])[:400],
                     finished_at=store._now())


def _should_stop(jid: int) -> bool:
    with _lock:
        return _ACTIVE.get(jid, False) is True


def _job_was_stopped(jid: int) -> bool:
    row = store.db.get_conn().execute("SELECT status FROM ingest_jobs WHERE id=?", (jid,)).fetchone()
    return bool(row and row["status"] == "stopped")


def _run_in_worker(source, job_id, pages):
    with db.worker_connection():
        _run_job(source, job_id, pages)


def submit(source_id: int, *, pages: int | None = None) -> int:
    store.init_ingest()
    conn = __import__("app.database", fromlist=["get_conn"]).get_conn()
    src = conn.execute("SELECT * FROM ingest_sources WHERE id=?", (source_id,)).fetchone()
    if not src:
        raise ValueError("来源不存在")
    if not src["enabled"]:
        raise ValueError("来源已停用")
    with _lock:
        active_job = _SOURCE_JOBS.get(source_id)
        if active_job is not None:
            if _ACTIVE.get(active_job):
                raise ValueError("上一项采集正在停止，请稍后重新采集")
            return active_job
        jid = store.create_job(source_id, src["adapter"])
        _SOURCE_JOBS[source_id] = jid
        _ACTIVE[jid] = False  # False = 运行中
    threading.Thread(target=_run_in_worker, args=(dict(src), jid, pages), daemon=True, name=f"ingest-{jid}").start()
    return jid


def stop(jid: int):
    row = store.db.get_conn().execute("SELECT status FROM ingest_jobs WHERE id=?", (jid,)).fetchone()
    if not row:
        raise ValueError("任务不存在")
    if row["status"] not in ("running", "pending"):
        return {"ok": True, "already_finished": True}
    with _lock:
        _ACTIVE[jid] = True  # True = 请求停止
    store.update_job(jid, status="stopped", finished_at=store._now())
    return {"ok": True}


def rerun(source_id: int) -> int:
    return submit(source_id)


async def refresh_accounting_periodically():
    """Refresh enabled accounting policy sources while the application is running."""
    while True:
        try:
            now = datetime.now()
            for source in store.list_sources():
                if not source["enabled"] or source["list_url"] not in config.ACCOUNTING_POLICY_LISTS:
                    continue
                last_run = source["last_run"]
                interval = max(60, source["frequency"] or config.INGEST_DEFAULT_FREQ)
                if source["last_status"] in ("failed", "done_with_errors"):
                    interval = min(interval, 3600)
                if not last_run or (now - datetime.fromisoformat(last_run)).total_seconds() >= interval:
                    try:
                        submit(source["id"])
                    except ValueError:
                        # A user may have disabled or stopped this source since the scan.
                        continue
        except Exception:
            logging.getLogger(__name__).exception("会计司定期采集检查失败")
        await asyncio.sleep(60)
