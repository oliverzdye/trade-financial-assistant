/* ---------- 资料收件箱与采集 ---------- */
const INGEST_TABS = { inbox: '审核收件箱', sources: '采集来源', jobs: '采集任务' };
const INGEST_KINDS = { gov: '官方原文', firm: '机构解读', disclosure: '公开披露', journal: '期刊资料' };
const INGEST_STATUSES = { new: '待审核', approved: '已入库', rejected: '未收录' };
const INGEST_JOB_STATUSES = { pending: '等待运行', running: '采集中', done: '已完成',
  done_with_errors: '部分完成', failed: '失败', stopped: '已停止' };
const ingestActiveJob = job => ['pending', 'running'].includes(job.status);
const ingestLink = (tab, extra = {}) => '#/ingest?' + new URLSearchParams({ tab, ...extra });
const ingestAlive = state => state.page.isConnected && state.hash === location.hash;
const ingestFind = (state, selector) => $(selector, state.page);
const ingestDate = value => value ? value.replace('T', ' ').slice(0, 16) : '';
const ingestKind = kind => INGEST_KINDS[kind] || '其他资料';
const ingestStatusOptions = options => Object.entries(options).map(([key, label]) =>
  `<option value="${esc(key)}">${esc(label)}</option>`).join('');
const ingestOriginal = url => /^https?:\/\//i.test(url || '')
  ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">打开来源 ↗</a>` : '';
const ingestEmpty = (heading, body, action = '') =>
  `<div class="ingest-empty"><strong>${heading}</strong><p>${body}</p>${action}</div>`;

async function renderIngest(params = parseHash().params) {
  const tab = Object.hasOwn(INGEST_TABS, params.get('tab')) ? params.get('tab') : 'inbox';
  const description = {
    inbox: '核对公开资料的正文与出处，再决定是否收录。',
    sources: '按需采集白名单来源，新提取的资料会进入收件箱。',
    jobs: '查看手动采集的进度、结果和失败原因。'
  };
  viewEl().innerHTML = `
    <section class="ingest-page">
      <header class="ingest-heading"><h2>资料导入与来源</h2><p>${description[tab]}</p></header>
      <nav class="tabs ingest-tabs" aria-label="资料管理">
        ${Object.entries(INGEST_TABS).map(([id, label]) => `<a href="${ingestLink(id)}"
          ${id === tab ? 'class="active" aria-current="page"' : ''}>${label}</a>`).join('')}
      </nav>
      ${tab === 'inbox' ? `
        <section class="card ingest-import">
          <h3>导入公开链接</h3>
          <form id="ing-import">
            <label>资料链接<input type="url" id="ing-url" placeholder="https://…" required></label>
            <label>文件类型<select id="ing-kind"><option value="web">网页 / 文章</option><option value="pdf">PDF</option></select></label>
            <button class="btn">提取正文</button>
          </form>
          <div id="ing-import-status" role="status" class="ingest-feedback"></div>
        </section>
        <div id="ing-review-status" role="status" class="ingest-feedback"></div>
        <div class="ingest-review">
          <section class="card ingest-list">
            <h3>收件箱 <span id="ing-count"></span></h3>
            <div class="ingest-filters">
              <select aria-label="审核状态" id="ing-status">${ingestStatusOptions(INGEST_STATUSES)}</select>
              <select aria-label="来源类型" id="ing-filter-kind"><option value="">全部来源类型</option>${ingestStatusOptions(INGEST_KINDS)}</select>
              <input type="search" id="ing-filter" aria-label="筛选收件箱" placeholder="筛选标题、文号或机构">
            </div>
            <div id="ing-queue" class="ingest-queue"></div>
          </section>
          <article id="ing-preview" class="card ingest-preview" tabindex="-1" aria-label="资料预览"></article>
        </div>` : `
        <div class="ingest-toolbar">
          <h3>${INGEST_TABS[tab]}</h3>
          ${tab === 'jobs' ? `<a class="btn sub" href="${ingestLink('sources')}">查找采集来源</a>`
            : `<label><span>来源状态</span><select id="ing-source-status"><option value="">全部状态</option>
                <option value="enabled">已启用</option><option value="disabled">已停用</option></select></label>`}
          <button class="btn sub" data-ing-refresh>刷新</button>
        </div>
        <div id="ing-operation-status" role="status" class="ingest-feedback"></div>
        <div id="ing-${tab === 'sources' ? 'src' : 'jobs'}" class="card ingest-operations"><div class="loading">加载中…</div></div>
        ${tab === 'sources' ? '<details class="card"><summary>数据来源核验</summary><div id="prov-card"></div></details>' : ''}`}
    </section>`;
  const state = { page: $('.ingest-page', viewEl()), tab, hash: location.hash, docs: [],
    queueRequest: 0, previewRequest: 0, opsRequest: 0, jobId: Number(params.get('job')),
    sourceFilter: '', selected: null };
  state.page.addEventListener('click', event => ingestClick(state, event));
  if (tab === 'inbox') {
    ingestFind(state, '#ing-import').addEventListener('submit', event => ingestImport(state, event));
    ingestFind(state, '#ing-status').addEventListener('change', () => loadIngestQueue(state));
    ingestFind(state, '#ing-filter-kind').addEventListener('change', () => renderIngestQueue(state));
    ingestFind(state, '#ing-filter').addEventListener('input', () => renderIngestQueue(state));
    await loadIngestQueue(state);
  } else {
    ingestFind(state, '#ing-source-status')?.addEventListener('change', event => {
      state.sourceFilter = event.target.value;
      if (state.sources) renderIngestOperations(state);
    });
    ingestFind(state, '#prov-card')?.closest('details').addEventListener('toggle', event => {
      if (event.target.open && !event.target.dataset.loaded) {
        loadIngestProvenance(state, event.target);
      }
    });
    await loadIngestOperations(state);
  }
}

async function loadIngestProvenance(state, details) {
  const box = ingestFind(state, '#prov-card');
  details.dataset.loaded = 'true';
  box.innerHTML = '<div class="loading">读取来源记录…</div>';
  try {
    const data = await api('/data/provenance');
    if (!ingestAlive(state)) return;
    box.innerHTML = `<div class="ingest-metrics"><div><strong>${data.counts.docs_with_body}</strong><span>有正文的采集资料</span></div>
      <div><strong>${data.counts.ingest_approved}</strong><span>已入库资料</span></div>
      <div><strong>${data.snapshots.non_empty}</strong><span>已保留的原文快照</span></div></div>
      ${data.samples.regulations.length ? `<p>核对已入库资料</p><ul>${data.samples.regulations.slice(0, 3).map(item =>
        `<li><a href="#/regulations/${encodeURIComponent(item.id)}">${esc(item.title)}</a> ${ingestOriginal(item.source_url)}</li>`).join('')}</ul>` : ''}`;
  } catch (error) {
    if (!ingestAlive(state)) return;
    delete details.dataset.loaded;
    box.innerHTML = `<div class="error-box">${esc(error.message)} <button class="btn sub" data-ing-provenance>重试</button></div>`;
  }
}

function ingestFeedback(state, selector, message, error = false) {
  if (!ingestAlive(state)) return;
  const element = ingestFind(state, selector);
  element.textContent = message;
  element.classList.toggle('ingest-error', error);
  return element;
}

async function loadIngestQueue(state, preferredId, focus = false) {
  const request = ++state.queueRequest;
  const box = ingestFind(state, '#ing-queue');
  const status = ingestFind(state, '#ing-status').value;
  const preview = ingestFind(state, '#ing-preview');
  state.loadedStatus = null;
  box.setAttribute('aria-busy', 'true');
  box.innerHTML = '<div class="loading">读取资料…</div>';
  preview.hidden = true;
  state.previewRequest++;
  try {
    const { items } = await api('/ingest/documents?' + new URLSearchParams({ status }));
    if (!ingestAlive(state) || request !== state.queueRequest) return;
    state.docs = items;
    if (preferredId && !items.some(item => item.id === preferredId)) {
      const other = status === 'new' ? ['approved', 'rejected'] : ['new'];
      for (const candidate of other) {
        const result = await api('/ingest/documents?' + new URLSearchParams({ status: candidate }));
        if (!ingestAlive(state) || request !== state.queueRequest) return;
        if (result.items.some(item => item.id === preferredId)) {
          state.docs = result.items;
          ingestFind(state, '#ing-status').value = candidate;
          break;
        }
      }
    }
    state.loadedStatus = ingestFind(state, '#ing-status').value;
    renderIngestQueue(state, preferredId, focus);
  } catch (error) {
    if (!ingestAlive(state) || request !== state.queueRequest) return;
    state.docs = [];
    state.selected = null;
    state.previewRequest++;
    ingestFind(state, '#ing-count').textContent = '';
    ingestFind(state, '#ing-preview').innerHTML = '';
    box.innerHTML = `<div class="error-box">${esc(error.message)} <button class="btn sub" data-ing-queue>重试</button></div>`;
  } finally {
    if (request === state.queueRequest) box.removeAttribute('aria-busy');
  }
}

function renderIngestQueue(state, preferredId, focus = false) {
  const box = ingestFind(state, '#ing-queue');
  const q = ingestFind(state, '#ing-filter').value.trim().toLowerCase();
  const kind = ingestFind(state, '#ing-filter-kind').value;
  const status = ingestFind(state, '#ing-status').value;
  if (status !== state.loadedStatus) return;
  const items = state.docs.filter(doc => (!kind || doc.source_kind === kind) && (!q ||
    [doc.title, doc.doc_no, doc.issuer, doc.author].some(value => (value || '').toLowerCase().includes(q))));
  ingestFind(state, '#ing-count').textContent = `${items.length}${q || kind ? ' / ' + state.docs.length : ''} 份`;
  box.innerHTML = items.length ? items.map(doc => `
    <button class="ingest-document" type="button" data-ing-doc="${doc.id}" aria-pressed="false">
      <strong>${esc(doc.title || '未命名资料')}</strong>
      <span>${esc([ingestKind(doc.source_kind), doc.issuer || doc.author, doc.publish_date || doc.file_date].filter(Boolean).join(' · '))}</span>
    </button>`).join('') : q || kind
    ? ingestEmpty('没有匹配资料', '调整关键词或来源类型可扩大范围。', '<button class="btn sub" data-ing-reset>清除筛选</button>')
    : ingestEmpty(`暂无${INGEST_STATUSES[status]}资料`, status === 'new' ? '导入公开链接或从来源采集。' : '审核后的资料将在这里保留。',
      status === 'new' ? `<a class="btn sub" href="${ingestLink('sources')}">浏览采集来源</a>` : '');
  const selected = items.find(doc => doc.id === (preferredId || state.selected?.id)) || items[0];
  selectIngestDocument(state, selected, { focus });
}

async function selectIngestDocument(state, doc, { focus = false, retry = false } = {}) {
  const box = ingestFind(state, '#ing-preview');
  const alreadyVisible = !box.hidden && doc && state.selected?.id === doc.id;
  state.selected = doc;
  $$('[data-ing-doc]', state.page).forEach(button =>
    button.setAttribute('aria-pressed', String(Number(button.dataset.ingDoc) === doc?.id)));
  box.hidden = !doc;
  if (doc && (!alreadyVisible || retry)) {
    box.innerHTML = `<h3>${esc(doc.title || '未命名资料')}</h3><div class="loading">读取正文…</div>`;
  }
  if (doc && focus) box.focus({ preventScroll: !matchMedia('(max-width: 760px)').matches });
  if (alreadyVisible && !retry) return;
  const request = ++state.previewRequest;
  if (!doc) return;
  const destination = doc.source_kind === 'gov' ? '政策法规库' : '专业资料';
  const metadata = [
    ['发布机构 / 作者', doc.issuer || doc.author], ['文号', doc.doc_no],
    ['发布日期', doc.publish_date || doc.file_date], ['生效日期', doc.effective_date], ['原文页码', doc.pages]
  ].filter(([, value]) => value);
  let preview;
  try {
    preview = await api(`/ingest/documents/${doc.id}`);
  } catch (error) {
    if (!ingestAlive(state) || request !== state.previewRequest) return;
    box.innerHTML = `<h3>${esc(doc.title || '未命名资料')}</h3>
      <div class="error-box">${esc(error.message)} <button class="btn sub" data-ing-preview>重试预览</button></div>`;
    return;
  }
  if (!ingestAlive(state) || request !== state.previewRequest) return;
  const publishedLink = doc.source_kind === 'gov' ? `#/regulations/ingest-${doc.id}`
    : '#/knowledge?q=' + encodeURIComponent(doc.title || '未命名');
  box.innerHTML = `
    <div class="ingest-preview-meta"><span class="badge b-info">${esc(ingestKind(doc.source_kind))}</span>
      <span>第 ${doc.version} 版 · ${esc(INGEST_STATUSES[doc.status] || doc.status)}</span></div>
    <h3>${esc(doc.title || '未命名资料')}</h3>
    ${metadata.length ? `<dl>${metadata.map(([label, value]) => `<div><dt>${label}</dt><dd>${esc(value)}</dd></div>`).join('')}</dl>` : ''}
    <div class="ingest-preview-meta">${ingestOriginal(doc.url)}<span>正文 ${(doc.body_length || 0).toLocaleString()} 字符</span></div>
    ${doc.parse_warnings?.length ? `<p class="note">${esc(doc.parse_warnings.join('；'))}</p>` : ''}
    <div class="ingest-excerpt report-md" role="region" aria-label="提取正文" tabindex="0">${md(preview.excerpt || '这份资料没有提取到正文。')}</div>
    ${preview.truncated ? '<p class="ingest-muted">预览展示前 6,000 字符，可打开来源查看全文。</p>' : ''}
    <div class="ingest-preview-actions">
      ${doc.status === 'approved' ? `<a class="btn" href="${esc(publishedLink)}">在${destination}查看</a>` : `
        <span>收录至${destination}</span>
        <button class="btn" data-ing-review="approve" ${preview.excerpt.trim() ? '' : 'disabled'}>加入研究库</button>
        ${doc.status === 'new' ? '<button class="btn sub" data-ing-review="reject">不收录</button>' : ''}`}
    </div>`;
}

async function ingestImport(state, event) {
  event.preventDefault();
  const button = $('button', event.target);
  const input = ingestFind(state, '#ing-url');
  button.disabled = true;
  ingestFeedback(state, '#ing-import-status', '正在从来源提取正文…');
  try {
    const result = await api('/ingest/import', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url: input.value.trim(), kind: ingestFind(state, '#ing-kind').value }) });
    if (!ingestAlive(state)) return;
    input.value = '';
    ingestFind(state, '#ing-status').value = 'new';
    ingestFind(state, '#ing-filter').value = '';
    ingestFind(state, '#ing-filter-kind').value = '';
    ingestFeedback(state, '#ing-import-status', result.skipped ? '已有相同资料。' : '正文已提取，可预览并审核。');
    await loadIngestQueue(state, result.doc_id, true);
  } catch (error) {
    ingestFeedback(state, '#ing-import-status', '提取失败：' + error.message, true);
  } finally {
    button.disabled = false;
  }
}

async function ingestReview(state, action) {
  if (state.reviewing || !state.selected) return;
  const doc = state.selected;
  const buttons = $$('[data-ing-review]', state.page).filter(button => !button.disabled);
  buttons.forEach(button => { button.disabled = true; });
  state.reviewing = true;
  try {
    await api(`/ingest/documents/${doc.id}/review`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action }) });
    if (!ingestAlive(state)) return;
    const message = ingestFeedback(state, '#ing-review-status', `《${doc.title || '未命名资料'}》${action === 'approve' ? '已加入研究库。' : '已标记为不收录。'}`);
    if (action === 'approve') {
      const link = document.createElement('a');
      link.href = doc.source_kind === 'gov' ? `#/regulations/ingest-${doc.id}` : '#/knowledge?q=' + encodeURIComponent(doc.title || '未命名');
      link.textContent = '查看已收录资料 →';
      message.append(' ', link);
    }
    await loadIngestQueue(state, undefined, state.selected?.id === doc.id);
  } catch (error) {
    ingestFeedback(state, '#ing-review-status', '审核失败：' + error.message, true);
  } finally {
    state.reviewing = false;
    buttons.forEach(button => { button.disabled = false; });
  }
}

async function loadIngestOperations(state) {
  clearTimeout(state.timer);
  const request = ++state.opsRequest;
  const box = ingestFind(state, state.tab === 'sources' ? '#ing-src' : '#ing-jobs');
  try {
    const [sources, jobs] = await Promise.all([api('/ingest/sources'), api('/ingest/jobs')]);
    if (!ingestAlive(state) || request !== state.opsRequest) return;
    state.sources = sources.items;
    state.jobs = jobs.items;
    renderIngestOperations(state);
    if (state.jobs.some(ingestActiveJob)) {
      state.timer = setTimeout(() => { if (ingestAlive(state)) loadIngestOperations(state); }, 2600);
    }
  } catch (error) {
    if (!ingestAlive(state) || request !== state.opsRequest) return;
    box.innerHTML = `<div class="error-box">${esc(error.message)} <button class="btn sub" data-ing-refresh>重试</button></div>`;
  }
}

function renderIngestOperations(state) {
  const sources = state.sources || [];
  const box = ingestFind(state, state.tab === 'sources' ? '#ing-src' : '#ing-jobs');
  const opened = new Set($$('details[open]', box).map(node => node.dataset.ingDetails));
  const focus = document.activeElement?.dataset;
  if (state.tab === 'sources') {
    const items = sources.filter(source => !state.sourceFilter || Boolean(source.enabled) === (state.sourceFilter === 'enabled'));
    box.innerHTML = items.length ? items.map(source => {
      const job = state.jobs.find(job => job.source_id === source.id && ingestActiveJob(job));
      const status = source.last_status ? (INGEST_JOB_STATUSES[source.last_status] || source.last_status) : '尚未采集';
      return `<article class="ingest-operation">
        <div><strong>${esc(source.name)}</strong>
          <p>${esc([ingestKind(source.kind), source.domain, ingestDate(source.last_run)].filter(Boolean).join(' · '))}</p>
          ${source.fail_reason ? ingestFailure('查看最近失败原因', source.fail_reason, 'source-' + source.id, opened) : ''}</div>
        <div class="ingest-operation-actions">
          <span class="badge ${source.enabled ? 'b-verified' : 'b-info'}">${source.enabled ? '已启用' : '已停用'}</span>
          <span class="ingest-muted">${esc(job ? '采集中' : status)}</span>
          ${job ? `<a class="btn sub" href="${ingestLink('jobs', { job: job.id })}">查看进度</a>` : `
            <button class="btn sub" data-ing-run="${source.id}" ${source.enabled ? '' : 'disabled'}>运行采集</button>`}
          <button class="btn sub" data-ing-toggle="${source.id}">${source.enabled ? '停用' : '启用'}</button>
        </div></article>`;
    }).join('') : ingestEmpty('没有匹配来源', '切换来源状态可查看其他来源。');
  } else {
    box.innerHTML = state.jobs.length ? state.jobs.map(job => {
      const source = sources.find(source => source.id === job.source_id);
      const active = ingestActiveJob(job);
      const progress = Math.min(100, Math.max(0, Number(job.progress) || 0));
      const tone = ['failed', 'done_with_errors'].includes(job.status) ? 'b-pending' : active ? 'b-blue' : 'b-info';
      return `<article class="ingest-operation${job.id === state.jobId ? ' ingest-operation-current' : ''}">
        <div><strong>${esc(source?.name || `来源 ${job.source_id}`)}</strong>
          <p>${esc(ingestDate(job.created_at))} · 新增 ${job.success || 0} 份 · 失败 ${job.failed || 0} 条</p>
          ${active ? `<div class="ingest-progress"><progress aria-label="采集进度" max="100" value="${progress}"></progress><span>${progress}%</span></div>` : ''}
          ${job.fail_reason ? ingestFailure('查看失败原因', job.fail_reason, 'job-' + job.id, opened) : ''}</div>
        <div class="ingest-operation-actions">
          <span class="badge ${tone}">${esc(INGEST_JOB_STATUSES[job.status] || job.status)}</span>
          ${job.success > 0 ? `<a class="btn sub" href="${ingestLink('inbox')}">查看收件箱</a>` : ''}
          ${active ? `<button class="btn sub" data-ing-stop="${job.id}">停止采集</button>`
            : source?.enabled && ['failed', 'done_with_errors', 'stopped'].includes(job.status)
              ? `<button class="btn sub" data-ing-run="${source.id}">重新采集</button>` : ''}
        </div></article>`;
    }).join('') : ingestEmpty('暂无采集任务', '从启用的来源启动采集后，可以在这里查看进度。',
      `<a class="btn sub" href="${ingestLink('sources')}">浏览采集来源</a>`);
  }
  for (const key of ['ingRun', 'ingToggle', 'ingStop']) {
    if (focus?.[key]) {
      $$('button', box).find(button => button.dataset[key] === focus[key])?.focus({ preventScroll: true });
      break;
    }
  }
}

function ingestFailure(label, reason, key, formerlyOpen) {
  return `<details data-ing-details="${key}" ${formerlyOpen.has(key) ? 'open' : ''}>
    <summary>${label}</summary><div>${esc(reason)}</div></details>`;
}

async function ingestOperation(state, button, path, options, success) {
  if (state.operating) return;
  state.operating = true;
  clearTimeout(state.timer);
  state.opsRequest++;
  button.disabled = true;
  ingestFeedback(state, '#ing-operation-status', '正在提交…');
  try {
    const result = await api(path, options);
    if (!ingestAlive(state)) return;
    await success(result);
  } catch (error) {
    ingestFeedback(state, '#ing-operation-status', '操作失败：' + error.message, true);
    if (ingestAlive(state)) await loadIngestOperations(state);
  } finally {
    state.operating = false;
    button.disabled = false;
  }
}

function ingestClick(state, event) {
  const button = event.target.closest('button');
  if (!button || button.disabled) return;
  const data = button.dataset;
  if (data.ingDoc) selectIngestDocument(state, state.docs.find(item => item.id === Number(data.ingDoc)), { focus: true });
  else if (data.ingPreview !== undefined) selectIngestDocument(state, state.selected, { focus: true, retry: true });
  else if (data.ingReview) ingestReview(state, data.ingReview);
  else if (data.ingQueue !== undefined) loadIngestQueue(state);
  else if (data.ingReset !== undefined) {
    ingestFind(state, '#ing-filter').value = '';
    ingestFind(state, '#ing-filter-kind').value = '';
    renderIngestQueue(state);
  } else if (data.ingProvenance !== undefined) loadIngestProvenance(state, button.closest('details'));
  else if (data.ingRefresh !== undefined && !state.operating) loadIngestOperations(state);
  else if (data.ingRun) {
    ingestOperation(state, button, `/ingest/sources/${data.ingRun}/run`, { method: 'POST' }, async result => {
      const target = ingestLink('jobs', { job: result.job_id });
      if (location.hash !== target) location.hash = target;
      else {
        ingestFeedback(state, '#ing-operation-status', '任务已提交。');
        await loadIngestOperations(state);
      }
    });
  } else if (data.ingStop) {
    ingestOperation(state, button, `/ingest/jobs/${data.ingStop}/stop`, { method: 'POST' }, async result => {
      ingestFeedback(state, '#ing-operation-status', result.already_finished ? '任务已结束。' : '任务已停止。');
      await loadIngestOperations(state);
    });
  } else if (data.ingToggle) {
    const source = state.sources.find(item => item.id === Number(data.ingToggle));
    ingestOperation(state, button, `/ingest/sources/${source.id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enabled: !source.enabled }) }, async () => {
      ingestFeedback(state, '#ing-operation-status', source.enabled ? '来源已停用。' : '来源已启用。');
      await loadIngestOperations(state);
    });
  }
}
