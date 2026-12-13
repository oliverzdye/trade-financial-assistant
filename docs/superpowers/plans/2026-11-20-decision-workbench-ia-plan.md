# Decision Workbench IA Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 将现有内容型研究页面重构为以财务决策任务为入口、以证据和事项进度为主线的工作台。

**Architecture:** 保留现有 FastAPI API 和 SQLite 数据模型，在原生 JavaScript 路由层增加任务入口、事项上下文和证据摘要。首页、专题详情、事项详情和报告详情共享同一套任务与状态视觉语言。

**Tech Stack:** FastAPI, SQLite, 原生 JavaScript, CSS

**Spec:** `docs/superpowers/specs/2026-11-20-decision-workbench-ia-design.md`

## Global Constraints

- 保留 FastAPI、SQLite 和原生 JavaScript 技术栈。
- 保留现有专题、法规、案例、项目和报告数据接口。
- 不引入行情数据和碳价功能。
- 研究结论继续区分来源支持、研究判断和待确认事项。
- 移动端固定工作台、研究、事项、材料四个主入口。

## Review Focus

- 没有项目和没有报告的首次使用者仍能从首页进入有效任务。
- 任务入口带入业务和关键词后，专题筛选和新建事项参数保持一致。
- 专题缺少场景或风险数据时，不显示空章节和空目录链接。
- 事项包含待补资料时，进度与下一步动作保持一致。
- 移动端长表格和长原文不压缩成单字纵排。

### Task 1 任务入口与工作台

**Files:**
- Modify: `app/static/js/app.js:118-137`
- Modify: `app/static/css/style.css:226-250`
- Modify: `app/static/index.html:17-31`

**Interfaces:**
- Consumes: existing `META.businesses`, `/api/dashboard`, `/api/topics`
- Produces: task cards linking to `#/topics?intent=<intent>` and `#/projects/new?intent=<intent>`

- [ ] 重写首页首屏为四个决策任务入口，保留关键词检索作为辅助入口。
- [ ] 为任务入口增加任务描述、第一步动作和适用角色。
- [ ] 将“继续研究”改成“我的决策事项”，显示待补资料和材料状态。
- [ ] 调整移动端任务卡为单列，并保持首屏可操作。
- [ ] 运行 `node --check app/static/js/app.js`。

### Task 2 研究入口与专题详情

**Files:**
- Modify: `app/static/js/app.js:164-260`
- Modify: `app/static/css/style.css:251-330`

**Interfaces:**
- Consumes: existing `/api/topics`, `/api/topics/{id}`, `META.fields`, `META.businesses`
- Produces: intent-aware research entry and five-section topic detail

- [ ] 支持 `intent` 参数并在研究入口展示当前任务上下文。
- [ ] 重写专题列表卡片，显示证据数量、业务影响和下一步动作。
- [ ] 将专题详情重排为结论摘要、适用条件、证据、业务影响、下一步。
- [ ] 保留原有七段数据的可追溯内容，但将技术性长文折叠。
- [ ] 按数据存在性生成目录，空章节不产生链接。
- [ ] 运行 `node --check app/static/js/app.js`。

### Task 3 决策事项流程

**Files:**
- Modify: `app/static/js/app.js:439-570`
- Modify: `app/static/css/style.css:300-340`

**Interfaces:**
- Consumes: existing `/api/projects`, `/api/projects/{id}`, `/api/projects/{id}/facts`, `/api/projects/{id}/analyses`, `/api/projects/{id}/comparisons`, `/api/reports`
- Produces: intent-aware project creation and five-step progress flow

- [ ] 新建事项页面展示任务上下文、问题定义和业务类型。
- [ ] 事项详情顶部展示问题、当前状态、待补资料和五步进度。
- [ ] 每个步骤提供明确的下一步按钮。
- [ ] 保留事实、分析、比较和报告的现有编辑能力。
- [ ] 运行 Python 单元测试与 JavaScript 检查。

### Task 4 决策材料与验证

**Files:**
- Modify: `app/static/js/app.js:667-741`
- Modify: `app/static/css/style.css:156-168`
- Modify: `docs/experience-redesign.md`

**Interfaces:**
- Consumes: existing `/api/reports`, `/api/reports/generate`, `/api/reports/{id}`
- Produces: report list grouped by decision item and clearer review state

- [ ] 报告中心显示来源事项、审阅状态和下一步操作。
- [ ] 报告详情固定展示引用状态、审阅状态和免责声明。
- [ ] 更新体验文档，记录新的决策工作台路径。
- [ ] 运行 `python3 -m unittest discover -s tests -q`。
- [ ] 运行 `node --check app/static/js/app.js`。
- [ ] 运行 `python3 -m compileall -q app scripts tests`。
