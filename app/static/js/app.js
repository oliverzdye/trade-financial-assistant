/* 业务政策研究工作台 · 原生 JS（无框架、无构建） */
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const viewEl = () => $('#view');

let META = null;
async function api(path, opt = {}) {
  const r = await fetch(`/api${path}`, opt);
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch (e) {}
    throw new Error(msg);
  }
  return r.json();
}
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const BUS = c => META ? (META.businesses[c]?.name || c) : c;
const FLD = f => META ? (META.fields[f] || f) : f;
const vbadge = v => {
  const labels = {verified:'已核对来源', captured:'已保存原文', unverified:'整理资料', demo:'研究示例'};
  return `<span class="badge source-label" title="${esc(v === 'demo' ? '用于说明研究方法，不代表真实业务或已验证结论' : v === 'captured' ? '已保存来源原文；适用时点和范围请结合条款阅读' : '保留来源记录，供研究追溯')}">${esc(labels[v] || '来源资料')}</span>`;
};
const obadge = o => o === 'official'
  ? '<span class="badge b-official">来源明确支持</span>'
  : '<span class="badge b-research">研究判断</span>';
const rbadge = s => `<span class="badge b-info">${({draft:'研究草稿',pending_review:'审阅中',reviewed:'已审阅'})[s] || esc(s)}</span>`;
const kbadge = k => `<span class="badge b-blue">${(META?.report_kinds || {})[k] || k}</span>`;

/* ---------- 简易 Markdown 渲染（报告用） ---------- */
function md(src) {
  const lines = esc(src).split('\n');
  let out = [], list = null, table = null;
  const flush = () => {
    if (list) { out.push(`</${list}>`); list = null; }
    if (table) { out.push('</tbody></table>'); table = null; }
  };
  for (let raw of lines) {
    const l = raw.trimEnd();
    if (/^\|/.test(l)) {
      const cells = l.split('|').slice(1, -1).map(c => c.trim());
      if (cells.every(c => /^-+$/.test(c))) continue;
      if (!table) { flush(); table = true; out.push('<table><tbody>'); }
      out.push(`<tr>${cells.map(c => `<td>${c.replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')}</td>`).join('')}</tr>`);
      continue;
    }
    if (table) flush();
    let m;
    if ((m = l.match(/^(#{1,4})\s+(.*)$/))) {
      flush();
      const h = m[1].length + 1; out.push(`<h${Math.min(h,4)}>${m[2]}</h${Math.min(h,4)}>`);
      continue;
    }
    if (l === '---' || l === '***') { flush(); out.push('<hr>'); continue; }
    if ((m = l.match(/^>\s?(.*)$/))) { flush(); out.push(`<blockquote>${m[1]}</blockquote>`); continue; }
    if ((m = l.match(/^[-*]\s+(.*)$/))) {
      if (list !== 'ul') { flush(); list = 'ul'; out.push('<ul>'); }
      out.push(`<li>${m[1].replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')}</li>`);
      continue;
    }
    if ((m = l.match(/^\d+\.\s+(.*)$/))) {
      if (list !== 'ol') { flush(); list = 'ol'; out.push('<ol>'); }
      out.push(`<li>${m[1]}</li>`); continue;
    }
    if (list || table) flush();
    if (l === '') { continue; }
    out.push(`<p>${l.replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')}</p>`);
  }
  flush();
  return out.join('');
}

/* ---------- 路由 ---------- */
function parseHash() {
  const h = location.hash.replace(/^#\/?/, '') || 'dashboard';
  const [path, qs] = h.split('?');
  const seg = path.split('/').filter(Boolean);
  const params = new URLSearchParams(qs || '');
  return { seg, params };
}
const ROUTE_NAME = { dashboard: '工作台', topics: '开始研究', regulations: '政策法规',
  cases: '公开案例', projects: '决策事项', reports: '决策材料', knowledge: '专业资料', ingest: '导入与来源' };
const LIBRARY_ROUTES = ['regulations', 'cases', 'knowledge', 'ingest'];
const RESEARCH_INTENTS = {
  clarify_accounting: { label: '确认专业口径', desc: '快速定位会计、税务或资金处理依据，形成可复核的判断。', action: '开始确认口径', audience: '适合日常核算、申报和资金判断' },
  evaluate_arrangement: { label: '评估新业务安排', desc: '把交易结构、风险承担和方案差异整理成决策事项。', action: '开始评估业务', audience: '适合新业务、转型和集团协同' },
  compliance_check: { label: '检查合规与红线', desc: '围绕国资监管、贸易真实性和资料缺口逐项核查。', action: '开始合规检查', audience: '适合审批前、复核和专项整改' },
  prepare_materials: { label: '准备审批与汇报材料', desc: '从已有研究事项生成比较、风险和审批建议材料。', action: '准备决策材料', audience: '适合财务负责人和项目负责人' },
};
const intentLabel = intent => RESEARCH_INTENTS[intent]?.label || '';

async function route() {
  const hash = location.hash;
  const { seg, params } = parseHash();
  const root = Object.hasOwn(ROUTE_NAME, seg[0]) ? seg[0] : 'dashboard';
  const library = LIBRARY_ROUTES.includes(root);
  const primary = library ? 'regulations' : root;
  for (const a of $$('[data-nav],[data-mobile-nav],[data-library]')) {
    const current = a.dataset.library ? a.dataset.library === root : (a.dataset.nav || a.dataset.mobileNav) === primary;
    a.classList.toggle('active', current);
    if (current) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  }
  $('#library-nav').hidden = !library;
  $('#panel-toggle').hidden = !(seg[1] && ['topics', 'regulations', 'cases'].includes(root));
  $('.top-new').hidden = root === 'projects' && seg[1] === 'new';
  $('#crumb').textContent = library ? '证据库' : ROUTE_NAME[root];
  const v = viewEl();
  v.setAttribute('aria-busy', 'true');
  v.innerHTML = '<div class="loading">加载中…</div>';
  $('#panel').hidden = true;
  $('#panel-ai').innerHTML = '';
  $('#panel-evidence').innerHTML = '<div class="ev-meta">打开专题、规定或案例，可查看当前资料的引用依据。</div>';
  $('#panel-toggle').textContent = '引用依据 ▸';
  $('#panel-toggle').setAttribute('aria-expanded', 'false');
  try {
    if (!META) META = await api('/meta');
    if (hash !== location.hash) return;
    if (root === 'dashboard') await renderDashboard();
    else if (root === 'topics') await (seg[1] ? renderTopicDetail(seg[1]) : renderTopicList(params));
    else if (root === 'regulations') await (seg[1] ? renderRegulationDetail(seg[1]) : renderRegulationList(params));
    else if (root === 'cases') await (seg[1] ? renderCaseDetail(seg[1]) : renderCaseList(params));
    if (root === 'projects') {
      if (seg[1] === 'new') await renderProjectNew(params);
      else if (seg[1]) await renderProjectDetail(+seg[1], params);
      else await renderProjectList();
    }
    else if (root === 'reports') await (seg[1] ? renderReportDetail(+seg[1]) : renderReportList(params));
    else if (root === 'knowledge') await renderKnowledge(params);
    else if (root === 'ingest') await renderIngest(params);
    else if (!['dashboard','topics','regulations','cases'].includes(root)) await renderDashboard();
    if (hash === location.hash) v.setAttribute('aria-busy', 'false');
  } catch (e) {
    if (hash !== location.hash) return;
    v.setAttribute('aria-busy', 'false');
    v.innerHTML = `<div class="error-box">加载失败：${esc(e.message)}
      <div style="margin-top:8px"><button class="btn sub" onclick="route()">重试</button>
      <a href="#/dashboard">返回工作台</a></div></div>`;
  }
}
window.addEventListener('hashchange', () => {
  window.scrollTo(0, 0);
  route();
});

/* ---------- 工作台 ---------- */
async function renderDashboard() {
  const hash = location.hash;
  const [d, reports] = await Promise.all([api('/dashboard'), api('/reports')]);
  if (hash !== location.hash) return;
  const needsReview = reports.items.filter(r => r.review_status === 'pending_review');
  const hasWork = d.recent_projects.length || needsReview.length;
  const work = `<section class="workspace-section" aria-labelledby="home-work"><div class="section-heading"><h2 id="home-work">继续工作</h2><a href="#/projects">查看全部事项 →</a></div>
    <div class="work-grid"><div class="work-block"><h3>最近事项</h3>
    ${d.recent_projects.length ? d.recent_projects.map(p => {
      const step = projectNext(p);
      return `<a class="work-row" href="${step.href}"><div><strong>${esc(p.title)}</strong><small>${esc(BUS(p.business))}</small></div><span>${step.label} →</span></a>`;
    }).join('') : '<div class="work-empty"><p>添加一个业务问题，开始记录事实和判断。</p><a href="#/projects/new">创建事项 →</a></div>'}</div>
    <div class="work-block"><h3>需要处理</h3>
    ${d.pending.slice(0, 4).map(x => `<a class="work-row" data-pending-id="${x.id}" href="#/projects/${x.project_id}?tab=facts&fact=${x.id}"><div><strong>${esc(x.key)}</strong><small>${esc(x.title)}</small></div><span>补充资料 →</span></a>`).join('')}
    ${needsReview.slice(0, 3).map(r => `<a class="work-row" href="#/reports/${r.id}"><div><strong>${esc(r.title)}</strong><small>第 ${r.version} 版</small></div><span>继续审阅 →</span></a>`).join('')}
    ${d.pending.length + needsReview.length === 0 ? '<div class="work-empty">当前没有待补资料或待审阅材料。</div>' : ''}
    </div></div></section>`;
  viewEl().innerHTML = `
    <section class="workspace-hero ${hasWork ? 'compact' : ''}" aria-labelledby="home-title">
      <div class="workspace-hero-inner"><h2 id="home-title">${hasWork ? '推进手头的决策' : '从一个业务问题开始'}</h2>
      <p>用政策、案例和业务事实，形成可复核的财务判断。</p>
      <form class="research-search" id="home-search">
        <input id="home-query" aria-label="搜索研究问题" placeholder="输入关键词、法规文号或案例名称" type="search" required>
        <button class="btn">搜索证据 <span aria-hidden="true">→</span></button>
      </form>
      <div class="quick-links"><span>常用检索</span>${['收入确认','套期会计','虚假贸易','委托加工'].map(q=>`<a href="#/topics?q=${encodeURIComponent(q)}">${q}</a>`).join('')}</div></div>
    </section>
    ${hasWork ? work : ''}
    <section class="workspace-section"><div class="section-heading"><h2>按任务开始</h2></div>
    <div class="start-grid">${[
      ['⌕', '确认专业口径', '查找会计、税务或资金处理依据', '#/topics?intent=clarify_accounting'],
      ['＋', '评估新业务', '创建事项，记录交易结构和备选方案', '#/projects/new?intent=evaluate_arrangement'],
      ['◇', '检查合规红线', '查找国资监管规定和公开案例', '#/topics?intent=compliance_check'],
      ['▧', '准备决策材料', '选择事项生成材料，或继续审阅', '#/reports'],
    ].map(([icon, title, desc, href]) => `<a class="start-link" href="${href}"><span class="start-icon" aria-hidden="true">${icon}</span><div><strong>${title}</strong><small>${desc}</small></div><span aria-hidden="true">→</span></a>`).join('')}</div></section>
    ${!hasWork ? work : ''}
    ${d.updates.length ? `<section class="workspace-section"><div class="section-heading"><h2>近期入库资料</h2><a href="#/regulations">打开证据库 →</a></div><div class="work-block">
      ${d.updates.slice(0, 3).map(u => `<div class="work-row"><div><strong>${esc(u.title)}</strong><small>${esc(u.why || u.impact)}</small></div>${u.url ? `<a href="${esc(u.url)}" target="_blank" rel="noopener">查看原文 ↗</a>` : ''}</div>`).join('')}</div></section>` : ''}`;
  $('#home-search').addEventListener('submit', event => {
    event.preventDefault();
    const query = $('#home-query').value.trim();
    if (query) location.hash = '#/topics?q=' + encodeURIComponent(query);
  });
}
/* ---------- 开始研究 ---------- */
const RESEARCH_SCOPES = {
  topics: '研究专题',
  regulations: '政策法规',
  cases: '行业案例',
};
const RESEARCH_SUGGESTIONS = {
  clarify_accounting: ['收入确认', '套期会计', '外汇'],
  evaluate_arrangement: ['委托加工', '加工贸易', '研发试制'],
  compliance_check: ['十不准', '贸易真实性', '两头在外'],
};
const RESEARCH_FILTER_KEYS = ['q', 'business', 'field', 'intent', 'type'];

function researchHref(route, params) {
  const query = params.toString();
  return `#/${route}${query ? `?${query}` : ''}`;
}
function researchListParams(params) {
  const result = new URLSearchParams();
  for (const key of RESEARCH_FILTER_KEYS) {
    if (params.has(key)) result.set(key, params.get(key));
  }
  return result;
}
function researchPageUrl(params, type) {
  const next = new URLSearchParams(params);
  next.set('type', type);
  return researchHref('topics', next);
}
function researchProjectUrl({title, business, topic, topicId, intent, question}) {
  const values = {title, business, topic, topic_id: topicId, intent, question};
  return researchHref('projects/new', new URLSearchParams(Object.entries(values).filter(([, value]) => value)));
}
async function renderTopicList(sourceParams) {
  const params = researchListParams(sourceParams);
  const q = (params.get('q') || '').trim();
  const intentKey = params.get('intent') || '';
  const intent = Object.hasOwn(RESEARCH_INTENTS, intentKey) ? RESEARCH_INTENTS[intentKey] : null;
  const business = params.get('business') || '';
  const field = params.get('field') ?? (intentKey === 'compliance_check' ? 'sasac' : '');
  const requestedScope = params.get('type');
  const scope = requestedScope === 'all' || Object.hasOwn(RESEARCH_SCOPES, requestedScope)
    ? requestedScope
    : q ? 'all' : 'topics';
  const suggestions = Object.hasOwn(RESEARCH_SUGGESTIONS, intentKey)
    ? RESEARCH_SUGGESTIONS[intentKey]
    : ['收入确认', '套期会计', '十不准', '委托加工'];
  const filters = new URLSearchParams();
  if (q) filters.set('q', q);
  if (business) filters.set('business', business);
  if (field) filters.set('field', field);
  const currentHash = location.hash;
  const reset = new URLSearchParams(intent ? {intent: intentKey, field: ''} : {});
  const newProject = researchProjectUrl({business, intent: intent ? intentKey : '', question: q});

  $('#crumb').textContent = '开始研究';
  viewEl().innerHTML = `
    <div class="research-page">
      <header class="research-heading">
        <div>
          <h2>${intent ? esc(intent.label) : '查找政策、专题和案例'}</h2>
          <p>${intent ? esc(intent.desc) : '输入业务问题中的关键词、政策名称或文号，查找可引用的资料。'}</p>
        </div>
        <a class="btn sub" href="${esc(newProject)}">新建决策事项</a>
      </header>
      <form class="research-filters card" data-research-search>
        <div class="research-query">
          <label for="t-q">研究关键词</label>
          <input type="search" id="t-q" name="q" value="${esc(q)}" placeholder="例如：主要责任人、套期会计、财会〔2017〕9号">
        </div>
        <div>
          <label for="t-b">业务类型</label>
          <select id="t-b" name="business"><option value="">全部业务</option>${Object.entries(META.businesses).map(([k, b]) => `<option value="${esc(k)}"${business === k ? ' selected' : ''}>${esc(b.name)}</option>`).join('')}</select>
        </div>
        <div>
          <label for="t-f">专业领域</label>
          <select id="t-f" name="field"><option value="">全部领域</option>${Object.entries(META.fields).map(([k, label]) => `<option value="${esc(k)}"${field === k ? ' selected' : ''}>${esc(label)}</option>`).join('')}</select>
        </div>
        <button type="submit" class="btn">搜索</button>
      </form>
      <div class="research-suggestions"><span>常用搜索</span>${suggestions.map(keyword => {
        const next = new URLSearchParams(params);
        next.set('q', keyword);
        next.set('type', 'all');
        return `<a href="${esc(researchHref('topics', next))}">${esc(keyword)}</a>`;
      }).join('')}</div>
      <nav class="research-scopes" aria-label="搜索范围">
        ${Object.entries({all: '全部', ...RESEARCH_SCOPES}).map(([key, label]) => `
          <a href="${esc(researchPageUrl(params, key))}" data-research-scope="${key}"${key === scope ? ' aria-current="page"' : ''}>${esc(label)}</a>`).join('')}
      </nav>
      <div id="t-body" aria-live="polite"></div>
    </div>`;

  const form = $('[data-research-search]');
  function submitFilters(selectedScope) {
    const values = new FormData(form);
    const next = new URLSearchParams(intent ? {intent: intentKey} : {});
    const search = String(values.get('q') || '').trim();
    const selectedBusiness = values.get('business');
    const selectedField = values.get('field');
    if (search) next.set('q', search);
    if (selectedBusiness) next.set('business', selectedBusiness);
    if (selectedField || intentKey === 'compliance_check') next.set('field', selectedField);
    if (selectedScope) next.set('type', selectedScope);
    const href = researchHref('topics', next);
    if (href !== location.hash) {
      location.hash = href;
      return;
    }
    loadResults();
  }
  form.addEventListener('submit', event => {
    event.preventDefault();
    submitFilters(requestedScope ? scope : '');
  });
  $$('[data-research-scope]').forEach(link => {
    link.addEventListener('click', event => {
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      submitFilters(link.dataset.researchScope);
    });
  });
  form.querySelectorAll('select').forEach(select => {
    select.addEventListener('change', () => form.requestSubmit());
  });

  const box = $('#t-body');
  const types = scope === 'all' ? Object.keys(RESEARCH_SCOPES) : [scope];
  let requestNumber = 0;
  async function loadResults() {
    const request = ++requestNumber;
    box.setAttribute('aria-busy', 'true');
    box.innerHTML = '<div class="loading" role="status">正在查找资料…</div>';
    const responses = await Promise.allSettled(types.map(type => {
      const query = new URLSearchParams(filters);
      if (type === 'regulations') {
        query.set('business_related', 'false');
        query.set('effective_only', 'false');
      }
      return api(`/${type}?${query}`);
    }));
    if (request !== requestNumber || !box.isConnected || currentHash !== location.hash) return;
    box.setAttribute('aria-busy', 'false');
    const groups = types.map((type, i) => ({type, response: responses[i]}));
    const good = groups.filter(group => group.response.status === 'fulfilled');
    const matched = good.filter(group => group.response.value.total > 0);
    const total = matched.reduce((sum, group) => sum + group.response.value.total, 0);
    box.innerHTML = `
      ${total ? `<div class="research-results-summary">${q ? `「${esc(q)}」找到 ` : '共 '}${total} 条${good.length < groups.length ? '已加载结果' : '结果'}
        ${q || business || field ? `<a href="${esc(researchHref('topics', reset))}">清除筛选</a>` : ''}</div>` : ''}
      ${matched.map(({type, response}) => researchResultGroup(type, response.value, params, scope)).join('')}
      ${good.length === groups.length && !matched.length ? `<div class="empty research-empty"><h3>没有找到匹配的资料</h3>
        <p>${q ? '可以试试更短的关键词、政策文号，或清除业务和领域筛选。' : '可以查看其他资料类型或清除当前筛选。'}</p>
        <div class="research-actions"><a class="btn sub" href="${esc(researchHref('topics', reset))}">清除筛选</a>
        ${scope !== 'all' ? `<a class="btn sub" href="${esc(researchPageUrl(params, 'all'))}">搜索全部资料</a>` : ''}
        <a class="btn" href="${esc(newProject)}">记录为决策事项</a></div></div>` : ''}
      ${groups.filter(group => group.response.status === 'rejected').map(({type, response}) => `
        <div class="error-box">${RESEARCH_SCOPES[type]}加载失败：${esc(response.reason.message)}
          <button type="button" class="btn sub" data-research-retry>重试</button></div>`).join('')}`;
    box.querySelectorAll('[data-research-retry]').forEach(button => button.addEventListener('click', loadResults));
    box.querySelectorAll('[data-research-more]').forEach(button => button.addEventListener('click', () => {
      const rows = [...button.closest('section').querySelectorAll('li[hidden]')];
      rows.slice(0, 16).forEach(row => { row.hidden = false; });
      if (rows.length <= 16) button.hidden = true;
      rows[0]?.querySelector('a')?.focus();
    }));
  }
  await loadResults();
}
function researchResultGroup(type, data, params, scope) {
  const label = RESEARCH_SCOPES[type];
  const limit = scope === 'all' ? 4 : 16;
  const itemQuery = new URLSearchParams(params);
  if (type !== 'topics') itemQuery.set('from', 'research');
  return `<section class="research-result-group" aria-labelledby="research-${type}-title">
    <div class="research-group-heading"><h3 id="research-${type}-title">${label} <span>${data.total}</span></h3>
    ${scope === 'all' && data.items.length > limit ? `<a href="${esc(researchPageUrl(params, type))}">查看全部${label} →</a>` : ''}</div>
    <ul class="research-result-list">
      ${data.items.slice(0, scope === 'all' ? limit : data.items.length).map((item, index) => {
        const href = researchHref(`${type}/${encodeURIComponent(item.id)}`, itemQuery);
        const meta = type === 'regulations'
          ? [item.issuer, item.doc_no, item.effective_label || item.status]
          : [BUS(item.business), FLD(item.field), item.case_type];
        const description = type === 'topics' ? item.question : type === 'cases' ? item.summary : '';
        return `<li${index >= limit ? ' hidden' : ''}>
          <a class="research-result${type === 'topics' ? ' topic-card' : ''}" href="${esc(href)}">
            <div><strong>${esc(item.title)}</strong>
              ${description ? `<p>${esc(description)}</p>` : ''}
              <div class="research-result-meta">${esc(meta.filter(Boolean).join(' · '))}
                ${type === 'topics' ? (item.summary ? `<span>${esc(item.summary)}</span>` : '') : vbadge(item.verified)}
              </div>
            </div>
            <span class="research-result-arrow" aria-hidden="true">↗</span>
          </a>
        </li>`;
      }).join('')}
    </ul>
    ${scope !== 'all' && data.items.length > limit ? '<button type="button" class="btn sub research-more" data-research-more>显示更多结果</button>' : ''}
  </section>`;
}

async function renderTopicDetail(encodedId) {
  const currentHash = location.hash;
  const {params} = parseHash();
  const tid = decodeURIComponent(encodedId);
  const t = await api(`/topics/${encodeURIComponent(tid)}`);
  if (location.hash !== currentHash) return;
  const returnHref = researchHref('topics', researchListParams(params));
  const intent = params.get('intent');
  const c = t.content || {};
  const {background = [], logic = [], elements = {}} = c.interpretation || {};
  const {judgments = [], scenarios = [], risks = [], actions = []} = c;
  const rules = t.rules || [];
  const caseRefs = t.case_refs || [];
  const requiredFacts = [...new Set(judgments.flatMap(judgment => judgment.facts_needed || []))];
  const projectHref = researchProjectUrl({
    title: t.title, business: t.business, topic: t.title, topicId: t.id, intent, question: t.question,
  });
  const tabs = {
    judgment: '判断与资料',
    evidence: `政策依据（${rules.length}）`,
    cases: `场景与案例（${caseRefs.length}）`,
  };
  const sectionFromUrl = params.get('section');
  const section = Object.hasOwn(tabs, sectionFromUrl) ? sectionFromUrl : 'judgment';
  $('#crumb').textContent = '研究专题';
  viewEl().innerHTML = `
    <article class="research-topic">
      <a class="research-back" href="${esc(returnHref)}">← 返回研究检索</a>
      <header class="research-heading research-topic-heading">
        <div>
          <p class="research-topic-meta">${[BUS(t.business), FLD(t.field), intentLabel(intent)].filter(Boolean).map(esc).join(' · ')}</p>
          <h2>${esc(t.title)}</h2>
          ${t.question ? `<p class="research-topic-question">${esc(t.question)}</p>` : ''}
        </div>
        <div class="research-topic-actions">
          <div class="research-actions">
            <a class="btn" data-start-topic-project href="${esc(projectHref)}">带入决策事项</a>
            <button class="btn sub" type="button" data-topic-report>生成专题报告</button>
          </div>
          <p class="form-feedback" data-topic-report-status role="status"></p>
        </div>
      </header>
      <div class="research-detail-layout">
        <div class="research-detail-primary">
          <div class="research-scopes research-topic-tabs" role="tablist" aria-label="专题内容">
            ${Object.entries(tabs).map(([key, label]) => `
              <button type="button" role="tab" id="topic-tab-${key}" aria-controls="topic-section-${key}"
                aria-selected="${key === section}" tabindex="${key === section ? 0 : -1}" data-topic-section="${key}">${label}</button>`).join('')}
          </div>
          <div id="topic-section-judgment" class="research-tab-panel" role="tabpanel" tabindex="0" aria-labelledby="topic-tab-judgment" ${section === 'judgment' ? '' : 'hidden'}>
            <section class="card research-content-section"><h3>判断要点</h3>
              ${judgments.length ? judgments.map(j => `<div class="research-judgment">
                ${j.question ? `<h4>${esc(j.question)}</h4>` : ''}
                ${(j.branches || []).length ? `<ul class="reading-list research-branches">${j.branches.map(branch => `
                  <li><strong>${esc(branch.when)}</strong><p>${esc(branch.conclusion)}</p></li>`).join('')}</ul>` : ''}
                ${(j.facts_needed || []).length ? `<div class="research-facts"><h5>待核实事实与材料</h5>
                  <ul class="reading-list">${j.facts_needed.map(fact => `<li><strong>${esc(fact)}</strong></li>`).join('')}</ul></div>` : ''}
                ${j.basis ? `<p class="research-basis"><b>查证依据</b> ${esc(j.basis)}
                  ${(j.sources || []).map(source => `<a href="#/regulations/${encodeURIComponent(source.id)}">${esc(source.label)} →</a>`).join(' ')}</p>` : ''}
              </div>`).join('') : '<p>该专题暂无可追溯的判断要点，可在「政策依据」查看已关联原文。</p>'}
            </section>
            ${logic.length || Object.values(elements).some(value => value.length) ? `<details class="card research-fold">
              <summary>研究解读与核心要素</summary>
              ${logic.map(item => `<div class="research-origin-row">${obadge(item.origin)}<p>${esc(item.text)}</p></div>`).join('')}
              <dl>${Object.entries(elements).filter(([, values]) => values.length).map(([label, values]) => `<dt>${esc(label)}</dt><dd>${esc(values.join('；'))}</dd>`).join('')}</dl>
            </details>` : ''}
            ${risks.length ? `<section class="card research-content-section"><h3>风险核查</h3>${risks.map(r => `<div class="research-judgment">
              <h4>${esc(r.risk)}</h4>
              ${r.trigger ? `<p><b>触发条件</b> ${esc(r.trigger)}</p>` : ''}
              ${r.check_question ? `<p><b>核查问题</b> ${esc(r.check_question)}</p>` : ''}
              ${(r.materials || []).length ? `<p><b>所需资料</b> ${esc(r.materials.join('、'))}</p>` : ''}
              ${r.owner ? `<p><b>责任角色</b> ${esc(r.owner)}</p>` : ''}
              ${r.status ? `<p><b>状态</b> ${esc(r.status)}</p>` : ''}
            </div>`).join('')}</section>` : ''}
            ${actions.length ? `<section class="card research-content-section"><h3>开展业务研究</h3>
              ${actions.map(action => `<div class="research-judgment">
                <h4>${esc(action.action)}</h4>
                ${action.precondition ? `<p>${esc(action.precondition)}</p>` : ''}
                ${(action.steps || []).length ? `<ol>${action.steps.map(step => `<li>${esc(step)}</li>`).join('')}</ol>` : ''}
                ${(action.review || []).length ? `<p><b>复核事项</b> ${esc(action.review.join('；'))}</p>` : ''}
              </div>`).join('')}
            </section>` : ''}
          </div>
          <div id="topic-section-evidence" class="research-tab-panel" role="tabpanel" tabindex="0" aria-labelledby="topic-tab-evidence" ${section === 'evidence' ? '' : 'hidden'}>
            ${rules.length ? `<section class="card research-content-section"><h3>关联政策法规</h3>
              ${rules.map(r => `<div class="research-evidence-row">
                <div><a href="#/regulations/${encodeURIComponent(r.id)}"><strong>${esc(r.title)}</strong></a>
                  <p>${esc([r.issuer, r.doc_no, r.effective_date].filter(Boolean).join(' · '))} ${vbadge(r.verified)}</p>
                  ${r.relation ? `<p>${esc(r.relation)}</p>` : ''}
                </div>
                ${/^https?:\/\//.test(r.source_url || '') ? `<a href="${esc(r.source_url)}" target="_blank" rel="noopener">来源原文 ↗</a>` : ''}
              </div>`).join('')}</section>` : '<div class="empty">该专题暂未关联政策法规。</div>'}
            ${background.length ? `<section class="card research-content-section"><h3>来源节选</h3>
              ${background.map(item => {
                const [title, ...lines] = String(item.text || '').split('\n');
                return `<details class="research-fold"><summary>${esc(title)} ${item.origin === 'official' ? '<span class="badge b-info">官方原文节选</span>' : obadge(item.origin)}</summary>
                  <div class="research-excerpt">${md(lines.join('\n'))}</div></details>`;
              }).join('')}</section>` : ''}
          </div>
          <div id="topic-section-cases" class="research-tab-panel" role="tabpanel" tabindex="0" aria-labelledby="topic-tab-cases" ${section === 'cases' ? '' : 'hidden'}>
            ${scenarios.length ? `<section class="card research-content-section"><h3>业务场景</h3>
              ${scenarios.map(s => `<div class="research-judgment"><h4>${esc(s.title)}</h4><p>${esc(s.structure)}</p><p>${esc(s.application)}</p></div>`).join('')}
            </section>` : ''}
            ${caseRefs.length ? `<section class="card research-content-section"><h3>可比案例</h3>
              ${caseRefs.map(item => `<div class="research-evidence-row"><div>
                <a href="#/cases/${encodeURIComponent(item.id)}"><strong>${esc(item.title)}</strong></a>
                <p>${esc(item.case_type || '')} ${vbadge(item.verified)}</p>
                ${item.note ? `<p>${esc(item.note)}</p>` : ''}
              </div></div>`).join('')}
            </section>` : '<div class="empty">该专题暂未关联案例。</div>'}
          </div>
        </div>
        <aside class="card research-topic-next">
          <h3>带着这些资料开始判断</h3>
          ${requiredFacts.length ? `<ul>${requiredFacts.map(fact => `<li>${esc(fact)}</li>`).join('')}</ul>` : '<p>先记录业务发生时间、交易结构和待确认的问题。</p>'}
          <a href="${esc(projectHref)}">补充业务资料 →</a>
          <button type="button" class="ghost" data-topic-ai>打开 AI 辅助研究</button>
        </aside>
      </div>
      <div data-topic-assistant></div>
    </article>`;
  const article = $('.research-topic');
  const buttons = [...article.querySelectorAll('[data-topic-section]')];
  function selectSection(key, focus = false) {
    for (const button of buttons) {
      const active = button.dataset.topicSection === key;
      button.setAttribute('aria-selected', String(active));
      button.tabIndex = active ? 0 : -1;
      document.getElementById(button.getAttribute('aria-controls')).hidden = !active;
      if (active && focus) button.focus();
    }
    const nextParams = new URLSearchParams(params);
    if (key === 'judgment') nextParams.delete('section');
    else nextParams.set('section', key);
    history.replaceState(history.state, '', researchHref(`topics/${encodeURIComponent(tid)}`, nextParams));
  }
  buttons.forEach(button => button.addEventListener('click', () => selectSection(button.dataset.topicSection)));
  $('[role="tablist"]', article).addEventListener('keydown', event => {
    const currentIndex = buttons.indexOf(event.target);
    const keys = {ArrowLeft: currentIndex - 1, ArrowRight: currentIndex + 1, Home: 0, End: buttons.length - 1};
    if (currentIndex < 0 || !Object.hasOwn(keys, event.key)) return;
    event.preventDefault();
    const index = (keys[event.key] + buttons.length) % buttons.length;
    selectSection(buttons[index].dataset.topicSection, true);
  });
  const reportButton = $('[data-topic-report]', article);
  reportButton.addEventListener('click', () => {
    genReport('topic', t.id, null, null, reportButton, $('[data-topic-report-status]', article));
  });
  $('[data-topic-ai]', article).addEventListener('click', () => {
    const title = $('#research-ai-title', article);
    title?.focus({preventScroll: true});
    title?.scrollIntoView({block: 'start'});
  });
  panelForTopic(t);
}

/* ---------- 政策法规库 ---------- */
async function renderRegulationList(params) {
  $('#crumb').textContent = '证据库 / 政策法规';
  viewEl().innerHTML = `
    <div class="filterbar card" style="padding:12px;flex-wrap:wrap;gap:8px">
      <select id="r-f"><option value="">全部专业领域</option>${Object.entries(META.fields).map(([k, n]) => `<option value="${k}">${esc(n)}</option>`).join('')}</select>
      <select id="r-y"><option value="">全部发布年份</option></select>
      <select id="r-b"><option value="">全部业务</option>${Object.entries(META.businesses).map(([k, b]) => `<option value="${k}">${k} · ${esc(b.name)}</option>`).join('')}</select>
      <select id="r-s"><option value="">全部生效状态</option></select>
      <input type="text" id="r-q" aria-label="搜索政策法规" placeholder="检索标题/文号/发文机关…">
      <label class="f" style="display:flex;align-items:center;gap:4px;font-weight:400"><input type="checkbox" id="r-active"> 排除已失效 / 征求意见</label>
      <label class="f" style="display:flex;align-items:center;gap:4px;font-weight:400"><input type="checkbox" id="r-related"> 仅三类业务相关</label>
      <button class="btn" onclick="regSearch()">检索</button>
      <button class="btn sub" onclick="regReset()">重置</button>
    </div>
    <div id="r-summary"></div>
    <div id="r-body"><div class="loading">加载中…</div></div>`;
  if (params.get('field')) $('#r-f').value = params.get('field');
  if (params.get('business')) $('#r-b').value = params.get('business');
  $('#r-q').value = params.get('q') || '';
  $('#r-active').checked = params.get('effective_only') === 'true';
  $('#r-related').checked = params.get('business_related') === 'true';
  await regSearch(params);
}
function regReset() {
  ['#r-f', '#r-y', '#r-b', '#r-s', '#r-q'].forEach(id => { $(id).value = ''; });
  $('#r-active').checked = false; $('#r-related').checked = false;
  regSearch();
}
const regOriginBadge = r => r.origin === 'captured'
  ? '<span class="badge b-official">◉ 采集原文</span>'
  : '<span class="badge b-info">▲ 内置整理</span>';
const regStatusBadge = r => r.status === '现行有效'
  ? '<span class="badge b-verified">✔ 现行有效</span>'
  : `<span class="badge b-pending">⚑ ${esc(r.status === '待核实' ? '来源未注明效力' : r.effective_label || r.status || '来源未注明效力')}</span>`;
function regTable(items, query) {
  return `<div class="work-block">${items.map(r => `<a class="work-row evidence-result" href="${esc(researchHref('regulations/' + encodeURIComponent(r.id), query))}">
    <div><strong>${esc(r.title)}</strong><small>${[r.issuer, r.doc_no, r.issue_date].filter(Boolean).map(esc).join(' · ')}</small></div>
    <span>${regStatusBadge(r)} <span aria-hidden="true">→</span></span></a>`).join('')}</div>`;
}
async function regSearch(initial, page = 1) {
  const qs = new URLSearchParams();
  for (const [k, id] of [['field', '#r-f'], ['year', '#r-y'], ['business', '#r-b'],
                         ['status', '#r-s'], ['q', '#r-q']]) {
    const value = (initial?.get(k) || $(id)?.value || '').trim();
    if (value) qs.set(k, value);
  }
  qs.set('effective_only', String($('#r-active').checked));
  qs.set('business_related', String($('#r-related').checked));
  const pageSize = 50;
  page = Math.max(1, Number.parseInt(initial?.get('page'), 10) || page);
  if (page > 1) qs.set('page', page);
  if (!initial) history.replaceState(history.state, '', researchHref('regulations', qs));
  const box = $('#r-body');
  box.innerHTML = '<div class="loading">加载中…</div>';
  const request = box.dataset.request = String(Number(box.dataset.request || 0) + 1);
  try {
    const d = await api(`/regulations?${qs}&limit=${pageSize}&offset=${(page - 1) * pageSize}`);
    if (!box.isConnected || request !== box.dataset.request) return;
    const ysel = $('#r-y');
    if (ysel) {
      ysel.innerHTML = '<option value="">全部发布年份</option>' +
        d.facets.years.map(y => `<option value="${esc(y.year)}">${esc(y.year)} 年（${y.count}）</option>`).join('');
      if (qs.has('year') && !d.facets.years.some(y => y.year === qs.get('year'))) ysel.add(new Option(qs.get('year'), qs.get('year')));
      ysel.value = qs.get('year') || '';
    }
    const ssel = $('#r-s');
    if (ssel) {
      ssel.innerHTML = '<option value="">全部生效状态</option>' +
        d.facets.statuses.map(s => `<option value="${esc(s.status)}">${esc(s.status)}（${s.count}）</option>`).join('');
      if (qs.has('status') && !d.facets.statuses.some(s => s.status === qs.get('status'))) ssel.add(new Option(qs.get('status'), qs.get('status')));
      ssel.value = qs.get('status') || '';
    }
    const years = d.facets.years.map(y => y.year).filter(y => /^\d{4}$/.test(y));
    const span = years.length ? `${years[years.length - 1]}–${years[0]}` : '—';
    $('#r-summary').innerHTML = `<p class="result-count" role="status">${d.total} 条法规${years.length ? ` · 发布年份 ${esc(span)}` : ''}</p>`;
    box.innerHTML = d.groups.length
      ? d.groups.map(g => `<div class="sec-title">${esc(g.name)}<span class="sub">${g.count} 条</span></div>${regTable(g.items, qs)}`).join('')
      : '<div class="empty"><h3>没有匹配的法规</h3><p>试试缩短关键词，或调整业务和生效状态条件。</p><button class="btn sub" onclick="regReset()">重置筛选</button></div>';
    const pages = Math.ceil(d.total / pageSize);
    if (pages > 1) {
      box.insertAdjacentHTML('beforeend', `<div class="filterbar">
        <button class="btn sub" ${page <= 1 ? 'disabled' : ''} onclick="regSearch(undefined, ${page - 1})">上一页</button>
        <span>第 ${page} / ${pages} 页</span>
        <button class="btn sub" ${page >= pages ? 'disabled' : ''} onclick="regSearch(undefined, ${page + 1})">下一页</button>
      </div>`);
    }
  } catch (e) {
    if (request !== box.dataset.request) return;
    box.innerHTML = `<div class="error-box">检索失败：${esc(e.message)} <button class="btn sub" onclick="regSearch()">重试</button></div>`;
  }
}
async function renderRegulationDetail(rid) {
  const hash = location.hash;
  const { params } = parseHash();
  const fromResearch = params.get('from') === 'research';
  const back = fromResearch ? researchHref('topics', researchListParams(params)) : researchHref('regulations', params);
  const r = await api(`/regulations/${rid}`);
  if (hash !== location.hash) return;
  $('#crumb').textContent = '证据库 / 政策法规';
  viewEl().innerHTML = `
    <header class="page-title"><a href="${esc(back)}">← ${fromResearch ? '返回研究结果' : '政策法规'}</a><h2>${esc(r.title)}</h2>
      <p>${[r.issuer, r.doc_no, r.level].filter(Boolean).map(esc).join(' · ')}</p>
      <div class="page-actions">${regStatusBadge(r)} ${vbadge(r.verified)} ${r.source_url ? `<a class="btn sub" href="${esc(r.source_url)}" target="_blank" rel="noopener">查看发布原文 ↗</a>` : ''}</div>
    </header>
    <div class="card regulation-meta"><span>发布 ${esc(r.issue_date || '日期未标注')}</span><span>生效 ${esc(r.effective_date || '日期未标注')}</span><span>${(r.businesses || []).map(b => esc(BUS(b))).join(' · ')}</span></div>
    <div class="card"><h2>按业务发生日期核对生效时间</h2>
      <form class="form-row" id="rv-form"><input aria-label="业务发生日期" type="date" id="rv-date" required><button class="btn">核对时间</button></form>
      <div id="rv-out" role="status"></div></div>
    <div class="card"><h2>保存的原文段落</h2>
      <ul class="reading-list">${(r.clauses || []).map(x => `<li>${esc(x)}</li>`).join('')
        || `<li>${r.verified === 'captured' ? '该记录无正文快照（旧版空采集），请重新采集' : '暂无摘录'}</li>`}</ul></div>
    <div class="card"><h2>相关专题</h2>
      ${(r.related_topics || []).map(t => `<div class="item"><div class="t"><a href="#/topics/${t.id}">${esc(t.title)}</a></div>
        <div class="m">${esc(t.relation || '相关')}</div></div>`).join('') || '<div class="m" style="color:var(--muted)">暂无关联专题</div>'}</div>`;
  panelForRegulation(r);
  $('#rv-form').addEventListener('submit', event => {
    event.preventDefault();
    checkVersion(rid);
  });
  $('#panel').hidden = true;
  $('#panel-toggle').textContent = '引用依据 ▸';
}
async function checkVersion(rid) {
  const d = $('#rv-date').value;
  const out = $('#rv-out');
  if (!d) { out.innerHTML = '<div class="note">请先选择业务发生日期</div>'; return; }
  out.innerHTML = '<div class="loading">识别中…</div>';
  try {
    const r = await api(`/regulations/${rid}/check-version?date=${d}`);
    out.innerHTML = `<div class="note">${r.applicable ? '✔ 按库内日期字段，该规定在业务发生日<b>已生效</b>' : '⚠ 按库内日期字段，业务发生日早于生效日期或生效日期未知'}<br>
      ${r.note.map(esc).join('<br>')}</div>`;
  } catch (e) { out.innerHTML = `<div class="error-box">识别失败：${esc(e.message)}</div>`; }
}

/* ---------- 行业案例库 ---------- */
async function renderCaseList(params) {
  $('#crumb').textContent = '证据库 / 公开案例';
  viewEl().innerHTML = `
    <div class="filterbar card" style="padding:12px">
      <select id="c-b"><option value="">全部业务</option>${Object.entries(META.businesses).map(([k, b]) => `<option value="${k}">${k} · ${esc(b.name)}</option>`).join('')}</select>
      <select id="c-f"><option value="">全部专业领域</option>${Object.entries(META.fields).map(([k, n]) => `<option value="${k}">${esc(n)}</option>`).join('')}</select>
      <select id="c-t"><option value="">全部来源类型</option><option>问询函</option><option>审计</option><option>处罚</option><option>处罚/调整</option><option>通报</option><option>公告</option><option>实践</option><option>年报披露</option><option>问询回复</option></select>
      <input type="text" id="c-q" aria-label="搜索公开案例" placeholder="检索案例…">
      <button class="btn" onclick="caseSearch()">检索</button>
    </div>
    <div id="c-body"><div class="loading">加载中…</div></div>`;
  $('#c-b').value = params.get('business') || '';
  $('#c-f').value = params.get('field') || '';
  $('#c-t').value = params.get('case_type') || '';
  $('#c-q').value = params.get('q') || '';
  await caseSearch(false);
}
async function caseSearch(recordQuery = true) {
  const qs = new URLSearchParams();
  for (const [k, id] of [['business', '#c-b'], ['field', '#c-f'], ['case_type', '#c-t'], ['q', '#c-q']])
    if ($(id)?.value.trim()) qs.set(k, $(id).value.trim());
  if (recordQuery) history.replaceState(history.state, '', researchHref('cases', qs));
  const box = $('#c-body');
  box.innerHTML = '<div class="loading">加载中…</div>';
  const request = box.dataset.request = String(Number(box.dataset.request || 0) + 1);
  try {
    const d = await api(`/cases?${qs}`);
    if (request !== box.dataset.request) return;
    box.innerHTML = d.total ? `<p class="result-count">${d.total} 个公开案例</p><div class="work-block">` +
      d.items.map(x => `<a class="work-row evidence-result" href="${esc(researchHref('cases/' + encodeURIComponent(x.id), qs))}"><div><strong>${esc(x.title)}</strong><small>${[x.case_type, BUS(x.business), FLD(x.field)].filter(Boolean).map(esc).join(' · ')}</small></div><span aria-hidden="true">→</span></a>`).join('') + '</div>'
      : '<div class="empty"><h3>没有匹配的案例</h3><p>试试用行业或交易方式作为关键词。</p><a class="btn sub" href="#/cases">查看全部案例</a></div>';
  } catch (e) {
    if (request !== box.dataset.request) return;
    box.innerHTML = `<div class="error-box">检索失败：${esc(e.message)} <button class="btn sub" onclick="caseSearch()">重试</button></div>`;
  }
}
async function renderCaseDetail(cid) {
  const hash = location.hash;
  const { params } = parseHash();
  const fromResearch = params.get('from') === 'research';
  const back = fromResearch ? researchHref('topics', researchListParams(params)) : researchHref('cases', params);
  const c = await api(`/cases/${cid}`);
  if (hash !== location.hash) return;
  $('#crumb').textContent = '证据库 / 公开案例';
  viewEl().innerHTML = `
    <header class="page-title"><a href="${esc(back)}">← ${fromResearch ? '返回研究结果' : '公开案例'}</a><h2>${esc(c.title)}</h2>
      <p>${[c.case_type, c.source_type].filter(Boolean).map(esc).join(' · ')}</p><div class="page-actions">${vbadge(c.verified)} ${c.source_url ? `<a class="btn sub" href="${esc(c.source_url)}" target="_blank" rel="noopener">查看来源原文 ↗</a>` : ''}</div></header>
    <div class="card"><h2>公开披露与原文摘录</h2><div class="source-excerpt">${esc(c.structure || c.summary || '-')}</div></div>
    <div class="grid2">
      <div class="card"><h2>可比条件</h2><ul class="reading-list">${(c.comparables || []).map(x => `<li>${esc(x)}</li>`).join('') || '<li>暂无</li>'}</ul></div>
      <div class="card"><h2>差异与适用边界</h2><ul class="reading-list">${(c.differences || []).map(x => `<li>${esc(x)}</li>`).join('') || '<li>暂无</li>'}</ul></div>
    </div>
    <div class="card"><h2>相关专题</h2>${(c.related_topics || []).map(t => `<div class="item"><div class="t"><a href="#/topics/${t.id}">${esc(t.title)}</a></div></div>`).join('') || '<div class="m" style="color:var(--muted)">暂无</div>'}</div>`;
  panelForCase(c);
}

/* ---------- 研究项目 ---------- */
const FACT_CATS = ['参与主体及关联关系', '商品/服务与交易方式', '合同定价与结算', '货权/成果/风险责任', '付款回款融资担保', '业务发生时间', '集团制度与历史意见'];
const DIMS = ['业务实质与风险承担', '会计处理及利润表现', '税费及现金影响', '资金占用', '国资监管与审批', '实施条件与复杂度'];

function projectNext(p) {
  const base = `#/projects/${p.id}`;
  if (p.pending_count) return { href: base + '?tab=facts', label: `补充 ${p.pending_count} 项资料` };
  if (p.review_count) return { href: base + '?tab=reports', label: '继续审阅' };
  if (p.report_count > p.reviewed_count) return { href: base + '?tab=reports', label: '继续编辑材料' };
  if (p.report_count) return { href: base + '?tab=reports', label: '查看决策材料' };
  if (!p.description?.trim()) return { href: base + '?tab=overview', label: '补写业务问题' };
  if (!p.fact_count) return { href: base + '?tab=facts', label: '记录业务资料' };
  if (!p.analysis_count) return { href: base + '?tab=analysis', label: '记录专业判断' };
  if (!p.comparison_count) return { href: base + '?tab=compare', label: '比较备选方案' };
  return { href: base + '?tab=reports', label: '生成决策材料' };
}

async function renderProjectList() {
  const hash = location.hash;
  const d = await api('/projects');
  if (hash !== location.hash) return;
  viewEl().innerHTML = `
    <header class="page-title"><h2>决策事项</h2><p>继续补资料、做判断或生成材料。${d.total ? ` 共 ${d.total} 个事项。` : ''}</p></header>
    ${d.total ? `<div class="work-block">${d.items.map(p => {
      const step = projectNext(p);
      return `<div class="work-row"><div><a href="#/projects/${p.id}"><strong>${esc(p.title)}</strong></a><small>${esc(BUS(p.business))} · ${p.pending_count} 项待补 · ${p.report_count} 份材料</small></div><a href="${step.href}">${step.label} →</a></div>`;
    }).join('')}</div>`
      : '<div class="empty"><h3>还没有决策事项</h3><p>记录要回答的业务问题，再补上判断所需的资料。</p><div class="page-actions"><a class="btn" href="#/projects/new">创建事项</a><a class="btn sub" href="#/topics">从研究专题开始</a></div></div>'}`;
}

function renderProjectNew(params = new URLSearchParams()) {
  $('#crumb').textContent = '决策事项 / 新建';
  const intent = RESEARCH_INTENTS[params.get('intent')];
  const topicId = params.get('topic_id') || '';
  const topic = params.get('topic') || '';
  viewEl().innerHTML = `
    <header class="page-title"><a href="#/projects">← 决策事项</a><h2>新建决策事项</h2>
      <p>${intent ? esc(intent.label) + ' · ' : ''}先记录要回答的问题和已知背景。</p></header>
    <form class="card project-form" id="new-project">
      ${topicId && topic ? `<div class="note">研究起点 <a href="#/topics/${encodeURIComponent(topicId)}">${esc(topic)} ↗</a></div>` : ''}
      <label class="f" for="np-title">事项名称</label><input id="np-title" type="text" placeholder="例如：LPG 购销转委托加工的财务影响" required>
      <label class="f" for="np-biz">业务类型</label>
      <select id="np-biz" required><option value="" disabled selected>选择业务类型</option>${Object.entries(META.businesses).map(([k, b]) => `<option value="${k}">${esc(b.name)}</option>`).join('')}</select>
      <label class="f" for="np-desc">业务问题与背景</label>
      <textarea id="np-desc" rows="5" placeholder="要做什么判断？涉及哪些主体、合同或安排？"></textarea>
      <div class="page-actions"><button class="btn" type="submit">创建事项</button><a class="btn sub" href="#/projects">取消</a></div>
      <p id="np-msg" class="form-feedback" role="status"></p>
    </form>`;
  $('#np-title').value = params.get('title') || '';
  const business = params.get('business');
  if (Object.hasOwn(META.businesses, business)) $('#np-biz').value = business;
  $('#np-desc').value = params.get('question') || (topic && !topicId ? '研究专题：' + topic + '\n业务背景：' : '');
  $('#new-project').addEventListener('submit', event => {
    event.preventDefault();
    createProject(topicId);
  });
}

async function createProject(topicId) {
  const form = $('#new-project');
  const button = $('button[type="submit"]', form);
  const out = $('#np-msg', form);
  const title = $('#np-title', form).value.trim();
  if (button.disabled) return;
  if (!title) { out.textContent = '请填写事项名称'; return; }
  button.disabled = true;
  out.textContent = '正在创建…';
  try {
    const r = await api('/projects', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title, business: $('#np-biz', form).value, description: $('#np-desc', form).value.trim(), source_topic_id: topicId || null }) });
    if (form.isConnected) location.hash = `#/projects/${r.id}?tab=facts`;
  } catch (e) { out.textContent = '创建失败：' + e.message; }
  finally { button.disabled = false; }
}

const PTABS = [['overview', '业务概况'], ['facts', '业务资料'], ['analysis', '专业分析'], ['compare', '方案比较'], ['reports', '决策材料']];
async function renderProjectDetail(pid, params) {
  const hash = location.hash;
  const p = await api(`/projects/${pid}`);
  if (hash !== location.hash) return;
  const pending = p.facts_by.pending.length;
  const facts = p.facts_by.fact.filter(f => f.value?.trim()).length;
  const analyses = Object.values(p.analyses).filter(a => a.content?.trim()).length;
  const reviewed = p.reports.filter(r => r.review_status === 'reviewed').length;
  const next = projectNext({ ...p, pending_count: pending, fact_count: facts, analysis_count: analyses,
    comparison_count: p.comparisons.length, report_count: p.reports.length, reviewed_count: reviewed,
    review_count: p.reports.filter(r => r.review_status === 'pending_review').length });
  const tab = PTABS.some(([k]) => k === params.get('tab')) ? params.get('tab') : 'overview';
  $('#crumb').textContent = '决策事项';
  const status = [
    p.description?.trim() ? '已填写' : '待补写',
    pending ? `${pending} 项待补` : facts ? `${facts} 条事实` : '待记录',
    `${analyses} 个专业已记录`,
    p.comparisons.length ? `${p.comparisons.length} 组比较` : '待比较',
    p.reports.length ? `${reviewed} / ${p.reports.length} 份已审阅` : '待生成',
  ];
  viewEl().innerHTML = `
    <header class="page-title project-title"><a href="#/projects">← 决策事项</a><h2>${esc(p.title)}</h2>
      <p>${esc(BUS(p.business))}${p.source_topic_title ? ` · <a data-project-source href="#/topics/${encodeURIComponent(p.source_topic_id)}">研究起点：${esc(p.source_topic_title)} ↗</a>` : ''}</p></header>
    <nav class="project-steps" aria-label="事项步骤">${PTABS.map(([key, label], i) => `<a href="#/projects/${pid}?tab=${key}" aria-label="${label}" aria-describedby="step-${key}" ${tab === key ? 'aria-current="step"' : ''}><strong>${label}</strong><small id="step-${key}">${status[i]}</small></a>`).join('')}</nav>
    <div id="ptab-body"></div>`;
  const aiTasks = [['missing_facts','识别需要补充的业务资料'],['compare_schemes','比较已记录的方案'],['draft_report','起草项目研究摘要']];
  if (tab === 'compare') aiTasks.unshift(aiTasks.splice(1,1)[0]);
  if (tab === 'reports') aiTasks.unshift(aiTasks.pop());
  const body = $('#ptab-body');
  if (tab === 'overview') {
    const parties = p.facts_by.fact.filter(x => x.category.startsWith('参与主体'));
    const dates = p.facts_by.fact.filter(x => x.category.startsWith('业务发生'));
    body.innerHTML = `
      <div class="card"><h2>业务问题与背景</h2>
        <div class="m" style="color:var(--muted)">${esc(BUS(p.business))} · 状态：${esc(p.status)} · 更新 ${esc(p.updated_at || '')}</div>
        <p class="project-description">${esc(p.description || '待补充业务描述')}</p>
        ${parties.length ? `<div class="flow" style="margin-top:10px"><span class="node">参与主体</span>${parties.map(x => `<span class="arrow">→</span><span class="node" title="${esc(x.value)}">${esc(x.key)}</span>`).join('')}</div>` : ''}
        ${dates.length ? `<div class="timeline" style="margin-top:12px">${dates.map(x => `<div class="tl-item"><span class="tl-date">${esc(x.key)}</span>${esc(x.value)}</div>`).join('')}</div>` : ''}
        <div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap">
          <button class="btn sub" onclick="patchProject(${pid})">编辑概况</button></div></div>
      <div class="next-action"><div><h3>下一步</h3><p>${next.label}</p></div><a class="btn" href="${next.href}">继续 →</a></div>`;
  } else if (tab === 'facts') {
    body.innerHTML = `
      ${(pending ? ['pending', 'fact', 'assumption'] : ['fact', 'pending', 'assumption']).map(kind => {
        const label = kind === 'fact' ? '已知事实' : kind === 'assumption' ? '假设' : '需补充的业务资料';
        const items = p.facts_by[kind];
        return `<div class="card"><div class="section-heading compact-heading"><h2>${label}（${items.length}）</h2>
          <button class="ghost" onclick="addFactUI(${pid},'${kind}')">＋ 添加${label}</button></div>
          ${items.map(x => `<div class="fact-row" id="fact-${x.id}"><div><strong>${esc(x.key)}</strong><p class="m">${esc(x.category)}</p>
            ${x.value ? `<p>${esc(x.value)}</p>` : ''}${x.note ? `<p class="m">${esc(x.note)}</p>` : ''}</div>
            <div class="page-actions"><button class="ghost" onclick="editFact(${x.id},${pid})">${kind === 'pending' ? '补充资料' : '编辑'}</button>
            <button class="ghost" style="color:var(--red)" onclick="delFact(${x.id},${pid})">删除</button></div></div>`).join('')}
          <div id="af-${kind}"></div></div>`;
      }).join('')}`;
  } else if (tab === 'analysis') {
    body.innerHTML = `
      <div class="note">以下为研究判断草稿；请将分析结论与支持它的业务事实、假设和来源一同记录。</div>
      ${Object.entries(META.fields).map(([f, name]) => {
        const a = p.analyses[f];
        return `<div class="card"><h2>${esc(name)}</h2>
          <textarea class="editor" aria-label="${esc(name)}" id="an-${f}" data-saved="${Boolean(a?.content?.trim())}" style="min-height:120px" placeholder="记录判断、支持它的事实或原文，以及还有哪些条件待核实。">${esc(a ? a.content : '')}</textarea>
          <div style="margin-top:6px"><button class="btn" onclick="saveAnalysis(${pid},'${f}')">保存${esc(name)}</button>
          <span class="m" id="an-msg-${f}" style="font-size:12px;color:var(--green)"></span></div></div>`;
      }).join('')}`;
  } else if (tab === 'compare') {
    body.innerHTML = `
      ${p.comparisons.map(c => renderComparison(c, pid)).join('')}
      <div class="card"><h2>新建方案比较</h2>
        <div class="form-row"><div style="flex:1"><label class="f">比较标题</label><input type="text" id="cmp-title" style="width:100%" placeholder="例：购销 vs 委托加工"></div></div>
        <div class="form-row"><label class="f"><input type="checkbox" id="cmp-suff"> 资料是否足以支撑定量测算（未勾选则按定性比较呈现）</label></div>
        <div class="form-row"><div style="flex:1"><label class="f">总体假设（明示）</label><input type="text" id="cmp-assump" style="width:100%" placeholder="例：定价规则与损耗率待核实"></div></div>
        <div id="cmp-schemes" class="schemes"></div>
        <div style="margin:8px 0"><button class="ghost" onclick="addScheme()">＋ 添加方案</button></div>
        <button class="btn" onclick="saveComparison(${pid})">保存比较</button>
        <span class="m" id="cmp-msg" style="font-size:12.5px;color:var(--muted)"></span></div>`;
    addScheme(); addScheme();
  } else {
    body.innerHTML = `
      <div class="card"><h2>生成决策材料</h2><p class="m">使用事项中已保存的资料生成可编辑草稿。</p>
        <form class="page-actions" id="project-report-form">
          <select id="project-report-kind" aria-label="材料类型">${Object.entries(META.report_kinds).map(([k, n]) => `<option value="${k}">${esc(n)}</option>`).join('')}</select>
          <button class="btn" type="submit" id="project-report-generate">生成草稿</button>
        </form>
        <p class="form-feedback" id="project-report-msg" role="status"></p>
      </div>
      <div id="p-reports">${reportRows(p.reports)}</div>`;
    $('#project-report-form').addEventListener('submit', event => {
      event.preventDefault();
      genReport('project', pid, $('#project-report-kind').value, null, $('#project-report-generate'), $('#project-report-msg'));
    });
  }
  if (tab === 'facts') {
    const fact = p.facts.find(item => String(item.id) === params.get('fact'));
    if (fact) editFact(fact.id, pid, fact);
  }
  if (tab === 'facts' || tab === 'analysis' || tab === 'compare') {
    const actions = { facts: ['analysis', '记录专业判断'], analysis: ['compare', '比较备选方案'], compare: ['reports', '生成决策材料'] };
    const [key, label] = actions[tab];
    body.insertAdjacentHTML('beforeend', `<div class="next-action"><div><h3>下一步</h3><p>${label}</p></div><a class="btn" href="#/projects/${pid}?tab=${key}">继续 →</a></div>`);
  }
  aiPanel('project', p.id, aiTasks);
}
function renderComparison(c, pid) {
  const rows = DIMS.map((name, index) => [name, c.schemes.map(s => (s.dimensions || [])[index] || {})])
    .filter(([, values]) => values.some(v => v.mono || v.group));
  return `<div class="card"><h2>${esc(c.title)}
    ${c.data_sufficient ? '' : '<span class="badge b-pending">资料不足 · 定性比较</span>'}</h2>
    ${c.assumptions ? `<div class="note"><b>假设：</b>${esc(c.assumptions)}</div>` : ''}
    ${c.note ? `<div class="note">${esc(c.note)}</div>` : ''}
    <div class="cmp-wrap"><table class="tbl">
      <tr><th class="dim-col">维度</th>${c.schemes.map(s => `<th>${esc(s.name)}<div class="m" style="color:var(--muted);font-size:11.5px;font-weight:400">${esc(s.structure || '')}</div></th>`).join('')}</tr>
      ${rows.map(([name, values]) => `<tr><td class="dim-col">${name}</td>${values.map(x =>
        `<td class="cmp-cell">${x.mono ? `<div><span class="view-tag">单体</span>${esc(x.mono)}</div>` : ''}
          ${x.group ? `<div><span class="view-tag">集团</span>${esc(x.group)}</div>` : ''}
          ${x.mono || x.group ? '' : '<span class="m">待补充</span>'}</td>`
      ).join('')}</tr>`).join('')}
    </table></div>
    <div style="margin-top:8px"><button class="btn danger" onclick="delComparison(${c.id},${pid})">删除该比较</button></div></div>`;
}
function addScheme() {
  const box = $('#cmp-schemes');
  const div = document.createElement('div');
  div.className = 'card';
  div.innerHTML = `
    <label class="f">方案名称<input type="text" class="sc-name" placeholder="例如：现有购销模式"></label>
    <label class="f">交易结构<input type="text" class="sc-struct" placeholder="例如：贸易公司采购后转售给工厂"></label>
    <details><summary>补充单体与集团影响</summary>
    ${DIMS.map(d => `<div class="form-row"><div style="flex:1"><label class="f">${d} · 单体视角</label><input type="text" class="d-${d}-mono" style="width:100%"></div>
      <div style="flex:1"><label class="f">${d} · 集团视角</label><input type="text" class="d-${d}-group" style="width:100%"></div></div>`).join('')}</details>
    ${box.childElementCount >= 2 ? '<button class="ghost remove-scheme" type="button">移除方案</button>' : ''}`;
  box.appendChild(div);
  $('.remove-scheme', div)?.addEventListener('click', () => div.remove());
}
async function saveComparison(pid) {
  const schemes = $$('#cmp-schemes .card').map(el => ({
    name: $('.sc-name', el).value.trim(),
    structure: $('.sc-struct', el).value.trim(),
    dimensions: DIMS.map(d => ({ dim: d, mono: $(`.d-${CSS.escape(d)}-mono`, el).value.trim(), group: $(`.d-${CSS.escape(d)}-group`, el).value.trim() })),
  })).filter(s => s.name);
  if (schemes.length < 2) { $('#cmp-msg').textContent = '至少填写两个方案名称'; return; }
  try {
    await api(`/projects/${pid}/comparisons`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title: $('#cmp-title').value.trim() || '方案比较', schemes,
        data_sufficient: $('#cmp-suff').checked, assumptions: $('#cmp-assump').value.trim() }) });
    route();
  } catch (e) { $('#cmp-msg').textContent = '保存失败：' + e.message; }
}
async function delComparison(cid, pid) {
  if (!confirm('确认删除该方案比较？')) return;
  await api(`/comparisons/${cid}`, { method: 'DELETE' });
  route();
}
function addFactUI(pid, kind) {
  $$('#ptab-body [id^="af-"]').forEach(host => { host.innerHTML = ''; });
  const box = $(`#af-${kind}`);
  box.innerHTML = `
    <div class="card" style="margin-top:10px;background:var(--blue-50)">
      <div class="form-row"><div><label class="f" for="nf-cat">类别</label>
        <select id="nf-cat">${FACT_CATS.map(c => `<option>${c}</option>`).join('')}</select></div>
        <div style="flex:1"><label class="f" for="nf-key">要点</label><input type="text" id="nf-key" style="width:100%"></div></div>
      <div class="form-row"><div style="flex:1"><label class="f" for="nf-val">内容</label><input type="text" id="nf-val" style="width:100%"></div>
        <div style="flex:1"><label class="f" for="nf-note">备注（影响/来源）</label><input type="text" id="nf-note" style="width:100%"></div></div>
      <button class="btn" onclick="saveFact(${pid},'${kind}')">保存</button>
      <span class="m" id="nf-msg" role="status" style="font-size:12.5px;color:var(--muted)"></span></div>`;
  $('#nf-key', box).focus();
}
async function saveFact(pid, kind) {
  const key = $('#nf-key').value.trim();
  if (!key) { $('#nf-msg').textContent = '请填写要点'; return; }
  try {
    await api(`/projects/${pid}/facts`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ category: $('#nf-cat').value, key, value: $('#nf-val').value.trim(),
        kind, note: $('#nf-note').value.trim() }) });
    route();
  } catch (e) { $('#nf-msg').textContent = '保存失败：' + e.message; }
}
async function editFact(fid, pid, fact) {
  const hash = location.hash;
  const x = fact || (await api(`/projects/${pid}`)).facts.find(item => item.id === fid);
  if (!x || hash !== location.hash) return;
  $$('#ptab-body [id^="af-"]').forEach(host => { host.innerHTML = ''; });
  const box = $(`#af-${x.kind}`);
  box.innerHTML = `<div class="card"><h2>${esc(x.key)}</h2><label class="f" for="ef-value">业务事实或资料内容</label><textarea id="ef-value" class="editor" style="min-height:100px">${esc(x.value)}</textarea><label class="f" for="ef-note">依据与来源</label><input id="ef-note" value="${esc(x.note)}"><label class="f" for="ef-kind">资料性质</label><select id="ef-kind"><option value="fact">已知事实</option><option value="assumption">分析假设</option><option value="pending">需补充资料</option></select><div style="margin-top:12px"><button class="btn" onclick="saveFactEdit(${fid})">保存资料</button><button class="btn sub" onclick="closeFactEditor()">取消</button></div><p id="ef-msg" role="status"></p></div>`;
  $('#ef-kind').value = x.kind;
  $('#ef-value', box).focus({ preventScroll: true });
  box.scrollIntoView({ block: 'center' });
}
function closeFactEditor() {
  const {params} = parseHash();
  if (params.has('fact')) {
    params.delete('fact');
    location.replace(location.hash.split('?')[0] + '?' + params);
  } else route();
}
async function saveFactEdit(fid) {
  if (!$('#ef-value').value.trim()) { $('#ef-msg').textContent='请填写业务资料内容'; return; }
  try { await api(`/facts/${fid}`, {method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({value:$('#ef-value').value, note:$('#ef-note').value,kind:$('#ef-kind').value})}); if ($('#ef-msg')) closeFactEditor(); }
  catch(e) { $('#ef-msg').textContent='保存失败：'+e.message; }
}
async function delFact(fid, pid) {
  if (!confirm('确认删除该条事实？')) return;
  await api(`/facts/${fid}`, { method: 'DELETE' });
  route();
}
async function saveAnalysis(pid, field) {
  const editor = $(`#an-${field}`);
  const message = $(`#an-msg-${field}`);
  const content = editor.value;
  try {
    await api(`/projects/${pid}/analyses`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ field, content }) });
    if (!message.isConnected) return;
    editor.dataset.saved = String(Boolean(content.trim()));
    $('#step-analysis').textContent = `${$$('#ptab-body textarea[data-saved=true]').length} 个专业已记录`;
    message.textContent = '已保存 ✔';
    refreshProjectAssist(pid);
  } catch (e) { message.textContent = '保存失败：' + e.message; }
}
async function patchProject(pid) {
  const p = await api(`/projects/${pid}`);
  $('#ptab-body').innerHTML = `<div class="card"><h2>编辑业务概况</h2><label class="f" for="ep-title">项目名称</label><input id="ep-title" value="${esc(p.title)}"><label class="f" for="ep-desc">业务描述</label><textarea id="ep-desc" class="editor">${esc(p.description)}</textarea><button class="btn" onclick="saveProjectOverview(${pid})">保存概况</button><button class="btn sub" onclick="route()">取消</button><p id="ep-msg" role="status"></p></div>`;
}
async function saveProjectOverview(pid) {
  if (!$('#ep-title').value.trim()) { $('#ep-msg').textContent = '请填写项目名称'; return; }
  try { await api(`/projects/${pid}`, {method:'PATCH', headers:{'Content-Type':'application/json'}, body:JSON.stringify({title:$('#ep-title').value.trim(),description:$('#ep-desc').value})}); await route(); }
  catch(e) { $('#ep-msg').textContent = '保存失败：' + e.message; }
}
/* ---------- 报告中心 ---------- */
const REPORT_STAGES = { draft: '研究草稿', pending_review: '审阅中', reviewed: '已审阅' };

function reportRows(items, projectTitles = new Map()) {
  if (!items.length) return '<div class="empty">当前没有材料。</div>';
  return `<div class="work-block">${items.map(r => {
    const source = r.ref_type === 'project' ? projectTitles.get(r.ref_id) : '研究专题';
    return `<a class="work-row evidence-result" href="#/reports/${r.id}"><div><strong>${esc(r.title)}</strong>
      <small>${[source, META.report_kinds[r.kind] || r.kind, '第 ' + r.version + ' 版'].filter(Boolean).map(esc).join(' · ')}</small></div><span>${rbadge(r.review_status)} <span aria-hidden="true">→</span></span></a>`;
  }).join('')}</div>`;
}

async function renderReportList(params) {
  const hash = location.hash;
  const [reports, projects] = await Promise.all([api('/reports'), api('/projects')]);
  if (hash !== location.hash) return;
  const stage = params.get('stage') || '';
  const kind = params.get('kind') || '';
  const project = params.get('project') || '';
  const matching = reports.items.filter(r => (!stage || r.review_status === stage) && (!kind || r.kind === kind)
    && (!project || (r.ref_type === 'project' && r.ref_id === project)));
  const titles = new Map(projects.items.map(p => [String(p.id), p.title]));
  const options = projects.items.map(p => `<option value="${p.id}">${esc(p.title)}</option>`).join('');
  viewEl().innerHTML = `<header class="page-title"><h2>决策材料</h2><p>编辑草稿、记录审阅状态并导出。</p></header>
    <section class="next-action"><div><h3>从事项生成材料</h3>
      <p>${projects.total ? '选择事项，使用已保存的业务资料起草。' : '先创建事项，或从研究专题直接生成报告。'}</p></div>
      ${projects.total ? `<form class="page-actions" id="pick-project"><select aria-label="选择事项" required><option value="">选择事项</option>${options}</select><button class="btn">进入事项 →</button></form>`
        : '<div class="page-actions"><a class="btn" href="#/projects/new">创建事项</a><a class="btn sub" href="#/topics">查看研究专题</a></div>'}
    </section>
    <nav class="stage-tabs" aria-label="文稿阶段">${[['', '全部'], ...Object.entries(REPORT_STAGES)].map(([key, label]) => {
      const q = new URLSearchParams(params);
      if (key) q.set('stage', key); else q.delete('stage');
      return `<a href="#/reports${q.size ? '?' + q : ''}" ${key === stage ? 'aria-current="page"' : ''}>${label} <span>${key ? reports.items.filter(r => r.review_status === key).length : reports.total}</span></a>`;
    }).join('')}</nav>
    ${reports.total ? `<form class="filterbar" id="report-filter">
      <select id="rp-k" aria-label="材料类型"><option value="">全部材料类型</option>${Object.entries(META.report_kinds).map(([k, n]) => `<option value="${k}">${esc(n)}</option>`).join('')}</select>
      <select id="rp-project" aria-label="关联事项"><option value="">全部事项与专题</option>${options}</select>
      <button class="btn sub">应用筛选</button>
    </form>` : ''}
    ${matching.length ? reportRows(matching, titles) : `<div class="empty"><h3>${reports.total ? '没有匹配的材料' : '还没有决策材料'}</h3>${params.size ? '<a href="#/reports">查看全部材料</a>' : '<p>生成的草稿会在这里出现。</p>'}</div>`}`;
  $('#pick-project')?.addEventListener('submit', event => {
    event.preventDefault();
    location.hash = `#/projects/${$('select', event.currentTarget).value}?tab=reports`;
  });
  if ($('#report-filter')) {
    $('#rp-k').value = kind;
    $('#rp-project').value = project;
    $('#report-filter').addEventListener('submit', event => {
      event.preventDefault();
      const q = new URLSearchParams();
      for (const [key, value] of [['stage', stage], ['kind', $('#rp-k').value], ['project', $('#rp-project').value]]) {
        if (value) q.set(key, value);
      }
      location.hash = '#/reports' + (q.size ? '?' + q : '');
    });
  }
}

async function renderReportDetail(rid, feedback = '') {
  const hash = location.hash;
  const r = await api(`/reports/${rid}`);
  if (hash !== location.hash) return;
  const source = r.ref_type === 'project' ? `#/projects/${encodeURIComponent(r.ref_id)}?tab=reports` : `#/topics/${encodeURIComponent(r.ref_id)}`;
  viewEl().innerHTML = `<header class="page-title"><div class="page-links"><a href="#/reports">← 决策材料</a><a href="${source}">${r.ref_type === 'project' ? '返回所属事项' : '返回研究专题'} ↗</a></div>
      <h2>${esc(r.title)}</h2><p>第 ${r.version} 版 · ${r.engine === 'llm' ? 'AI 辅助生成' : '由素材模板生成'}</p></header>
    <section class="report-controls">
      <div class="page-actions"><span id="report-stage">${rbadge(r.review_status)}</span>
        <select id="rp-status" aria-label="文稿阶段">${Object.entries(REPORT_STAGES).map(([k, n]) => `<option value="${k}" ${r.review_status === k ? 'selected' : ''}>${n}</option>`).join('')}</select>
        <button id="save-review" class="btn sub">保存文稿阶段</button></div>
      <div class="page-actions"><button id="report-edit" class="btn sub">编辑内容</button>
        <a class="btn" href="/api/reports/${r.id}/export" download>导出 Markdown</a></div>
    </section>
    <p id="report-feedback" class="form-feedback" role="status">${esc(feedback)}</p>
    <section class="card report-paper"><div id="rp-edit" hidden></div><div class="report-md" id="rp-content">${md(r.content || '')}</div></section>
    ${r.citations?.length ? `<details class="card report-citations"><summary>引用来源</summary><div class="report-md">${md(r.citations.join('\n'))}</div></details>` : ''}
    ${r.ref_type === 'project' ? '<button id="report-regenerate" class="ghost">按最新事项资料重新生成 ↑</button>' : ''}`;
  $('#report-edit').addEventListener('click', () => editReport(r));
  $('#save-review').addEventListener('click', () => setReview(r.id));
  $('#report-regenerate')?.addEventListener('click', event => {
    if (!confirm('重新生成会覆盖当前正文，并将材料重置为草稿。继续生成？')) return;
    genReport('project', r.ref_id, r.kind, r.id, event.currentTarget, $('#report-feedback'));
  });
}

function editReport(r) {
  const editor = $('#rp-edit');
  if (!editor.hidden) { $('#re-content').focus(); return; }
  editor.innerHTML = `<label class="f" for="re-content">正文（Markdown）</label><textarea class="editor" id="re-content">${esc(r.content)}</textarea>
    <p class="m">保存正文后，文稿阶段会回到研究草稿。</p>
    <div class="page-actions"><button class="btn" id="save-report-content">保存内容</button><button class="btn sub" id="cancel-report-edit">取消</button></div>
    <p class="form-feedback" id="re-msg" role="status"></p>`;
  editor.hidden = false;
  $('#rp-content').hidden = true;
  $('#save-review').disabled = true;
  $('#save-report-content').addEventListener('click', () => saveReport(r.id));
  $('#cancel-report-edit').addEventListener('click', () => {
    editor.hidden = true;
    $('#rp-content').hidden = false;
    $('#save-review').disabled = false;
    $('#report-edit').focus();
  });
  $('#re-content').focus();
}

async function saveReport(rid) {
  const button = $('#save-report-content'), out = $('#re-msg');
  if (button.disabled) return;
  button.disabled = true;
  out.textContent = '正在保存…';
  try {
    await api(`/reports/${rid}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ content: $('#re-content').value }) });
    if (out.isConnected) await renderReportDetail(rid, '正文已保存，文稿已回到研究草稿。');
  } catch (e) { out.textContent = '保存失败：' + e.message; }
  finally { button.disabled = false; }
}

async function setReview(rid) {
  const button = $('#save-review'), out = $('#report-feedback');
  if (button.disabled) return;
  button.disabled = true;
  try {
    const r = await api(`/reports/${rid}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ review_status: $('#rp-status').value }) });
    if (out.isConnected) {
      $('#report-stage').innerHTML = rbadge(r.review_status);
      $('#rp-status').value = r.review_status;
      out.textContent = '文稿阶段已保存。';
    }
  } catch (e) { out.textContent = '保存失败：' + e.message; }
  finally { button.disabled = false; }
}

async function genReport(refType, refId, kind, bumpOf, button, out) {
  const hash = location.hash;
  if (button?.disabled) return;
  if (button) button.disabled = true;
  if (out) out.textContent = '正在生成草稿…';
  try {
    const r = await api('/reports/generate', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind: kind || 'topic', ref_type: refType, ref_id: String(refId), bump_of: bumpOf || null }) });
    if (hash !== location.hash && !button?.isConnected) return;
    const next = `#/reports/${r.id}`;
    if (next === hash) await renderReportDetail(r.id, '已按最新资料生成草稿。');
    else location.hash = next;
  } catch (e) {
    if (out) out.textContent = '生成失败：' + e.message;
    else if (hash === location.hash) alert('生成失败：' + e.message);
  } finally { if (button) button.disabled = false; }
}

/* ---------- 内部知识库 ---------- */
async function renderKnowledge(params) {
  $('#crumb').textContent = '证据库 / 专业资料';
  viewEl().innerHTML = `
    <div class="filterbar card" style="padding:12px">
      <select id="k-t"><option value="">全部类型</option><option>集团制度</option><option>历史项目</option><option>审计意见</option><option>外部专业意见</option><option>企业公开披露</option><option>期刊研究</option></select>
      <input type="text" id="k-q" aria-label="搜索专业资料" placeholder="检索标题或正文…">
      <button class="btn" onclick="kSearch()">检索</button></div>
    <div id="k-body"><div class="loading">加载中…</div></div>`;
  $('#k-q').value = params.get('q') || '';
  await kSearch();
}
async function kSearch() {
  const qs = new URLSearchParams();
  if ($('#k-t').value) qs.set('ktype', $('#k-t').value);
  if ($('#k-q').value) qs.set('q', $('#k-q').value);
  const box = $('#k-body');
  box.innerHTML = '<div class="loading">加载中…</div>';
  try {
    const d = await api(`/knowledge?${qs}`);
    box.innerHTML = d.total ? d.items.map(k => `
      <div class="card item"><div class="t">${k.internal ? '<span class="badge b-blue">内部</span>' : '<span class="badge b-info">外部资料</span>'}
        <span class="tag">${esc(k.ktype || '-')}</span>${esc(k.title)}</div>
        <div class="m">版本 ${esc(k.version || '-')} · 适用范围：${esc(k.scope || '-')} · 来源：${esc(k.source || '-')} ${k.source?.startsWith('采集原文：https://') ? `<a href="${esc(k.source.slice(5))}" target="_blank" rel="noopener">打开来源 ↗</a>` : ''}</div>
        <details style="margin-top:12px"><summary>阅读采集全文（${(k.content || '').length.toLocaleString()} 字符）</summary><div class="source-excerpt">${esc(k.content || '')}</div></details></div>`).join('')
      : '<div class="empty"><h3>没有匹配的资料</h3><p>可换用更短的关键词，或导入已有的公开资料。</p><a class="btn sub" href="#/ingest">导入资料</a></div>';
  } catch (e) {
    box.innerHTML = `<div class="error-box">检索失败：${esc(e.message)} <button class="btn sub" onclick="kSearch()">重试</button></div>`;
  }
}

/* ---------- 右侧依据与 AI 辅助面板 ---------- */
function setEvidencePanel(open) {
  $('#panel').hidden = !open;
  const toggle = $('#panel-toggle');
  toggle.textContent = open ? '引用依据 ◂' : '引用依据 ▸';
  toggle.setAttribute('aria-expanded', String(open));
  if (open) $('#panel-close').focus();
  else toggle.focus();
}
$('#panel-toggle').addEventListener('click', () => setEvidencePanel($('#panel').hidden));
$('#panel-close').addEventListener('click', () => setEvidencePanel(false));

function evidenceHTML(items) {
  return items.map(x => `<div class="ev-item"><b>${esc(x.title)}</b>
    <div class="ev-meta">${esc(x.meta || '')} ${x.link ? `<a href="${esc(x.link)}" target="_blank" rel="noopener">原文入口</a>` : ''}</div>
    ${x.badge ? vbadge(x.badge) : ''}</div>`).join('') || '<div class="ev-meta">当前视图暂无独立依据条目</div>';
}
const AI_RESULTS = new Map();
const AI_REQUESTS = new Map();
let projectAssistVersion = 0;

function aiPanel(contextType, contextId, tasks) {
  $('#research-ai')?.remove();
  const placeholders = {
    topic: '例如：还需要哪些合同和履约资料？',
    regulation: '例如：这项规定的适用主体和生效条件是什么？',
    case: '例如：哪些业务事实可以和本案例进行对照？',
    project: '例如：确定会计处理前，还需要补齐哪些资料？',
  };
  const sourceNotes = {
    topic: '基于专题关联的资料节选生成。',
    regulation: '基于当前政策原文的相关节选生成。',
    case: '基于当前案例及其来源节选生成。',
    project: '基于事项中已保存的业务资料生成。',
  };
  const enabled = Boolean(META.ai_enabled);
  const markup = `
    <section class="card research-ai" id="research-ai" aria-labelledby="research-ai-title">
      <h2 id="research-ai-title" tabindex="-1">AI 辅助研究</h2>
      <p class="ai-description">${sourceNotes[contextType]} 选择任务后点击开始。</p>
      <form id="ai-form">
        <div class="ai-fields">
          <div><label for="ai-task">研究任务</label>
            <select id="ai-task" ${enabled ? '' : 'disabled'}>${tasks.map(([task, name]) => `<option value="${esc(task)}">${esc(name)}</option>`).join('')}</select></div>
          <div><div class="ai-label-line"><label for="ai-question">具体问题（选填）</label><span class="ai-character-count" id="ai-count">0 / 600</span></div>
            <textarea id="ai-question" rows="2" maxlength="600" aria-describedby="ai-count" placeholder="${placeholders[contextType]}" ${enabled ? '' : 'disabled'}></textarea></div>
        </div>
        <div class="ai-actions">
          <button class="btn" type="submit" id="ai-run" ${enabled ? '' : 'disabled'}>开始辅助研究</button>
          <span class="ai-state-note">${enabled ? '生成草稿附有本次引用的资料。' : '模型尚未配置，配置 TFA_AI_API_KEY 后可使用。'}</span>
        </div>
      </form>
      <div id="ai-out" aria-live="polite"></div>
    </section>`;
  const topicMount = $('[data-topic-assistant]');
  if (contextType === 'topic' && topicMount) topicMount.innerHTML = markup;
  else if (contextType === 'project' && $('#ptab-body')) $('#ptab-body').insertAdjacentHTML('beforeend', markup);
  else viewEl().insertAdjacentHTML('beforeend', markup);

  const card = $('#research-ai');
  const task = $('#ai-task', card);
  const question = $('#ai-question', card);
  const button = $('#ai-run', card);
  card.dataset.contextType = contextType;
  card.dataset.contextId = String(contextId);
  card._contextVersion = contextType === 'project' ? ++projectAssistVersion : 0;

  const updateCount = () => { $('#ai-count', card).textContent = `${question.value.length} / 600`; };
  const changed = () => {
    updateCount();
    $('#ai-out', card).replaceChildren();
    button.textContent = '开始辅助研究';
  };
  $('#ai-form', card).addEventListener('submit', event => {
    event.preventDefault();
    runAssist(card);
  });
  task.addEventListener('change', changed);
  question.addEventListener('input', changed);

  if (enabled && contextType !== 'project') {
    const recent = [...AI_RESULTS.values()].reverse().find(({payload}) =>
      payload.context_type === contextType && payload.context_id === String(contextId) &&
      tasks.some(([key]) => key === payload.task)
    );
    if (recent) {
      task.value = recent.payload.task;
      question.value = recent.payload.question;
      updateCount();
      renderAssistResult(card, recent.result, recent.payload, '本次会话上次生成');
    }
  }
}
function refreshProjectAssist(projectId) {
  const card = $('#research-ai[data-context-type="project"]');
  if (!card || (projectId != null && card.dataset.contextId !== String(projectId))) return;
  card._contextVersion = ++projectAssistVersion;
  $('#ai-run', card).textContent = '开始辅助研究';
  if ($('#ai-out', card).childElementCount) {
    $('#ai-out', card).innerHTML = '<p class="m">事项资料已更新，可重新开始研究。</p>';
  }
}
function renderAssistResult(card, result, payload, status) {
  const citations = result.citations || [];
  $('#ai-run', card).textContent = '查看研究结果';
  $('#ai-out', card).innerHTML = `
    <div class="ai-result-head" tabindex="-1">
      <span><strong>研究草稿</strong>${status ? ` <span class="badge source-label">${esc(status)}</span>` : ''}</span>
      <button type="button" class="ghost ai-copy">复制结果</button>
    </div>
    ${payload.question ? `<p class="ai-run-question">问题 · ${esc(payload.question)}</p>` : ''}
    <div class="ai-prose">${md(result.content)}</div>
    ${citations.length ? `<div class="ai-sources"><b>本次引用的资料（${citations.length}）</b>
      ${citations.map(citation => `<div>${/^#\//.test(citation.href || '')
        ? `<a href="${esc(citation.href)}">[${esc(citation.id)}] ${esc(citation.title)}</a>`
        : `[${esc(citation.id)}] ${esc(citation.title)}`}
        ${/^https?:\/\//.test(citation.url || '') ? ` · <a href="${esc(citation.url)}" target="_blank" rel="noopener">来源原文 ↗</a>` : ''}
      </div>`).join('')}</div>` : '<p class="m">本次结果无外部原文引用。</p>'}
    ${result.engine_note ? `<p class="m">${esc(result.engine_note)}</p>` : ''}`;
  $('.ai-copy', card).addEventListener('click', async event => {
    try {
      await navigator.clipboard.writeText(result.content);
      event.target.textContent = '已复制';
    } catch { event.target.textContent = '请手动选取并复制'; }
  });
}
async function runAssist(card) {
  const button = $('#ai-run', card);
  if (button.disabled) return;
  const task = $('#ai-task', card);
  const question = $('#ai-question', card);
  const version = card._contextVersion;
  const payload = {
    task: task.value,
    context_type: card.dataset.contextType,
    context_id: card.dataset.contextId,
    question: question.value.trim(),
  };
  const key = JSON.stringify([payload, version]);
  const out = $('#ai-out', card);
  const cached = AI_RESULTS.get(key);
  if (cached) {
    renderAssistResult(card, cached.result, payload, '已复用');
    $('.ai-result-head', card).focus();
    return;
  }
  button.disabled = task.disabled = question.disabled = true;
  button.textContent = '正在研究…';
  out.innerHTML = '<p class="ai-progress" role="status">正在根据当前资料生成研究草稿…</p>';
  let pending = AI_REQUESTS.get(key);
  if (!pending) {
    pending = api('/ai/assist', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
    AI_REQUESTS.set(key, pending);
  }
  const current = () => card.isConnected && version === card._contextVersion;
  try {
    const result = await pending;
    if (!result.ok) throw new Error(result.error || '未取得研究结果');
    if (!current() && payload.context_type === 'project') return;
    if (AI_RESULTS.size >= 20 && !AI_RESULTS.has(key)) AI_RESULTS.delete(AI_RESULTS.keys().next().value);
    AI_RESULTS.set(key, {payload, result});
    if (current()) renderAssistResult(card, result, payload, result.cached ? '已复用' : '');
  } catch (error) {
    if (current()) {
      out.innerHTML = `<div class="error-box">${esc(error.message)}。请检查当前资料后重试。</div>`;
      button.textContent = '重试辅助研究';
    }
  } finally {
    if (AI_REQUESTS.get(key) === pending) AI_REQUESTS.delete(key);
    button.disabled = task.disabled = question.disabled = false;
  }
}
function panelForTopic(t) {
  $('#panel-evidence').innerHTML = `<div class="panel-h sub" style="margin-top:0">依据（本专题引用）</div>` + evidenceHTML(
    t.rules.map(r => ({ title: r.title, meta: `${r.doc_no || '未提供文号'} · ${r.issuer || '-'}`, link: r.source_url, badge: r.verified }))
      .concat(t.case_refs.map(c => ({ title: `[案例] ${c.title}`, meta: c.case_type, badge: c.verified }))));
  aiPanel('topic', t.id, [['extract_elements', '提取核心要素'], ['missing_facts', '识别缺失事实'], ['relate_cases', '关联案例']]);
}
function panelForRegulation(r) {
  $('#panel-evidence').innerHTML = `<div class="panel-h sub" style="margin-top:0">依据（本规定）</div>` + evidenceHTML([
    { title: r.title, meta: `${r.doc_no || '未提供文号'} · ${r.issuer || '-'} · ${r.status || '-'}`, link: r.source_url, badge: r.verified },
  ]);
  aiPanel('regulation', r.id, [['explain_rule', '解释规定'], ['extract_elements', '提取核心要素']]);
}
function panelForCase(c) {
  aiPanel('case', c.id, [['relate_cases','分析案例的可借鉴点与边界'],['extract_elements','提取案例业务要素']]);
  $('#panel-evidence').innerHTML = `<div class="panel-h sub" style="margin-top:0">依据（本案例）</div>` + evidenceHTML([
    { title: c.title, meta: `${c.case_type || '-'} · ${c.source_type || '-'}`, badge: c.verified },
  ]);
}

/* ---------- 启动 ---------- */
route();

document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && !$('#panel').hidden) setEvidencePanel(false);
  if (e.key === 'Enter' && e.target.matches('.filterbar input[type="text"]')) {
    e.preventDefault(); e.target.closest('.filterbar').querySelector('.btn')?.click();
  }
});

