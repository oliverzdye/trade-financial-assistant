"""Exercise the decision journey in Chrome against an isolated database copy.

Start the app with a temporary TFA_DB_PATH, then set TFA_TEST_URL to its URL.
This script creates and updates a decision item and its materials.
"""

import json
import os
import re
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get('TFA_TEST_URL', 'http://localhost:8002').rstrip('/')
ARTIFACTS = Path('artifacts')
ARTIFACTS.mkdir(exist_ok=True)

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True, channel='chrome')
    page = browser.new_page(viewport={'width': 1440, 'height': 1000})
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    view = page.locator('#view')

    def visit(route):
        response = page.goto(BASE + '/?journey=' + route.split('?')[0] + '#/' + route)
        if response is not None:
            assert response.ok, (route, response.status)
        expect(view).to_have_attribute('aria-busy', 'false')
        expect(view.locator(':scope > .error-box')).to_have_count(0)

    def button(name):
        return view.get_by_role('button', name=name, exact=True)

    def project_tab(name):
        step = view.locator('.project-steps').get_by_role('link', name=re.compile('^' + re.escape(name)))
        step.click()
        expect(view).to_have_attribute('aria-busy', 'false')
        expect(step).to_have_attribute('aria-current', 'step')

    visit('dashboard')
    query = page.locator('#home-query')
    query.fill('套期')
    query.press('Enter')
    topic = view.locator('a[href^="#/topics/"]').filter(has_text='套期').first
    topic.click()
    expect(page).to_have_url(re.compile(r'#/topics/[^?]+'))
    topic_path = '#' + page.url.split('#', 1)[1].split('?', 1)[0]
    view.locator('a[data-start-topic-project]').click()
    expect(page.locator('#np-title')).to_have_value(re.compile('套期'))
    title = '体验验收项目'
    page.locator('#np-title').fill(title)
    button('创建事项').click()
    expect(page).to_have_url(re.compile(r'#/projects/\d+\?tab=facts'))
    project_path = re.search(r'#/projects/\d+', page.url).group()
    pid = project_path.rsplit('/', 1)[1]

    button('＋ 添加需补充的业务资料').click()
    page.locator('#nf-key').fill('材料归属')
    page.locator('#nf-val').fill('向业务部门取得合同')
    view.locator('#af-pending').get_by_role('button', name='保存', exact=True).click()
    expect(button('补充资料')).to_be_visible()

    visit('dashboard')
    pending = view.locator('[data-pending-id]').filter(has_text='材料归属')
    expect(pending).to_have_count(1)
    pending.click()
    expect(page).to_have_url(re.compile(re.escape(project_path) + r'\?tab=facts&fact=\d+'))
    expect(page.locator('#ef-value')).to_have_value('向业务部门取得合同')
    page.locator('#ef-value').fill('材料所有权属于委托方，见合同第三条')
    page.locator('#ef-note').fill('合同第三条')
    page.locator('#ef-kind').select_option('fact')
    button('保存资料').click()
    expect(view.get_by_text('材料所有权属于委托方，见合同第三条', exact=True)).to_be_visible()

    project_tab('业务概况')
    expect(view.locator('[data-project-source]')).to_have_attribute('href', topic_path)
    button('编辑概况').click()
    page.locator('#ep-desc').fill('已编辑：集团内委托加工业务')
    button('保存概况').click()
    expect(view.get_by_text('已编辑：集团内委托加工业务', exact=True)).to_be_visible()
    expect(view.locator('[data-project-source]')).to_have_attribute('href', topic_path)

    project_tab('专业分析')
    page.locator('textarea.editor#an-accounting').fill('依据合同，货权由委托方持有。')
    button('保存会计准则应用').click()
    expect(page.locator('#an-msg-accounting')).to_contain_text('已保存')
    expect(view.locator('.project-steps [aria-current="step"]')).to_contain_text('1 个专业已记录')

    project_tab('方案比较')
    page.locator('#cmp-title').fill('购销与委托加工比较')
    page.locator('#cmp-assump').fill('以现有合同为基础，损耗率待核实')
    names = page.locator('#cmp-schemes .sc-name')
    names.nth(0).fill('购销')
    names.nth(1).fill('委托加工')
    page.locator('#cmp-schemes .sc-struct').nth(0).fill('贸易公司取得货权')
    page.locator('#cmp-schemes .sc-struct').nth(1).fill('委托方保留货权')
    impact = page.locator('#cmp-schemes details').first
    impact.locator('summary').click()
    impact.locator('input').first.fill('保留存货价值和价格波动风险')
    button('保存比较').click()
    expect(view.get_by_role('heading', name=re.compile('购销与委托加工比较'))).to_be_visible()
    expect(view.get_by_text('委托方保留货权', exact=True)).to_be_visible()
    expect(view.locator('.cmp-wrap')).to_contain_text('保留存货价值和价格波动风险')

    project_tab('决策材料')
    page.locator('#project-report-kind').select_option('memo')
    page.locator('#project-report-generate').click()
    expect(page).to_have_url(re.compile(r'#/reports/\d+$'))
    report_path = page.url.split('#', 1)[1]
    rid = report_path.rsplit('/', 1)[1]
    report_status = page.locator('#rp-status')
    expect(report_status).to_have_value('draft')
    expect(view.locator(f'a[href="{project_path}?tab=reports"]').first).to_be_visible()

    report_status.select_option('pending_review')
    button('保存文稿阶段').click()
    expect(view.get_by_text('审阅中', exact=True).first).to_be_visible()
    visit('dashboard')
    view.locator(f'a[href="#{report_path}"]').filter(has_text='继续审阅').click()
    expect(report_status).to_have_value('pending_review')

    report_status.select_option('reviewed')
    button('保存文稿阶段').click()
    expect(report_status).to_have_value('reviewed')
    expect(view.get_by_text('已审阅', exact=True).first).to_be_visible()
    button('编辑内容').click()
    updated = '# 修改后的研究报告\n\n本版本根据已获合同重新核对。'
    page.locator('#re-content').fill(updated)
    button('保存内容').click()
    expect(page.locator('#rp-content')).to_contain_text('修改后的研究报告')
    expect(report_status).to_have_value('draft')
    expect(page.locator('#report-feedback')).to_contain_text('正文已保存')
    response = page.request.get(BASE + f'/api/reports/{rid}')
    assert response.ok and response.json()['review_status'] == 'draft', response.status
    with page.expect_download() as download:
        view.locator('a[download]').click()
    assert download.value.suggested_filename == f'report-{rid}-v1.md'
    assert download.value.path().read_text(encoding='utf-8') == updated

    visit('dashboard')
    expect(view.locator('[data-pending-id]').filter(has_text='材料归属')).to_have_count(0)
    expect(view.get_by_role('link', name=re.compile(title)).first).to_be_visible()

    routes = ['dashboard', 'topics', 'regulations', 'cases', 'projects', 'reports',
              'knowledge', 'ingest', f'projects/{pid}?tab=compare', report_path.lstrip('/')]
    for route in routes:
        visit(route)
        name = route.split('?')[0].replace('/', '-')
        page.screenshot(path=ARTIFACTS / f'{name}-verified.png', full_page=True)

    page.set_viewport_size({'width': 390, 'height': 844})
    mobile_routes = ['dashboard', 'topics', 'regulations', 'projects',
                     f'projects/{pid}?tab=compare', report_path.lstrip('/'), 'ingest']
    for route in mobile_routes:
        visit(route)
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), route
    page.screenshot(path=ARTIFACTS / 'mobile.png', full_page=True)
    assert not errors, errors
    print(json.dumps({'desktop_routes': len(routes), 'mobile_routes': len(mobile_routes),
                      'journey': 'search → topic → decision item → facts → analysis → compare → review → export',
                      'report_review_reset': 'passed', 'page_errors': errors}, ensure_ascii=False))
    browser.close()
