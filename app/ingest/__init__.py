"""采集子系统（分层架构）：

1. 采集层   Scrapy（主框架，列表页→详情页→附件链接） + 来源适配器（白名单栏目，含 fgk 结构化接口）
2. 提取层   Trafilatura（网页正文/元信息） + pypdf（PDF 文本层，docling 可选未接入）
3. 审核层   待审核队列 → 人工审核 → 关联研究库（规定/案例/内部知识）
4. 研究层   复用现有研究库、专题、项目（本产品实现，非开源组件职责）

组件与许可证记录见 docs/ingest.md。
"""
__version__ = "0.1.0"

COMPONENTS = [
    {"name": "scrapy", "version": "2.20.0", "license": "BSD-3-Clause",
     "role": "采集主框架（调度/中间件/管道）"},
    {"name": "trafilatura", "version": "已安装", "license": "GPL-3.0-or-later（另有 Apache 可选，见 LICENSE）",
     "role": "网页正文与元信息提取"},
    {"name": "pypdf", "version": "已安装", "license": "BSD-3-Clause",
     "role": "PDF 文本层提取"},
    {"name": "scrapy-playwright", "version": "未接入", "license": "BSD-3-Clause",
     "role": "动态页面渲染（按需启用，当前样本无需浏览器）"},
    {"name": "docling", "version": "未接入", "license": "MIT（依赖需分别核查）",
     "role": "PDF 结构化解析（重依赖，留作独立服务）"},
    {"name": "crawlee", "version": "未采用", "license": "Apache-2.0",
     "role": "Node/TS 方案，现有后端为 Python，避免双运行时"},
    {"name": "crawl4ai", "version": "未采用", "license": "Apache-2.0",
     "role": "与 Scrapy 职责重复，不重复接入"},
]
