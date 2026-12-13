"""多源聚合器（借鉴 tax-policy-search 项目 scripts/tax_aggregator.py 的三段式设计：
并发采集 -> Jaccard 标题去重 -> 权威度排序。该仓库未附 LICENSE，此处仅借鉴其
公开博文描述的通用算法结构（trigram Jaccard / authority rank），实现为原创。

https://github.com/huang-doudou567/tax-policy-search
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from .. import config
from ..data import fetcher

# 权威度排序：法律/法规库 > 部委门户 > 交易所 > 专业机构解读
_AUTHORITY = [
    {"names": ["国家法律法规数据库", "财政部"], "rank": 0},
    {"names": ["国家税务总局", "国家税务总局法规库", "国资委", "生态环境部", "海关总署",
               "国家外汇管理局", "欧盟委员会"], "rank": 1},
    {"names": ["上海环境能源交易所"], "rank": 2},
    {"names": list(config.INSIGHT_FIRMS.values()), "rank": 3},
]


def authority_rank(source_name: str) -> int:
    for g in _AUTHORITY:
        if source_name in g["names"]:
            return g["rank"]
    return 99


def jaccard_similarity(s1: str, s2: str) -> float:
    """字符三元组 Jaccard 相似度，用于跨源标题去重"""
    if not s1 or not s2:
        return 0.0

    def trigrams(s):
        s = s.lower().strip()
        return {s[i:i + 3] for i in range(len(s) - 2)} if len(s) >= 3 else {s}

    t1, t2 = trigrams(s1), trigrams(s2)
    if not t1 or not t2:
        return 0.0
    return len(t1 & t2) / len(t1 | t2)


def deduplicate(items: list, threshold: float = 0.7) -> list:
    """按标题相似度去除跨源重复条目，保留权威度更高者"""
    items = sorted(items, key=lambda x: x.get("_authority_rank", 99))
    deduped = []
    for item in items:
        title = item.get("title", "")
        if any(jaccard_similarity(title, e.get("title", "")) >= threshold for e in deduped):
            continue
        deduped.append(item)
    return deduped


def _poll_one(source: dict) -> list:
    """单个源的标题启发式轮询（复用 fetcher 的页面抓取与正则提取）"""
    html = fetcher._fetch_url(source["url"], timeout=8)
    if not html:
        return []
    import re
    out = []
    for m in re.finditer(
            r">([^<>]{8,60}(?:通知|公告|办法|条例|意见|指引|解读|观察|快讯|评论))</", html):
        out.append({"title": m.group(1).strip(), "issuer": source["name"], "url": source["url"]})
    return out


def discover_all() -> list:
    """并发轮询全部信源（政府 + 专业机构 + 结构化法规接口），去重并按权威度排序"""
    gov = [{"name": s["name"], "url": s["url"]} for s in config.POLICY_SOURCES]
    firm = [{"name": config.INSIGHT_FIRMS[x["firm"]], "url": x["url"]}
            for x in config.INSIGHT_SOURCES]
    items = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(_poll_one, s): s for s in gov + firm}
        # 结构化源：税务总局法规库 REST 接口（移植 cn-law-hub 模式）单独提交
        futures[pool.submit(fetcher.poll_chinatax_fgk)] = {"name": "国家税务总局法规库"}
        for fut in as_completed(futures, timeout=25):
            src = futures[fut]
            try:
                for it in fut.result():
                    issuer = it.get("issuer") or src["name"]
                    it.setdefault("issuer", src["name"])
                    it["_authority_rank"] = authority_rank(issuer)
                    items.append(it)
            except Exception:
                continue
    items = deduplicate(items)
    items.sort(key=lambda x: (x.get("_authority_rank", 99), x["title"]))
    return items
