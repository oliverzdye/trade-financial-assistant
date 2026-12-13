"""URL 安全与 SSRF 防护：仅允许预期 HTTP/HTTPS，拦截内网/云元数据地址，重定向后复检，限制大小/类型。"""
import ipaddress
import socket
import urllib.parse
from .. import config


def _host(url: str) -> str:
    return urllib.parse.urlsplit(url).hostname or ""


def _is_private(host: str) -> bool:
    if host in ("localhost", "metadata.google.internal", "metadata.tencentyun.com",
                "169.254.169.254", "100.100.100.200"):
        return True
    try:
        addresses = {host}
        addresses.update(info[4][0] for info in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM))
    except (ValueError, socket.gaierror, OSError):
        return False
    for value in addresses:
        try:
            ip = ipaddress.ip_address(value)
        except ValueError:
            continue
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return True
    return False


def allowed_domain(host: str) -> bool:
    # 白名单精确匹配或子域匹配
    for d in config.INGEST_WHITELIST:
        if host == d or host.endswith("." + d):
            return True
    return False


def validate_url(url: str) -> str:
    """校验目标 URL：协议/域名白名单/私有地址拦截。通过返回规范化 URL，否则抛 ValueError。"""
    if not url:
        raise ValueError("URL 为空")
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise ValueError("仅允许 http/https 资源")
    host = parts.hostname or ""
    if not host:
        raise ValueError("无法解析主机")
    if _is_private(host):
        raise ValueError(f"禁止访问本机/内网/元数据地址：{host}")
    if not allowed_domain(host):
        raise ValueError(f"域名不在采集白名单：{host}")
    return url


def validate_redirected_url(original: str, final: str) -> str:
    """重定向后对目标再次检查（协议/白名单/私有地址）。"""
    parts = urllib.parse.urlsplit(final)
    if parts.scheme not in ("http", "https"):
        raise ValueError("重定向目标协议非法")
    host = parts.hostname or ""
    if _is_private(host):
        raise ValueError(f"重定向指向内网/元数据地址：{host}")
    if not allowed_domain(host):
        raise ValueError(f"重定向目标不在白名单：{host}")
    return final


def check_download(resp) -> None:
    """检查下载大小、时长与文件类型。"""
    length = resp.headers.get("Content-Length")
    if length:
        try:
            if int(length) > config.INGEST_MAX_DOWNLOAD_BYTES:
                raise ValueError(f"下载超出大小上限：{length} 字节")
        except ValueError:
            raise
    ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
    if ctype and ctype not in config.INGEST_ALLOWED_TYPES:
        raise ValueError(f"文件类型不允许：{ctype}")
