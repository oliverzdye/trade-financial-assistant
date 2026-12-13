# 业务政策研究工作台

面向期现结合的大宗商品贸易、新能源电池研发试制与加工服务、集团内化工工厂合作，支持会计、税务、资金和国资监管研究。

## 启动

```bash
pip install -r requirements.txt
python3 run.py
```

浏览器打开 http://localhost:8001 。配置示例见 `.env.example`；密钥通过环境变量或本地 `.env` 注入。AI 未配置或调用失败时明确报错，不生成模拟回答。

生产环境必须设置 `TFA_API_TOKEN`。写入接口与生产环境读取接口要求请求头 `X-TFA-Token`，跨域来源通过 `TFA_ALLOWED_ORIGINS` 配置。正文提取可选用 Trafilatura，基础运行使用轻量提取，安装方式见 `requirements-optional.txt`。

## 数据与采集

默认只使用真实资料。清洁数据库启动时不会植入规定、案例、项目或报告。现有研究专题关联实际取得的原文，案例来自企业公开披露和官方案例；用户项目与报告由用户创建。

```bash
python3 scripts/collect_real_sources.py
python3 scripts/publish_real_research.py
```

采集来源、firstmover 策略参考、真实结果及能力边界见 [采集说明](docs/ingest.md) 和 [逐地址采集清单](docs/acquisition-manifest.json)。网页的“数据来源与采集管理”可手动触发、停止、重试和停用来源。财政部会计司的工作通知、政策发布、政策解读支持分页发现和历史回填。已核实来源的原文保存成功后会进入政策库，征求意见稿按对应状态展示。服务运行时会按来源频率检查近期分页，默认每天更新。外汇局和司法部规章库仍可手动按页采集。

```bash
python3 -m app.ingest.scrapy_spider --accounting --all-pages
```

该命令按官网公布的总页数补齐尚未完成的条目。可用 `--accounting --pages 3` 重抓最新三页。

## 验证

```bash
python3 -m unittest discover -s tests -q
node --check app/static/js/app.js
python3 scripts/verify_real_data.py
```

最后一项需要已启动的后端及本机 Chrome，进行只读 API 与桌面、移动页面巡检。

FastAPI / SQLite / 原生 JavaScript；网页提取使用 Trafilatura，文本型 PDF 使用 pypdf。原始快照与解析文本分别保存，保留版本、来源与 PDF 页码。专业适用性判断应结合具体项目事实。
