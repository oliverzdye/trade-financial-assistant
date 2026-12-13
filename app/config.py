"""业务政策研究工作台 · 全局配置

敏感配置（密钥/令牌/连接信息）一律通过环境变量管理，禁止硬编码入库。
环境变量命名规范：统一前缀 ``TFA_``，按类别组织——
    TFA_ENV                运行环境（development / testing / production）
    TFA_APP_HOST/PORT      服务监听（可选）
    TFA_DB_PATH            SQLite 数据库路径（可选，默认 data/research.db）
    TFA_AI_API_KEY         AI 模型密钥（敏感，生产必填）
    TFA_AI_BASE_URL        AI 接口地址
    TFA_AI_MODEL           模型名
    TFA_AI_MAX_TOKENS      单次输出上限
    TFA_AI_TIMEOUT         请求超时（秒）
    TFA_POLICY_FEED_ENABLED 政策实时监测开关
旧变量名（DEEPSEEK_API_KEY / DB_PATH 等）作为兼容别名保留，读取时发出弃用提示。

加载顺序：系统环境变量 > 项目根目录 .env（仅本地开发用，不提交仓库）。
"""
import os
import warnings

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")

_VALID_ENVS = ("development", "testing", "production")


def _load_dotenv(path: str | None = None) -> None:
    """极简 .env 加载：KEY=VALUE、# 注释、export 前缀；系统环境变量优先。
    生产环境（TFA_ENV=production，来自系统环境）禁用 .env，仅使用平台注入的环境变量。"""
    if os.environ.get("TFA_ENV") == "production":
        return
    path = path or os.path.join(BASE_DIR, ".env")
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[7:].strip()
            if "=" not in line:
                continue
            k, _, v = line.partition("=")
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if k and k not in os.environ:
                os.environ[k] = v


_load_dotenv()


def _env(name: str, default: str = "", *, aliases: tuple[str, ...] = (),
         secret: bool = False, deprecate_aliases: bool = True) -> str:
    """读取环境变量：规范名优先，兼容别名兜底；secret 值不打印。"""
    if name in os.environ:
        return os.environ[name]
    for a in aliases:
        if a in os.environ:
            if deprecate_aliases:
                warnings.warn(f"环境变量 {a} 已弃用，请改用 {name}", DeprecationWarning, stacklevel=2)
            return os.environ[a]
    return default


def _int_env(name: str, default: int, aliases: tuple[str, ...] = ()) -> int:
    try:
        return int(_env(name, str(default), aliases=aliases))
    except (TypeError, ValueError):
        warnings.warn(f"环境变量 {name} 不是有效整数，回退默认值 {default}")
        return default


def _bool_env(name: str, default: bool) -> bool:
    v = _env(name, "").strip().lower()
    if v in ("1", "true", "yes", "on"):
        return True
    if v in ("0", "false", "no", "off"):
        return False
    return default


# ---------- 运行环境 ----------
APP_ENV = _env("TFA_ENV", "development")
APP_HOST = _env("TFA_APP_HOST", "0.0.0.0")
APP_PORT = _int_env("TFA_APP_PORT", 8001)
API_TOKEN = _env("TFA_API_TOKEN", "")
ALLOWED_ORIGINS = tuple(x.strip() for x in _env(
    "TFA_ALLOWED_ORIGINS", "http://localhost:8001,http://127.0.0.1:8001"
).split(",") if x.strip())

# ---------- 数据 ----------
DB_PATH = _env("TFA_DB_PATH", os.path.join(DATA_DIR, "research.db"), aliases=("DB_PATH",))

# ---------- AI 解读（DeepSeek） ----------
AI_API_KEY = _env("TFA_AI_API_KEY", "", aliases=("DEEPSEEK_API_KEY",), secret=True)
AI_BASE_URL = _env("TFA_AI_BASE_URL", "https://api.deepseek.com/v1", aliases=("DEEPSEEK_BASE_URL",))
AI_MODEL = _env("TFA_AI_MODEL", "deepseek-chat", aliases=("DEEPSEEK_MODEL",))
AI_MAX_TOKENS = _int_env("TFA_AI_MAX_TOKENS", 900, aliases=("DEEPSEEK_MAX_TOKENS",))
AI_TIMEOUT = _int_env("TFA_AI_TIMEOUT", 60, aliases=("DEEPSEEK_TIMEOUT",))

# 兼容别名（供既有模块引用，建议后续统一改为 AI_*）
DEEPSEEK_API_KEY = AI_API_KEY
DEEPSEEK_BASE_URL = AI_BASE_URL
DEEPSEEK_MODEL = AI_MODEL
DEEPSEEK_MAX_TOKENS = AI_MAX_TOKENS
DEEPSEEK_TIMEOUT = AI_TIMEOUT

# ---------- Production source policy: samples and curated summaries are never served ----------
DATA_MODE = "real"
REGULATION_SOURCES = "captured"

# 明确失效的状态：列表默认排除，避免展示已失效/未生效条目
INACTIVE_STATUSES = ("已废止", "全文废止", "部分被条例替代", "征求意见", "失效")
ACTIVE_STATUS_LABEL = "现行有效"

# 采集翻页数（每页 20 条），用于覆盖非 2026 年的历史条目
INGEST_FGK_PAGES = max(1, min(20, int(_env("TFA_INGEST_FGK_PAGES", "8"))))

# ---------- 政策监测 ----------
POLICY_FEED_ENABLED = _bool_env("TFA_POLICY_FEED_ENABLED", False)

# 税务总局法规库：结构化接口返回 www 主机，但正文详情页实际由 fgk 主机提供
FGK_DETAIL_HOST = "fgk.chinatax.gov.cn"


def validate() -> tuple[list[str], list[str]]:
    """启动前校验配置。返回 (warnings, errors)；errors 非空时应终止启动。"""
    warnings_, errors = [], []

    if APP_ENV not in _VALID_ENVS:
        errors.append(f"TFA_ENV 取值非法：{APP_ENV}，应为 {_VALID_ENVS}")

    # 数据库父目录可写性
    db_dir = os.path.dirname(os.path.abspath(DB_PATH))
    if db_dir and not os.access(db_dir, os.W_OK):
        warnings_.append(f"数据库目录不可写：{db_dir}")

    # AI 密钥
    if not AI_API_KEY:
        if APP_ENV == "production":
            errors.append("生产环境必须设置 TFA_AI_API_KEY（禁止硬编码密钥入库）")
        else:
            warnings_.append("未设置 TFA_AI_API_KEY：AI 解读功能不可用（功能降级，不阻断启动）")
    else:
        if len(AI_API_KEY) < 16 or " " in AI_API_KEY:
            errors.append("TFA_AI_API_KEY 疑似非法（过短或含空格），请检查")
        if AI_API_KEY.startswith(("'", '"')):
            errors.append("TFA_AI_API_KEY 疑似被引号包裹，请去除引号")

    if APP_ENV == "production" and not API_TOKEN:
        errors.append("生产环境必须设置 TFA_API_TOKEN，以保护写入接口")

    return warnings_, errors


# ---------- 业务与专业专题 ----------
BUSINESSES = {
    "A": {"name": "期现结合的大宗商品贸易",
           "desc": "LPG、煤炭、焦炭、化学品等商品的进口、出口、转口与国内贸易，"
                   "现货与期货、衍生品、融资及跨境结算紧密结合。研究需串联现货合同、库存、衍生品、资金与结算。"},
    "B": {"name": "新能源电池研发试制及加工服务",
           "desc": "向头部车企提供动力电池研发试制服务，探索进料/来料加工模式，未来拓展化工材料供应。"
                   "重点辨识研发服务、加工服务、样品销售及混合安排的材料所有权、成果归属与质量责任。"},
    "C": {"name": "与集团内化工工厂合作",
           "desc": "向集团内工厂供应 LPG 等化工原材料，探索从原料购销转为委托加工或其他合作模式，"
                   "研究货权、价格与生产风险、收益与资金负担变化，分别评价贸易公司、工厂与集团整体影响。"},
}
FIELDS = {
    "accounting": "会计准则应用",
    "tax": "税务条例及法规应用",
    "treasury": "资金管理",
    "sasac": "国资监管要求应用",
}

# ---------- 状态体系（文本+图标，不只靠颜色） ----------
VERIF_STATUS = {
    "verified":   {"label": "已核实", "icon": "✔"},
    "unverified": {"label": "未核实", "icon": "▲"},
    "captured":   {"label": "原文已保存", "icon": "◉"},
    "demo":       {"label": "演示数据，未经专业核实", "icon": "⚑"},
}
REVIEW_STATUS = {"draft": "草稿", "pending_review": "待复核", "reviewed": "已复核"}
REPORT_KINDS = {
    "topic": "专题研究报告", "compare": "业务方案比较报告", "memo": "会计处理备忘录",
    "tax_cash": "税务及资金影响分析", "risk": "风险与证据清单", "approval": "审批及执行建议",
}

# ---------- 结论来源分级 ----------
ORIGIN_LEVELS = {
    "official": "来源明确支持的结论",
    "research": "基于业务事实的研究判断",
    "pending":  "待确认事项",
}

# ---------- 真实政策数据接入状态（当前未接入前端，仅保留采集能力） ----------
POLICY_SOURCES = [
    {"name": "财政部", "url": "https://www.mof.gov.cn/gkzt/caizhengwengao/"},
    {"name": "国家税务总局", "url": "https://fgk.chinatax.gov.cn/"},
    {"name": "国资委", "url": "https://www.sasac.gov.cn/n2588035/n2588320/index.html"},
    {"name": "生态环境部", "url": "https://www.mee.gov.cn/xxgk2018/xxgk/xxgk02/"},
    {"name": "海关总署", "url": "http://www.customs.gov.cn/customs/302249/302266/index.html"},
]
INSIGHT_FIRMS = {"PwC": "普华永道", "Deloitte": "德勤", "EY": "安永", "KPMG": "毕马威"}
INSIGHT_SOURCES = [
    {"firm": "PwC", "url": "https://www.pwccn.com/zh/tax-services.html"},
    {"firm": "Deloitte", "url": "https://www.deloitte.com.cn/zh/tax"},
]

# 首版不做：自动记账、纳税申报、交易执行、资金调度
OUT_OF_SCOPE = ["自动记账", "纳税申报", "交易执行", "资金调度"]

# ---------- 采集子系统（分层：Scrapy 采集 / Trafilatura 正文 / pypdf 文档） ----------
INGEST_WHITELIST = {  # 域名白名单（采集仅限预期域名，来源适配器自行细化栏目）
    "fgk.chinatax.gov.cn", "www.chinatax.gov.cn", "guangdong.chinatax.gov.cn",
    "mof.gov.cn", "sasac.gov.cn", "www.gov.cn", "www.moj.gov.cn", "gzw.gz.gov.cn", "www.hunan.gov.cn", "www.cicpa.org.cn", "www.mee.gov.cn", "static.cninfo.com.cn",
    "www.customs.gov.cn", "www.safe.gov.cn",
    "www2.deloitte.com", "www.deloitte.com.cn", "www.pwccn.com",
    "kpmg.com", "www.ey.com",
}
ACCOUNTING_POLICY_LISTS = {
    f"https://kjs.mof.gov.cn/{slug}/": name
    for slug, name in (
        ("gongzuotongzhi", "工作通知"),
        ("zhengcefabu", "政策发布"),
        ("zhengcejiedu", "政策解读"),
    )
}
POLICY_LISTS = {
    **{
        url: ("index_{}.htm", 1, rf"/{url.rstrip('/').rsplit('/', 1)[-1]}/\d{{6}}/t\d{{8}}_\d+\.htm", ())
        for url in ACCOUNTING_POLICY_LISTS
    },
    "https://www.safe.gov.cn/safe/zcfg/index.html": (
        "index_{}.html", 2, r"/safe/\d{4}/\d{4}/\d+\.html", ()),
    "https://www.moj.gov.cn/pub/sfbgw/flfggz/flfggzbmgz/index.html": (
        "index_{}.html", 1, r"/pub/sfbgw/flfggz/flfggzbmgz/\d{6}/t\d{8}_\d+\.html",
        ("中央企业", "国有资产", "国有资本", "国家出资企业", "国有企业")),
}
INGEST_POLICY_PAGES = max(1, min(30, int(_env("TFA_INGEST_POLICY_PAGES", "3"))))
INGEST_DEFAULT_FREQ = int(_env("TFA_INGEST_FREQ_SECONDS", "86400"))     # 采集频率（秒）
INGEST_CONCURRENCY = int(_env("TFA_INGEST_CONCURRENCY", "2"))           # 并发
INGEST_TIMEOUT = int(_env("TFA_INGEST_TIMEOUT", "20"))                  # 请求超时（秒）
INGEST_RETRIES = int(_env("TFA_INGEST_RETRIES", "3"))                   # 有限重试
INGEST_BACKOFF_BASE = float(_env("TFA_INGEST_BACKOFF_BASE", "2.0"))     # 指数退避底数
INGEST_MAX_DOWNLOAD_BYTES = int(_env("TFA_INGEST_MAX_BYTES", str(20 * 1024 * 1024)))  # 下载大小上限
INGEST_ALLOWED_TYPES = {"application/pdf", "text/html", "text/plain"}   # 允许文件类型
INGEST_SNAPSHOT_DIR = _env("TFA_INGEST_SNAPSHOT_DIR", os.path.join(DATA_DIR, "snapshots"))
INGEST_ARTIFACT_DIR = _env("TFA_INGEST_ARTIFACT_DIR", os.path.join(DATA_DIR, "artifacts"))
