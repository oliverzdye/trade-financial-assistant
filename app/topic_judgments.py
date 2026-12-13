"""Editorial research checks tied to the official sources linked to each topic."""

SOURCES = {
    "inventory": "https://kjs.mof.gov.cn/zt/kjzzss/kuaijizhunzeshishi/200806/t20080618_46216.htm",
    "vat": "https://guangdong.chinatax.gov.cn/gdsw/yjsw_yhssyshj2024_zcwj_tgfgzl/2026-01/04/content_3259b76cf1694b049fde16c93a251556.shtml",
    "trade": "https://gzw.gz.gov.cn/hd/dwzsk/cwjg/content/post_10757412.html",
    "revenue": "https://kjs.mof.gov.cn/zt/kjzzss/kuaijizhunzeshishi/201709/t20170907_2694006.htm",
    "hedge": "https://kjs.mof.gov.cn/zt/kjzzss/kuaijizhunzeshishi/201709/t20170908_2694624.htm",
    "customs": "https://www.gov.cn/gbgl/eff00ebb516d425bb1c610ee6d83a6f7/files/0a9cb29d1e654bcdaa2bdb4efa85d6c4.pdf",
    "rd": "https://www.chinatax.gov.cn/chinatax/n810356/n3010387/c5222730/content.html",
    "fx": "https://www.safe.gov.cn/safe/2024/0407/24204.html",
    "exposure": "https://www.safe.gov.cn/safe/file/file/20240830/09d0235e91b541b4a318b3fd3933130b.pdf",
}

ENDPOINTS = (
    "原始采购端和最终销售端分别在哪里？", "trade", "广州国资委关于74号文适用范围的答复",
    ["原始供应商及最终客户的集团归属", "采购、销售合同和订单对应关系", "本集团是否实际参与生产"],
    [
        ("原始采购端和最终销售端都在本中央企业集团外，业务属于贸易",
         "按答复口径，进入74号文所指的两头在外贸易范围核查。"),
        ("企业自行生产后销售到集团外", "答复将该情形归为一头在外，按围绕生产开展的业务核查。"),
    ],
)

OUTSOURCING = (
    "外部代加工后销售，如何核查委托方式？", "trade", "广州国资委关于74号文的答复中涉及外部代加工的部分",
    ["代加工合同中的委托事项和定价方式", "材料提供、领退料和成品交付记录",
     "技术要求、验收和质量责任约定", "采购、加工及最终销售主体的集团归属"],
    [
        ("委托外部企业代加工，成品随后销售到集团外",
         "广州国资委答复要求结合具体委托方式判断是否属于一头在外。把合同约定与实际加工记录逐项对照。"),
        ("目前只有专利权证明或合同名称", "补查委托方式和实际履行情况后，再判断交易性质。"),
    ],
)

CUSTOMS = (
    "业务是否属于海关监管下的加工贸易？", "customs", "《中华人民共和国海关加工贸易货物监管办法》第二、三条",
    ["进口料件报关单", "加工工单和成品复出口记录", "加工贸易手册或账册"],
    [
        ("进口全部或部分料件，经加工或装配后将制成品复出口",
         "进入加工贸易路径核查，进一步核对来料或进料安排及手册、报关和核销要求。"),
        ("交易是境内委托加工", "先确认是否另有进口料件和制成品复出口安排，再评估加工贸易口径。"),
    ],
)

FX_GOODS = (
    "这笔跨境款项是否属于货物贸易收支？", "fx", "外汇局优化贸易外汇业务管理通知第一项",
    ["收付款主体及所在地区", "合同标的和款项性质", "如涉及货物，核对报关及物流资料", "是否为首笔货物贸易外汇收支"],
    [
        ("属于货物贸易外汇收支且为首笔", "核对银行名录登记要求及通知列明的例外。"),
        ("款项由独立服务合同产生", "按服务项目向经办银行核对凭证与办理口径；该通知的首笔登记条款适用货物贸易。"),
    ],
)

EXPOSURE = (
    "拟开展套保的外汇敞口能否对应到业务？", "exposure", "《企业汇率风险管理指引（2024年版）》的敞口识别与套保评估",
    ["应收应付币种、金额和预计日期", "已有自然对冲与套保头寸", "拟用工具的方向、期限和名义金额"],
    [("存在可识别外汇敞口", "按币种和期限归集敞口，核对套保工具与业务敞口的对应关系并跟踪对冲效果。"),
     ("基础业务金额或时间尚未明确", "先落实收付计划和敞口测算，再评估工具及金额。")],
)

RD = (
    "合同是委托研发还是生产加工？", "rd", "税务总局《一文了解：研发费用加计扣除政策》的适用范围和委外研发部分",
    ["技术目标和研发合同", "试制、试验和验收记录", "研发项目费用明细", "委托方与受托方的关联关系"],
    [("实质为委托研发且符合适用条件", "按委外研发口径核对委托方归集范围；有关联关系时核对受托方提供的费用支出明细。"),
     ("约定按既定技术要求开展常规加工", "单独归集加工费用，依据研发活动范围核查有无可区分的研发项目。")],
)

REVENUE = (
    "在转让前是否控制承诺交付的商品或服务？", "revenue", "《企业会计准则第14号——收入》第三十四条",
    ["客户合同中的履约责任", "与供应方合同中的控制与交付安排", "存货风险、定价权和验收记录"],
    [("转让前能够控制承诺交付的商品或服务", "按主要责任人分析总额确认收入。"),
     ("转让前无法控制，承担的是安排他方提供商品或服务的义务", "按代理人分析佣金或手续费口径。")],
)

HEDGE = (
    "套期关系是否具备采用套期会计的条件？", "hedge", "《企业会计准则第24号——套期会计》第三章",
    ["套期工具和被套期项目", "套期开始时的正式指定与书面文件", "套期有效性评估"],
    [("合格工具与项目、正式指定及有效性等条件齐备", "进入套期会计评估并留存相关工作底稿。"),
     ("只有套保交易记录，缺少指定文件或有效性证据", "先核对准则条件与实际留存资料，评估相应会计处理。")],
)

TRIAL = (
    "研发试制在履约期间还是验收时确认收入？", "revenue", "《企业会计准则第14号——收入》第十一至十三条",
    ["试制服务合同及交付验收条款", "在产品控制权和成果可替代用途", "是否有权就累计已完成履约部分收款"],
    [("满足第十一条任一在某一时段内履约条件", "进一步核查履约进度及其计量依据。"),
     ("未满足时段履约条件", "判断客户取得控制权的具体时点，结合交付、验收等证据核对。")],
)

PROCESSING_TOPICS = {
    "PROCESSING-B-accounting": ("委托加工（加工方）｜收入确认与列报", "加工方承诺的是加工服务还是成品交付？如何判断确认时点与总额、净额？"),
    "PROCESSING-B-tax": ("委托加工的研发费用与加工贸易税务核查", "如何区分常规加工、委外研发与涉及进口料件复出口的加工安排？"),
    "PROCESSING-B-treasury": ("委托加工的跨境结算与资金管理", "加工费和货款如何区分？收付时点和汇率敞口如何核对？"),
    "REAL-B-sasac": ("研发与加工业务的合规边界", "生产采购、委托加工和两头在外贸易如何区分？"),
}

PROCESSING_REVENUE = (
    "加工方对客户承诺的是加工服务还是成品？", "revenue", "《企业会计准则第14号——收入》第九至十三条、第三十四条",
    ["合同约定的交付物及客户验收方式", "客户提供材料的领用、退回和风险承担记录",
     "加工费或成品定价、付款节点和履约进度凭证"],
    [
        ("客户提供材料，合同承诺为加工服务",
         "从合同约定的加工服务识别履约义务，结合客户对在产品的控制及累计履约收款权等证据核对确认时点。"),
        ("合同承诺为成品交付，且涉及第三方提供商品或服务",
         "识别承诺交付的商品或服务，再核查加工方在转让前是否控制该商品或服务，以判断总额或净额列报。"),
    ],
)

PROCESSING_SETTLEMENT = (
    "跨境对价是加工费、货款，还是包含两类款项？", "fx", "外汇局优化贸易外汇业务管理通知第一项",
    ["加工合同、购销合同和结算明细", "加工费与货款的币种、金额、付款节点", "报关单及经办银行核对记录"],
    [
        ("结算包含货物贸易收支", "将对应款项与货物单据勾稽，并核查首笔货物贸易外汇收支的名录要求和例外。"),
        ("合同仅约定加工服务收费，或对价构成尚不明确",
         "列清材料是否计价、加工费和实际资金流，向经办银行核实交易分类及办理凭证。"),
    ],
)

CLIENT_PROCESSING_TOPICS = {
    "PROCESSING-CLIENT-accounting": ("委托加工（委托方）｜存货确认与成本归集", "发出的材料和在外加工的存货如何核对？哪些加工支出可以归集到存货成本？"),
    "PROCESSING-CLIENT-tax": ("委托加工（委托方）｜加工费进项抵扣与委外研发核查", "取得加工费凭证后如何核查进项税额？如另有委外研发，应怎样归集？"),
    "PROCESSING-CLIENT-treasury": ("委托加工（委托方）｜付款安排与跨境结算", "怎样把预付款、验收款和尾款与订单及验收记录对应？对外付汇前要区分哪些款项？"),
    "PROCESSING-CLIENT-sasac": ("委托加工（委托方）｜生产实质与贸易合规", "如何从委托方的合同、货物流与销售安排核查生产实质和74号文适用范围？"),
}

CLIENT_INVENTORY = (
    "发料后存货如何跟踪，哪些加工支出可以归集？", "inventory", "《企业会计准则第1号——存货》第三至九条",
    ["材料权属与毁损风险约定", "发料、受托方在库和退料对账单", "加工费结算单、成品验收单及损耗记录"],
    [
        ("发料后委托方仍控制材料或在制品，且满足存货确认条件",
         "按批次跟踪发出材料、在外加工存货和验收入库，对照合同和实物流转核对期末余额。"),
        ("加工支出属于使存货达到目前场所和状态的成本",
         "核对归属于该批次的加工费用；单独识别非正常消耗等应在发生时计入当期损益的项目。"),
    ],
)

CLIENT_VAT = (
    "加工费对应的进项税额能否抵扣？", "vat", "《中华人民共和国增值税法》第十六条、第二十二条",
    ["业务发生时间及适用计税方式", "加工服务合同和扣税凭证", "加工成果实际用途与费用归属"],
    [
        ("适用一般计税，已取得合法扣税凭证且用于可抵扣项目",
         "将凭证上的加工费及相应进项税额与合同、验收和结算记录核对后，按适用规定办理。"),
        ("凭证不符合规定，或加工成果用于法定不得抵扣项目",
         "先核清凭证或用途，再判断是否需要补正凭证、排除抵扣或按规定作进项调整。"),
    ],
)

CLIENT_PAYMENT = (
    "委托方每笔付款应当对应哪项交付或资金义务？", "fx", "外汇局优化贸易外汇业务管理通知第一项（货物贸易外汇收支）",
    ["预算及加工合同的预付、进度款和尾款节点", "验收记录、发票和付款申请", "收款账户、币种与报关物流单据"],
    [
        ("款项为境内加工费", "按合同节点将付款申请与已发料、已验收数量和应付余额核对，单独跟踪预付款的冲销。"),
        ("涉及境外加工方或货物跨境", "分列加工费和货款，向经办银行核对交易分类、收款账户和所需凭证；货物贸易项再核对名录要求及例外。"),
    ],
)

CLIENT_COMPLIANCE = (
    "委托方实际组织加工，还是仅承担购销结算？", "trade", "广州国资委关于74号文适用范围及外部代加工的答复",
    ["原始供应商和最终客户的集团归属", "委托合同中供料、工艺、质量、损耗和交付责任",
     "对应批次的领退料、生产、验收及销售记录"],
    [
        ("合同约定和履约记录显示委托方实际组织外部代加工",
         "对照具体委托方式逐项复核，结合采购和最终销售的集团归属判断是否属于一头在外。"),
        ("两端均在集团外且暂缺实际加工证据",
         "核实是否为两头在外贸易，按集团要求复核74号文适用性，并补查货物、加工和资金的对应关系。"),
    ],
)

TOPIC_CHECKS = {
    "PROCESSING-CLIENT-accounting": (CLIENT_INVENTORY,),
    "PROCESSING-CLIENT-tax": (CLIENT_VAT, RD, CUSTOMS),
    "PROCESSING-CLIENT-treasury": (CLIENT_PAYMENT, EXPOSURE),
    "PROCESSING-CLIENT-sasac": (CLIENT_COMPLIANCE,),
    "PROCESSING-B-accounting": (PROCESSING_REVENUE,),
    "PROCESSING-B-tax": (RD, CUSTOMS),
    "PROCESSING-B-treasury": (PROCESSING_SETTLEMENT, EXPOSURE),
    "REAL-A-accounting": (REVENUE, HEDGE),
    "REAL-A-tax": (CUSTOMS,),
    "REAL-A-treasury": (FX_GOODS, EXPOSURE),
    "REAL-A-sasac": (ENDPOINTS,),
    "REAL-B-accounting": (TRIAL, REVENUE),
    "REAL-B-tax": (RD, CUSTOMS),
    "REAL-B-treasury": (FX_GOODS, EXPOSURE),
    "REAL-B-sasac": (ENDPOINTS, OUTSOURCING),
    "REAL-C-accounting": (REVENUE, HEDGE),
    "REAL-C-tax": (RD, CUSTOMS),
    "REAL-C-treasury": (FX_GOODS, EXPOSURE),
    "REAL-C-sasac": (ENDPOINTS, OUTSOURCING),
}


def build_judgments(topic_id, rules):
    linked = {rule["source_url"]: rule for rule in rules}
    judgments = []
    for question, source_key, basis, facts, branches in TOPIC_CHECKS.get(topic_id, ()):
        rule = linked.get(SOURCES[source_key])
        if rule is None:
            continue
        judgments.append({
            "question": question,
            "basis": basis,
            "facts_needed": facts,
            "branches": [{"when": condition, "conclusion": conclusion} for condition, conclusion in branches],
            "sources": [{"id": rule["id"], "label": "查看依据原文", "url": rule["source_url"]}],
            "pending": True,
        })
    return judgments


def apply_judgments(topic):
    content = topic["content"]
    existing = content.get("judgments", [])
    substantive = [item for item in existing if item.get("basis") != "下方关联原文及其适用条款"]
    content["judgments"] = substantive or build_judgments(topic["id"], topic["rules"])
    interpretation = content.get("interpretation", {})
    if topic["id"] in TOPIC_CHECKS and "logic" in interpretation:
        interpretation["logic"] = [
            item for item in interpretation["logic"]
            if not item.get("text", "").startswith("本页为真实来源阅读索引。")
        ]
    if topic["id"] in TOPIC_CHECKS:
        elements = interpretation.get("elements", {})
        elements.pop("原文资料", None)
        elements.pop("研究问题", None)


def publish_processing_topics():
    """Publish the additional processing topics after their source documents are available."""
    from . import database as db

    conn = db.get_conn()
    for topic_id, (title, question) in (PROCESSING_TOPICS | CLIENT_PROCESSING_TOPICS).items():
        if topic_id == "REAL-B-sasac":
            continue  # The regular topic publisher already owns this entry.
        sources = dict.fromkeys(SOURCES[check[1]] for check in TOPIC_CHECKS[topic_id])
        rules = []
        for url in sources:
            row = conn.execute(
                """SELECT id, title, source_url FROM regulations
                   WHERE source_url=? AND verified IN ('captured','verified')
                     AND json_array_length(clauses)>0
                   ORDER BY created_at DESC, id DESC LIMIT 1""", (url,),
            ).fetchone()
            if row:
                rules.append(dict(row))
        if len(rules) != len(sources):
            continue
        db.upsert_topic({
            "id": topic_id,
            "business": "B",
            "field": topic_id.rsplit("-", 1)[1],
            "title": title,
            "question": question,
            "summary": f"{len(rules)}份官方原文",
            "content": {
                "interpretation": {"background": [], "logic": [], "elements": {}},
                "judgments": [], "scenarios": [], "risks": [], "actions": [],
            },
        })
        conn.execute("DELETE FROM topic_rules WHERE topic_id=?", (topic_id,))
        for rule in rules:
            db.link_topic_rule(topic_id, rule["id"], "判断要点的查证依据")
