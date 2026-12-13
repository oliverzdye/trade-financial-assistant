"""来源适配器：针对白名单栏目/站点，返回规范化字段。区分网页发布/文件发布/生效日期，不确定字段留空并标记待核实。"""
import json
import re
import urllib.parse
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from .. import config
from . import extract, safety


def _fgk_detail_url(url: str) -> str:
    """结构化接口给出的详情 URL 在 www 主机上是 404，正文实际由 fgk 主机提供。"""
    if not url:
        return ""
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    if host in ("www.chinatax.gov.cn", "chinatax.gov.cn"):
        return urllib.parse.urlunsplit(("https", config.FGK_DETAIL_HOST, parts.path, parts.query, ""))
    return url


def _fgk_one(it: dict, timeout: int | None, retries: int = 2) -> dict:
    url = _fgk_detail_url(it.get("url") or "")
    rec = {
        "title": it.get("title"), "doc_no": it.get("doc_no") or "",
        "issuer": it.get("issuer") or "国家税务总局法规库",
        "publish_date": (it.get("publish_date") or "")[:10],
        "file_date": (it.get("file_date") or "")[:10],
        "effective_date": "",  # 接口未给出生效日期，留空待核实，不臆造
        "labels": it.get("labels") or "", "taxpolicy": it.get("taxpolicy") or "",
        "abolishdate": it.get("abolishdate") or "", "level": it.get("level") or "",
        "url": url, "content_text": "", "content_md": "", "raw": b"",
        "parse_warnings": [],
    }
    if not url:
        rec["parse_warnings"].append("详情 URL 缺失")
        return rec
    try:
        raw, final_url, _ = extract.fetch(url, timeout, retries=retries)
        meta = extract.extract_web(raw, final_url)
        rec["raw"] = raw
        rec["url"] = final_url
        rec["content_text"] = meta.get("content_text") or ""
        rec["content_md"] = meta.get("content_md") or ""
        rec["parse_warnings"] = list(meta.get("parse_warnings") or [])
        if not rec["publish_date"] and meta.get("publish_date"):
            rec["publish_date"] = meta["publish_date"][:10]
        if not rec["content_text"].strip():
            rec["parse_warnings"].append("正文提取为空，不登记为成功")
    except Exception as e:
        rec["parse_warnings"].append(f"详情页抓取失败：{str(e)[:120]}")
    if not rec["doc_no"]:
        rec["parse_warnings"].append("文号未提取，待核实")
    return rec


def gov_fgk(source) -> list[dict]:
    """法规库结构化接口（多页跨年份）→ 并发抓取详情页原文（真实正文 + 原始快照）。

    只登记确实取到正文的记录；正文为空或抓取失败明确写入 parse_warnings，不伪造成功。
    """
    from ..data import fetcher
    pages = getattr(config, "INGEST_FGK_PAGES", 1)
    rows = fetcher.poll_chinatax_fgk("c102416", size=20, pages=pages)
    timeout = source.get("timeout")
    with ThreadPoolExecutor(max_workers=max(1,min(4,source.get("concurrency") or 2))) as pool:
        return list(pool.map(lambda it: _fgk_one(it, timeout, retries=source.get("retries", 2)), rows))


def source_kind(url: str) -> str:
    host = urllib.parse.urlsplit(url).hostname or ""
    if host == "static.cninfo.com.cn":
        return "disclosure"
    if host == "www.cicpa.org.cn":
        return "journal"
    if host.endswith(".gov.cn"):
        return "gov"
    return "firm"


def web_detail(url: str, timeout: int | None = None, retries: int = 2) -> dict:
    """Fetch bytes once; detect PDF by signature, independent of URL extension."""
    raw, final_url, ctype = extract.fetch(url, timeout, retries=retries)
    is_pdf = raw.startswith(b"%PDF")
    meta = extract.extract_pdf(raw, final_url) if is_pdf else extract.extract_web(raw, final_url)
    meta.update(url=final_url, raw=raw, source_kind=source_kind(final_url), format="pdf" if is_pdf else "html")
    meta.setdefault("doc_no", "")
    meta.setdefault("issuer", "")
    meta.setdefault("file_date", "")
    meta.setdefault("effective_date", "")
    return meta


def web_list_links(url: str, timeout: int | None = None) -> list[str]:
    """列表页提取详情链接（基于白名单域名内链）。用于 Scrapy 之外的轻量发现。"""
    from lxml import html
    raw, final_url, _ = extract.fetch(url, timeout)
    tree = html.fromstring(raw)
    base = urllib.parse.urlsplit(final_url)
    links = []
    for href in tree.xpath('//a/@href'):
        absu = urllib.parse.urljoin(final_url, href).split('#')[0]
        parts = urllib.parse.urlsplit(absu)
        if parts.scheme in ('http','https') and parts.hostname == base.hostname and absu != final_url:
            if parts.path.lower().endswith(('.htm','.html','.pdf')) and not parts.path.rsplit('/',1)[-1].startswith('index'):
                links.append(absu)
    return list(dict.fromkeys(links))


def accounting_article_url(url):
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    return (parts.scheme in ("http", "https")
            and (host == "mof.gov.cn" or host.endswith(".mof.gov.cn"))
            and bool(re.search(r"/t\d{8}_\d+\.html?$", parts.path)))


def policy_list_pages(source, pages, should_stop):
    """Discover bounded, source-specific detail URLs and report page failures separately."""
    from lxml import html

    root = source["list_url"]
    pattern, first, detail, keywords = config.POLICY_LISTS[root]
    base = urllib.parse.urlsplit(root)
    links = {}
    errors = []
    accounting = root in config.ACCOUNTING_POLICY_LISTS
    page_count = pages or 1
    offset = 0
    while offset < page_count:
        if should_stop():
            break
        url = root if offset == 0 else urllib.parse.urljoin(root, pattern.format(first + offset - 1))
        offset += 1
        try:
            raw, final_url, _ = extract.fetch(url, source["timeout"], retries=source["retries"])
            if urllib.parse.urlsplit(final_url).hostname != base.hostname:
                raise ValueError("栏目重定向到了其他站点")
            try:
                decoded = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                decoded = raw.decode("gb18030")
            if accounting and offset == 1:
                count = re.search(r"^\s*var\s+countPage\s*=\s*([1-9][0-9]*)", decoded, re.MULTILINE)
                if count:
                    official_count = int(count[1])
                    page_count = min(pages, official_count) if pages else official_count
                elif pages == 0:
                    errors.append(f"{url}: 未识别官网总页数，仅采集首页")
            candidates = []
            tree = html.fromstring(decoded)
            anchors = (tree.xpath('//ul[contains(concat(" ",normalize-space(@class)," ")," liBox ")]//a[@href]')
                       if accounting else [])
            for anchor in anchors or tree.xpath("//a[@href]"):
                target = urllib.parse.urlsplit(urllib.parse.urljoin(final_url, anchor.get("href")))
                native = target.hostname == base.hostname and re.fullmatch(detail, target.path)
                listed_mof_article = accounting and anchors and accounting_article_url(target.geturl())
                if not native and not listed_mof_article:
                    if accounting and anchors:
                        errors.append(f"{url}: 列表含未支持的文章地址 {target.geturl()}")
                    continue
                candidates.append(target.path)
                title = anchor.get("title", "") + anchor.text_content()
                if not keywords or any(keyword in title for keyword in keywords):
                    links[urllib.parse.urlunsplit(("https", target.hostname, target.path, "", ""))] = None
            if not candidates:
                raise ValueError("未找到符合栏目路径的详情链接")
        except Exception as exc:
            errors.append(f"{url}: {str(exc)[:120]}")
    return list(links), errors


def catalog_entries():
    return json.loads(Path(config.DATA_DIR, "source_catalog.json").read_text(encoding="utf-8"))


def pdf_fetch(url: str, timeout: int | None = None) -> dict:
    meta = web_detail(url, timeout)
    if meta["format"] != "pdf":
        raise ValueError("目标未返回 PDF 原文件")
    return meta


ADAPTERS = {"gov_fgk": gov_fgk, "web_list": web_list_links, "web_detail": web_detail, "pdf": pdf_fetch}


def catalog_detail(entry: dict, timeout=None, retries=2):
    """Catalog stores URLs and selectors, never manufactured document content."""
    meta = web_detail(entry['url'], timeout, retries=retries)
    if entry.get('pdf_pages'):
        start, end = entry['pdf_pages']
        pages = re.split(r'(?=\[PDF 第 \d+ 页\])', meta['content_text'])
        selected = []
        for page in pages:
            match = re.match(r'\[PDF 第 (\d+) 页\]', page)
            if match and start <= int(match.group(1)) <= end:
                selected.append(page)
        meta['content_text'] = meta['content_md'] = '\n\n'.join(selected)
        meta['parse_warnings'].append(f'仅提取原PDF第{start}至{end}页；完整原文件已保存')
    if entry.get('expected') and entry['expected'] not in meta['content_text']:
        raise ValueError('正文与预期文档不匹配：'+entry['expected'])
    # Reviewed metadata is tied to this catalog URL and checked against the expected text above.
    for field in ('doc_no', 'issuer', 'file_date', 'publish_date', 'effective_date'):
        if field in entry.get('metadata', {}):
            meta[field] = entry['metadata'][field]
    if meta['format'] == 'pdf':
        meta['title'] = entry['label']
    return meta
