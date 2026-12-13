"""提取层：Trafilatura（网页正文/元信息）+ pypdf（PDF 文本层）。docling 未接入（重依赖）。"""
import re
import time
import ssl
from urllib.parse import urlsplit
import httpx
try:
    import trafilatura
except ImportError:  # 基础运行环境允许先使用轻量提取，安装可选依赖后自动增强
    trafilatura = None
from pypdf import PdfReader
from .. import config
from . import safety

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36"


def _fetch_once(url: str, timeout: int | None = None) -> tuple[bytes, str, str]:
    """安全抓取：URL 校验 → 下载 → 重定向复检 → 大小/类型检查。返回 (body, final_url, content_type)。"""
    safety.validate_url(url)
    timeout = timeout or config.INGEST_TIMEOUT
    # Hunan's legacy server rejects the default key-share curve; preserve CA/hostname checks.
    tls = True
    if urlsplit(url).hostname == 'www.hunan.gov.cn':
        tls = ssl.create_default_context()
        tls.set_ecdh_curve('prime256v1')
    with httpx.Client(follow_redirects=False, timeout=timeout, verify=tls, headers={"User-Agent": UA}) as client:
        current = url
        for _ in range(6):
            safety.validate_url(current)
            with client.stream("GET", current) as resp:
                if resp.is_redirect:
                    from urllib.parse import urljoin
                    current = urljoin(current, resp.headers.get("location", ""))
                    safety.validate_redirected_url(url, current)
                    continue
                resp.raise_for_status()
                safety.check_download(resp)
                chunks, size = [], 0
                for chunk in resp.iter_bytes():
                    size += len(chunk)
                    if size > config.INGEST_MAX_DOWNLOAD_BYTES:
                        raise ValueError("下载超出大小上限")
                    chunks.append(chunk)
                return b"".join(chunks), str(resp.url), resp.headers.get("Content-Type", "")
        raise ValueError("重定向次数超出限制")


def fetch(url: str, timeout: int | None = None, retries: int = 2) -> tuple[bytes, str, str]:
    """Retry only transient failures. Certificate/access/validation errors fail immediately."""
    retries = max(0, min(retries, 3))
    for attempt in range(retries + 1):
        delay = 0.3 * (attempt + 1)
        try:
            return _fetch_once(url, timeout)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in (429, 500, 502, 503, 504) or attempt >= retries:
                raise
            retry_after = exc.response.headers.get('Retry-After', '')
            if retry_after.isdigit():
                delay = min(10, int(retry_after))
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            message = str(exc).lower()
            if any(x in message for x in ('certificate', 'ssl', 'bad_ecpoint')) or attempt >= retries:
                raise
        time.sleep(delay)


# 法规库详情页固定导航/工具栏噪声；抓取结果只保留可追溯的正文段落
_NAV_EXACT = {"全部", "文件", "解读", "精准", "模糊", "收藏", "分享", "订阅", "注释"}
_NAV_PREFIXES = ("分享到", "收藏 订阅", "已推送", "字体：", "成文日期：", "语音播报",
                 "忘记密码", "此稿件无标签", "关联解读", "关联文件", "关联问答")


def _strip_nav(md: str) -> str:
    out = []
    for p in re.split(r"\n{2,}", md or ""):
        p = p.strip()
        if not p or p in _NAV_EXACT or p.startswith(_NAV_PREFIXES):
            continue
        # 短且无句读的多为栏目/标签词（如「自然人,增值税」），不作为正文
        if len(p) < 16 and not re.search(r"[。：:；;]", p):
            continue
        out.append(p)
    return "\n\n".join(out)


def extract_web(html: bytes, url: str) -> dict:
    """网页正文与元信息提取（Trafilatura）。不能假设提取完整，记录缺失。"""
    warnings = []
    from lxml import html as lhtml
    # Honor document encoding (official sites include UTF-8 and GB-family pages).
    try:
        decoded = html.decode('utf-8-sig')
    except UnicodeDecodeError:
        decoded = html.decode('gb18030', errors='replace')
    tree = lhtml.fromstring(decoded)
    txt = lhtml.tostring(tree, encoding="unicode")
    # 先精度、后召回；召回分支会带回站点导航，需按已知噪声清洗
    if trafilatura:
        md = trafilatura.extract(txt, include_tables=True, include_links=False,
                                 output_format="markdown", favor_precision=True) or ""
        if len(_strip_nav(md)) < 80:
            md = trafilatura.extract(txt, include_tables=True, include_links=False,
                                     output_format="markdown", favor_recall=True) or ""
    else:
        article = tree.xpath('//article | //main | //body')
        md = (article[0].text_content() if article else tree.text_content()).strip()
    md = _strip_nav(md)
    meta = trafilatura.extract_metadata(txt) if trafilatura else None
    title = getattr(meta, "title", "") if meta else ""
    title = title or (tree.xpath('//title/text()') or [""])[0].strip()
    author = getattr(meta, "author", "") if meta else ""
    date = getattr(meta, "date", "") if meta else ""
    # Official metadata is more reliable than a guessed date in body text.
    def tag(name):
        values = tree.xpath('//meta[translate(@name,"ABCDEFGHIJKLMNOPQRSTUVWXYZ","abcdefghijklmnopqrstuvwxyz")=$name]/@content', name=name.lower())
        return values[0].strip() if values else ""
    title = tag('ArticleTitle') or title
    date = tag('PubDate') or tag('publishdate') or tag('ArticleDate')
    if not date:
        visible = tree.text_content()
        match = re.search(r'(?:发布时间|发布日期|日期|时间)[：:\s]+(\d{4}[-年/]\d{1,2}[-月/]\d{1,2})', visible)
        date = match.group(1).replace('年','-').replace('月','-').replace('/','-') if match else ''
    issuer = tag('ContentSource') or tag('Source')
    # A cited regulation number is not the document's own identity.
    doc_no = tag('DocumentNumber') or tag('WenHao')
    if not doc_no and not any(x in title for x in ('答记者问','解读','咨询','请问','一文了解')):
        match = re.search(r'(?:国资发[\u4e00-\u9fff]{0,8}|财会|财税|汇发|税总发|海关总署公告)[〔\[]\d{4}[〕\]]\s*\d+号', title)
        doc_no = match.group(0) if match else ''
    if not md.strip():
        warnings.append("正文提取为空（可能为反爬/脚本渲染页或纯附件型公告）")
    elif "附件：" in md or "附件:" in md:
        warnings.append("正文含附件链接，附件内容未解析，全文以官方原文为准")
    if not title:
        warnings.append("未提取到标题")
    return {
        "title": title, "author": author, "publish_date": date, "journal": getattr(meta, "sitename", "") if meta else "", "issuer": issuer, "doc_no": doc_no,
        "content_md": md, "content_text": re.sub(r"\n{3,}", "\n\n", md),
        "parse_warnings": warnings,
    }


def extract_pdf(raw: bytes, url: str) -> dict:
    """PDF 文本层提取（pypdf）；扫描件/复杂表格需 docling，标记解析警告。"""
    import io
    warnings = []
    try:
        reader = PdfReader(io.BytesIO(raw))
        pages = len(reader.pages)
        texts = []
        for p in reader.pages:
            t = p.extract_text() or ""
            texts.append(f"[PDF 第 {len(texts)+1} 页]\n" + t)
        content = "\n\n".join(texts) if any(re.sub(r"\[PDF 第 \d+ 页\]", "", t).strip() for t in texts) else ""
        meta = reader.metadata or {}
        title = getattr(meta, "title", "") or ""
        if not content.strip():
            warnings.append("PDF 无可提取文本（可能为扫描件，需 OCR）")
        return {"title": title, "author": getattr(meta, "author", "") or "",
                "content_text": content, "content_md": content,
                "pages": str(pages), "parse_warnings": warnings}
    except Exception as e:
        return {"title": "", "content_text": "", "content_md": "",
                "parse_warnings": [f"PDF 解析失败（不登记为成功）：{e}"]}
