"""报告引擎：六类报告的模板生成（可接入 LLM 时由 ai.assist 走增强路径）。
每份报告强制包含：引用、事实、假设、待确认事项、版本与复核状态。"""
from .. import config, database as db
from ..data import seeds

_ENGINE_NOTE = "本报告由模板引擎生成（未接入大模型），内容来自当前项目事实、分析及关联原文，重要结论应结合业务事实审阅。内容仅供决策参考，不构成专业意见。"


def _facts_lines(p):
    out = []
    for kind, label in (("fact", "已知事实"), ("assumption", "假设"), ("pending", "待确认事项")):
        items = p["facts_by"].get(kind, [])
        if items:
            out.append(f"### {label}")
            for x in items:
                out.append(f"- [{x['category']}] {x['key']}：{x['value']}" + (f"（注：{x['note']}）" if x["note"] else ""))
    return out


def _citations_lines(ref_type, ref_id):
    out = ["### 引用来源"]
    if ref_type == "topic":
        t = db.get_topic(ref_id)
        for r in (t or {}).get("rules", []):
            out.append(f"- {r['title']}（{r.get('doc_no') or '来源未提供文号'}，{r.get('issuer')}；"
                       f"来源状态：{config.VERIF_STATUS[r.get('verified', 'unverified')]['label']}；原文：{r.get('source_url') or '未提供'}）")
    elif ref_type == "project":
        p = db.get_project(int(ref_id))
        topic = db.get_topic(p["source_topic_id"]) if p and p.get("source_topic_id") else None
        out.append("- 业务事实与方案比较来自事项内保存的资料")
        if topic:
            out.append(f"- 起始研究专题：{topic['title']}。以下为该专题的参考原文，适用性需按本事项的业务事实核实。")
            out.extend(_citations_lines("topic", topic["id"])[1:-1])
    out.append("- 规定名称、条款与有效状态使用前须以官方原文核实")
    return out


def generate(kind, ref_type, ref_id, title=None, bump_of=None) -> dict:
    if ref_type == "project":
        p = db.get_project(int(ref_id))
        if not p:
            raise ValueError("项目不存在")
        body = _project_report(kind, p)
        title = title or f"{p['title']} · {config.REPORT_KINDS[kind]}"
        citations = _citations_lines("project", ref_id)
    elif ref_type == "topic":
        t = db.get_topic(ref_id)
        if not t:
            raise ValueError("专题不存在")
        body = _topic_report(t)
        title = title or f"{t['title']} · {config.REPORT_KINDS[kind]}"
        citations = _citations_lines("topic", ref_id)
    else:
        raise ValueError("ref_type 取值 project/topic")
    rid = db.save_report(kind, ref_type, str(ref_id), title, body, citations, "template", bump_of)
    return db.get_report(rid)


def _topic_report(t) -> str:
    c = t["content"]
    L = [f"# {t['title']}", "", f"> 研究问题：{t.get('question') or '-'}",
         "", _ENGINE_NOTE, ""]
    L += ["## 一、适用规定", ""]
    for r in t.get("rules", []):
        L.append(f"- {r['title']}（{r.get('doc_no') or '来源未提供文号'}，{r.get('issuer')}，"
                 f"生效 {r.get('effective_date') or '-'}；关系：{r.get('relation') or '相关'}）")
    L += ["", "## 二、规定解读", "### 出台背景", ""]
    L += [f"- {x['text']}〔{config.ORIGIN_LEVELS.get(x.get('origin'), '研究判断')}〕" for x in c["interpretation"]["background"]]
    L += ["", "### 底层逻辑", ""]
    L += [f"- {x['text']}〔{config.ORIGIN_LEVELS.get(x.get('origin'), '研究判断')}〕" for x in c["interpretation"]["logic"]]
    L += ["", "### 核心要素", ""]
    for k, v in c["interpretation"]["elements"].items():
        L.append(f"- **{k}**：" + "；".join(v))
    L += ["", "## 三、关键判断", ""]
    for j in c.get("judgments", []):
        L.append(f"### {j['question']}")
        L.append(f"- 所需事实：{'；'.join(j.get('facts_needed', []))}")
        L.append(f"- 判断依据：{j.get('basis') or '-'}")
        for source in j.get("sources", []):
            L.append(f"- [{source['label']}]({source['url']})")
        for b in j.get("branches", []):
            L.append(f"- 当「{b['when']}」→ {b['conclusion']}")
        if j.get("pending"):
            L.append("- ⚑ 待确认：事实不足，暂不形成确定结论")
        L.append("")
    L += ["## 四、场景分析", ""]
    for s in c.get("scenarios", []):
        L += [f"### {s['title']}", f"- 交易结构：{s['structure']}", f"- 应用要点：{s['application']}", ""]
    L += ["## 五、实践案例", ""]
    for cs in t.get("case_refs", []):
        L.append(f"- {cs['title']}（{cs.get('case_type')}，{config.VERIF_STATUS.get(cs.get('verified'), {}).get('label', '演示')}）")
    if not t.get("case_refs"):
        L.append("- 暂无可引用案例")
    L += ["", "## 六、风险与证据清单", ""]
    L += ["| 风险 | 触发条件 | 核查问题 | 所需资料 | 责任角色 | 状态 |", "|---|---|---|---|---|---|"]
    for r in c.get("risks", []):
        L.append(f"| {r['risk']} | {r['trigger']} | {r['check_question']} | {'、'.join(r.get('materials', []))} | {r.get('owner', '-')} | {r.get('status', '待核查')} |")
    L += ["", "## 七、落地建议", ""]
    for a in c.get("actions", []):
        L += [f"### {a['action']}", f"- 前提条件：{a.get('precondition') or '-'}",
              f"- 实施步骤：{' → '.join(a.get('steps', []))}",
              f"- 复核事项：{'；'.join(a.get('review', []))}", ""]
    L += _citations_lines("topic", t["id"])
    return "\n".join(L)


def _project_report(kind, p) -> str:
    bn = config.BUSINESSES[p["business"]]["name"]
    L = [f"# {p['title']}", "", f"> 业务类型：{bn}", "", _ENGINE_NOTE, ""]
    if kind == "topic":
        L += ["## 一、业务概况", p["description"], ""]
        L += _facts_lines(p) + ["", "## 专业分析（四类）", ""]
        for f, name in config.FIELDS.items():
            a = p["analyses"].get(f, {}).get("content") or "（尚未填写，无可靠依据时不形成结论）"
            L += [f"### {name}", a, ""]
    elif kind == "compare":
        L += ["## 方案比较（单体与集团双视角）", ""]
        for cmp in p["comparisons"]:
            L.append(f"### {cmp['title']}")
            if not cmp["data_sufficient"]:
                L.append("> ⚠ 资料不足：以下为定性比较，假设需逐项核实，不构成精确测算。")
            L.append("")
            L.append("| 维度 | " + " | ".join(s["name"] for s in cmp["schemes"]) + " |")
            L.append("|---|" + "---|" * len(cmp["schemes"]))
            dims = cmp["schemes"][0].get("dimensions") or []
            for i in range(len(dims)):
                row = [dims[i].get("dim", "-")]
                for s in cmp["schemes"]:
                    d = (s.get("dimensions") or [{}] * len(dims))[i] if i < len(s.get("dimensions") or []) else {}
                    row.append(f"单体：{d.get('mono', '-')}<br>集团：{d.get('group', '-')}")
                L.append("| " + " | ".join(row) + " |")
            L += ["", f"**假设**：{cmp.get('assumptions') or '-'}", ""]
    elif kind == "memo":
        L += ["## 会计处理备忘录（草稿）", p["analyses"].get("accounting", {}).get("content")
              or "（尚未填写）", ""]
    elif kind == "tax_cash":
        L += ["## 税务影响（草稿）", p["analyses"].get("tax", {}).get("content") or "（尚未填写）", "",
              "## 资金影响（草稿）", p["analyses"].get("treasury", {}).get("content") or "（尚未填写）", ""]
    elif kind == "risk":
        L += ["## 风险与证据清单", ""]
        for x in p["facts_by"].get("pending", []):
            L.append(f"- ⚑ 待确认：{x['key']} —— {x['value']}" + (f"（影响：{x['note']}）" if x["note"] else ""))
        L += ["", "- 国资监管：请结合关联原文与项目事实形成风险清单", ""]
    else:  # approval
        approval_note = (
            "。还有业务资料待确认，请在提交审批前补齐"
            if p["facts_by"].get("pending") else ""
        )
        L += ["## 审批及执行建议（草稿）", "",
              f"- 按集团授权清单确认审批层级{approval_note}。",
              "- 建议随附：方案比较、定价底稿、十不准对照表", ""]
    L += _facts_lines(p)
    L += ["", ] + _citations_lines("project", str(p["id"]))
    return "\n".join(L)


def dashboard_updates():
    """工作台「相关政策更新」。

    真实模式从审核通过的采集文档生成，字段只写能追溯的事实（标题/机构/日期/原文链接），
    影响与建议不臆造，不使用内置样本。
    """
    from ..ingest import store
    store.init_ingest()
    recent = store.list_documents(status="approved", limit=1, include_sensitive=False,
                                  by_review=True)
    published = store.list_documents(status="approved", limit=12, include_sensitive=False,
                                     by_publication=True)
    recent_ids = {d["id"] for d in recent}
    out = []
    for d in (recent + [d for d in published if d["id"] not in recent_ids])[:12]:
        out.append({
            "title": d.get("title") or "(未命名)",
            "recently_reviewed": d["id"] in recent_ids,
            "business": "", "verified": "captured",
            "impact": "已保存原文，可带入业务项目对照适用条件",
            "why": f"来源：{d.get('issuer') or d.get('source_kind') or '官方站点'}"
                   f" · 发布 {d.get('publish_date') or d.get('file_date') or '原文未提供日期'}"
                   f" · 正文 {d['body_length']} 字",
            "action": "点开原文核对文号、生效日期与适用条款后，再纳入研究项目",
            "url": d.get("url") or "",
        })
    return out
