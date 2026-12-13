"""Read-only real-data and browser checks against a running local app."""

import json
import os
import re
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get('TFA_TEST_URL', 'http://localhost:8001').rstrip('/')
ARTIFACTS = Path('artifacts')
ARTIFACTS.mkdir(exist_ok=True)

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True, channel='chrome')
    page = browser.new_page(viewport={'width': 1440, 'height': 1000})
    errors = []
    asset_errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('response', lambda response: asset_errors.append((response.url, response.status))
            if response.status >= 400 and response.url.startswith((BASE + '/css/', BASE + '/js/')) else None)
    view = page.locator('#view')

    def get(path):
        response = page.request.get(BASE + '/api/' + path)
        assert response.ok, (path, response.status)
        return response.json()

    def visit(route):
        response = page.goto(BASE + '/?real=' + route.split('?')[0] + '#/' + route)
        if response is not None:
            assert response.ok, (route, response.status)
        expect(view).to_have_attribute('aria-busy', 'false')
        expect(view.locator('.error-box')).to_have_count(0)
        assert '演示数据' not in view.inner_text(), route

    def home_search(query):
        visit('dashboard')
        search = page.locator('#home-query')
        search.fill(query)
        search.press('Enter')
        expect(page).to_have_url(re.compile(r'#/topics\?'))
        expect(page.locator('#t-q')).to_have_value(query)

    topics = get('topics')['items']
    cases = get('cases')['items']
    assert len(topics) == 12 and all(topic['demo'] == 0 for topic in topics)
    assert len(cases) >= 4
    assert all(case['verified'] == 'captured' and case['source_url'].startswith(
        ('https://static.cninfo.com.cn/', 'https://www.safe.gov.cn/')) for case in cases)
    assert get('projects')['total'] == 0 and get('reports')['total'] == 0
    for topic in topics:
        detail = get('topics/' + topic['id'])
        assert detail['rules'] and all(rule['verified'] == 'captured' for rule in detail['rules'])
    for field in ['accounting', 'tax', 'treasury', 'sasac']:
        assert get('regulations?field=' + field)['total'] > 0, field

    topic_route = 'topics/' + topics[0]['id']
    policy = get('regulations')['items'][0]
    policy_route = 'regulations/' + policy['id']
    case_route = 'cases/' + cases[0]['id']
    routes = ['dashboard', 'topics', topic_route, 'regulations', policy_route, 'cases', case_route,
              'knowledge', 'projects', 'projects/new', 'reports', 'ingest']
    for route in routes:
        visit(route)
        if route == topic_route:
            expect(view.locator('a[data-start-topic-project]')).to_be_visible()
            view.locator('[data-topic-section="evidence"]').click()
            expect(page).to_have_url(re.compile(r'#/topics/[^?]+\?.*section=evidence'))
            expect(view.locator('a[data-start-topic-project]')).to_be_visible()
            expect(view.locator('a[href^="#/regulations/"]').first).to_be_visible()
            page.screenshot(path=ARTIFACTS / 'real-topic.png', full_page=True)
        if route == case_route:
            expect(view.locator('a[target="_blank"]').first).to_be_visible()
            page.screenshot(path=ARTIFACTS / 'real-case.png', full_page=True)
        if route == 'knowledge':
            assert view.locator('#k-body details').count() == get('knowledge')['total']
        if route == 'dashboard':
            page.screenshot(path=ARTIFACTS / 'real-home.png', full_page=True)

    home_search(policy['title'])
    expect(view.locator(f'a[href^="#/{policy_route}"]').first).to_be_visible()
    case_query = cases[0]['title'].split('|')[0]
    home_search(case_query)
    view.locator(f'a[href^="#/{case_route}"]').first.click()
    view.get_by_role('link', name=re.compile('返回研究结果')).click()
    expect(page.locator('#t-q')).to_have_value(case_query)

    visit('ingest')
    pending_documents = get('ingest/documents?status=new')['items']
    if pending_documents:
        first_document = view.locator('#ing-queue [data-ing-doc]').first
        expect(first_document).to_be_visible()
        first_document.click()
        expect(view.locator('#ing-preview')).not_to_have_attribute('aria-busy', 'true')
        expect(view.locator('#ing-preview .ingest-excerpt')).to_be_visible()
        view.locator('#ing-filter').fill('不存在的核验检索词')
        expect(view.locator('#ing-queue [data-ing-doc]')).to_have_count(0)
        view.locator('[data-ing-reset]').click()
        expect(first_document).to_be_visible()
    for tab in ['sources', 'jobs']:
        view.locator(f'.ingest-tabs a[href="#/ingest?tab={tab}"]').click()
        expect(page).to_have_url(re.compile(rf'#/ingest\?tab={tab}$'))
        expect(view.locator('.ingest-operation').first).to_be_visible()

    page.set_viewport_size({'width': 390, 'height': 844})
    mobile_routes = ['dashboard', 'topics', topic_route, 'regulations', policy_route, 'cases',
                     case_route, 'knowledge', 'projects', 'projects/new', 'reports', 'ingest']
    for route in mobile_routes:
        visit(route)
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), route
    assert not errors and not asset_errors, (errors, asset_errors)
    print(json.dumps({'real_topics': len(topics), 'real_cases': len(cases),
                      'desktop_routes': len(routes), 'mobile_routes': len(mobile_routes),
                      'cross_search': ['policies', 'cases'], 'errors': errors}, ensure_ascii=False))
    browser.close()
