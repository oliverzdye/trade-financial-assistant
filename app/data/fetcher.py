"""官方政策源的尽力采集：失败不阻塞应用，前端提示数据来源。

结构化新规发现（poll_chinatax_fgk）移植自 cn-law-hub 项目
（Apache License 2.0，https://github.com/ZongziForu/cn-law-hub —— scripts/tax_law_crawler.py
的 channelId 发现 + getFileListByCodeId POST 接口模式），改用标准库 urllib 实现。
"""
import json
import re
import datetime as dt
import urllib.request
from .. import config

FGK_BASE = "https://fgk.chinatax.gov.cn"
FGK_API = "https://www.chinatax.gov.cn/getFileListByCodeId"
FGK_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"),
    "Accept": "application/json, text/javascript, */*; q=0.01",
    "Referer": f"{FGK_BASE}/",
}
_channel_cache: dict[str, str] = {}


def _fetch_url(url: str, timeout: int = 8) -> str | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (TFA/1.0)"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read(200000).decode("utf-8", errors="ignore")
    except Exception:
        return None


# ---------- 源健康：缓存 + 并发后台探测（不阻塞首屏） ----------
from concurrent.futures import ThreadPoolExecutor  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402

_SOURCE_TTL = 600  # 秒
_source_cache: dict = {"data": None, "ts": 0.0}
_probe_lock = threading.Lock()
_probing = False


def _source_targets() -> list[dict]:
    return ([{"name": s["name"], "url": s["url"], "kind": "gov"} for s in config.POLICY_SOURCES]
            + [{"name": config.INSIGHT_FIRMS.get(x["firm"], x["firm"]),
                "url": x["url"], "kind": "firm"} for x in config.INSIGHT_SOURCES])


def _probe_all() -> list[dict]:
    def one(s):
        html = _fetch_url(s["url"], timeout=6)
        return {**s, "status": "online" if html else "offline",
                "checked_at": dt.datetime.now().isoformat(timespec="seconds")}
    with ThreadPoolExecutor(max_workers=8) as pool:
        return list(pool.map(one, _source_targets()))


def _refresh_in_background():
    global _probing
    with _probe_lock:
        if _probing:
            return
        _probing = True

    def run():
        global _probing
        try:
            data = _probe_all()
            _source_cache["data"] = data
            _source_cache["ts"] = time.time()
        except Exception as e:
            print(f"[sources] probe failed: {e}")
        finally:
            with _probe_lock:
                _probing = False
    threading.Thread(target=run, daemon=True, name="tfa-source-probe").start()


def check_sources() -> list[dict]:
    """返回源健康报告：优先命中缓存；过期或首次立即返回并在后台并发刷新。
    避免 /api/overview 因外网探测阻塞首屏（最坏耗时从分钟级降到毫秒级）。"""
    data = _source_cache["data"]
    if data is None:
        _refresh_in_background()
        return [{**s, "status": "checking", "checked_at": ""} for s in _source_targets()]
    if time.time() - _source_cache["ts"] > _SOURCE_TTL:
        _refresh_in_background()
    return data


def refresh_sources() -> list[dict]:
    """手动/定时强制刷新（同步），返回最新探测结果"""
    data = _probe_all()
    _source_cache["data"] = data
    _source_cache["ts"] = time.time()
    return data


def poll_sources() -> list[dict]:
    """轮询官方源列表页，提取疑似政策标题（尽力而为）。
    命中新指纹时进入雷达队列，需人工确认标签后由后台入库。
    站点结构差异大，此处仅做标题行启发式提取；失败返回空列表。"""
    discovered = []
    for s in config.POLICY_SOURCES + [
        {"name": config.INSIGHT_FIRMS[x["firm"]], "url": x["url"]} for x in config.INSIGHT_SOURCES
    ]:
        html = _fetch_url(s["url"], timeout=8)
        if not html:
            continue
        # 启发式：提取含政策/通知/公告/办法/条例/解读/观察关键词的链接文本
        for m in re.finditer(r">([^<>]{8,60}(?:通知|公告|办法|条例|意见|指引|解读|观察|快讯|评论))</", html):
            title = m.group(1).strip()
            fp = f"{s['name']}:{title}"
            discovered.append({
                "fingerprint": fp,
                "title": title,
                "issuer": s["name"],
                "url": s["url"],
            })
        if len(discovered) >= 80:
            break
    return discovered


# ---------- 结构化新规发现（移植自 cn-law-hub，Apache-2.0） ----------
def _discover_channel_id(code_id: str) -> str | None:
    """从分类列表页源码提取 channelId（移植 cn-law-hub tax_law_crawler.discover_channel_id）"""
    if code_id in _channel_cache:
        return _channel_cache[code_id]
    for path in (f"/zcfgk/{code_id}/listflfg.html", f"/zcfgk/{code_id}/listflfg_fg.html",
                 f"/zcfgk/{code_id}/list_guizhang.html"):
        html = _fetch_url(FGK_BASE + path, timeout=10)
        if not html:
            continue
        m = re.search(r"channelId\s*=\s*[\"']([^\"']+)[\"']", html)
        if m:
            _channel_cache[code_id] = m.group(1)
            return m.group(1)
    html = _fetch_url(FGK_BASE + "/", timeout=10)
    if html:
        m = re.search(r"channelId\s*=\s*[\"']([^\"']+)[\"']", html)
        if m:
            _channel_cache[code_id] = m.group(1)
            return m.group(1)
    return None


def _fgk_page(code_id: str, channel_id: str, page: int, size: int) -> list[dict]:
    payload = json.dumps({
        "codeId": code_id, "channelId": channel_id, "page": page, "size": size,
        "sort": [], "relateSubChannels": False,
    }).encode("utf-8")
    try:
        req = urllib.request.Request(FGK_API, data=payload, method="POST", headers={
            **FGK_HEADERS, "Content-Type": "application/json",
            "Referer": f"{FGK_BASE}/zcfgk/{code_id}/listflfg.html"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read(500000).decode("utf-8", errors="ignore"))
    except Exception:
        return []
    out = []
    for item in (data.get("results", {}).get("data", {}).get("results") or []):
        title = re.sub(r"<[^>]+>", "", item.get("titleHtml") or "").strip()
        title = title.replace("&ensp;", " ").replace("&nbsp;", " ").strip()
        if not title:
            continue
        meta = {}
        for group in item.get("domainMetaList") or []:
            for entry in group.get("resultList") or []:
                if entry.get("key") and entry.get("value") and entry["value"] != "null":
                    meta[entry["key"]] = entry["value"]
        # 字段名取自接口 domainMetaList 的真实 key；meta.source 是库内代码，不能当发文机关
        out.append({
            "title": title,
            "issuer": meta.get("writtendepartments") or meta.get("writtendepartment") or "国家税务总局法规库",
            "doc_no": meta.get("writtentext") or "",
            "file_date": (meta.get("writtendate") or "")[:10],
            "publish_date": (item.get("publishedTimeStr") or "")[:10],
            "level": meta.get("effectlevel") or "",
            "labels": meta.get("labels") or "",
            "taxpolicy": meta.get("taxpolicy") or "",
            "abolishdate": meta.get("abolishdate") or "",
            "url": item.get("url") or f"{FGK_BASE}/zcfgk/{code_id}/",
        })
    return out


def poll_chinatax_fgk(code_id: str = "c102416", size: int = 20, pages: int = 1) -> list[dict]:
    """税务总局法规库结构化轮询（多页可覆盖历史年份）。

    POST getFileListByCodeId；按规范化文号/URL 去重，单页失败不影响其他页。
    """
    channel_id = _discover_channel_id(code_id)
    if not channel_id:
        return []
    seen, out = set(), []
    for page in range(1, max(1, pages) + 1):
        for it in _fgk_page(code_id, channel_id, page, size):
            key = re.sub(r"\s+", "", it.get("doc_no") or "") or it["url"]
            if key in seen:
                continue
            seen.add(key)
            out.append(it)
    return out

