"""Browser interaction contract. API fixtures exist only in this browser; no model cost or DB writes.
Run against the local running app. A separate real-model smoke test verifies provider connectivity.
"""
import json,os
from pathlib import Path
from urllib.parse import quote
from playwright.sync_api import sync_playwright
base=os.environ.get('TFA_TEST_URL','http://localhost:8001')
Path('artifacts').mkdir(exist_ok=True)
with sync_playwright() as p:
 browser=p.chromium.launch(headless=True,channel='chrome');page=browser.new_page(viewport={'width':1440,'height':1000})
 calls=[];errors=[];failed_once=False
 page.on('pageerror',lambda e:errors.append(str(e)))
 def ai_metadata(route):
  response=route.fetch()
  route.fulfill(response=response, json={**response.json(), 'ai_enabled':True})
 page.route('**/api/meta',ai_metadata)
 def ai_response(route):
  global failed_once
  payload=route.request.post_data_json;calls.append(payload)
  if payload.get('question')=='验证失败重试' and not failed_once:
   failed_once=True;route.fulfill(json={'ok':False,'error':'模型连接超时'});return
  route.fulfill(json={'ok':True,'content':'### 研究结果\n来源支持：[S1]控制权需要结合履约事实。\n<script>window.badAI=true</script>',
    'engine_note':'仅用于浏览器交互断言，不写入研究数据库。','cached':False,
    'citations':[{'id':'S1','title':'本次原文','url':'https://kjs.mof.gov.cn/','href':'#/regulations/ingest-182'}]})
 page.route('**/api/ai/assist',ai_response)
 def visit(route):
  page.goto(base+'/?ai_test='+quote(route,safe='')+'#/'+route);page.wait_for_load_state('networkidle')
  assert not page.locator('#view > .error-box').count(),route
 visit('topics/REAL-A-accounting')
 assert page.locator('#research-ai').is_visible();assert not calls
 page.locator('#ai-task').select_option('missing_facts');page.locator('#ai-question').fill('控制权如何判断？');assert not calls
 page.evaluate("document.querySelector('#ai-run').click();document.querySelector('#ai-run').click()")
 page.locator('.ai-prose').wait_for();assert len(calls)==1,calls
 assert calls[0]['question']=='控制权如何判断？'
 assert not page.evaluate('Boolean(window.badAI)');assert page.locator('.ai-sources a').count()==2
 page.locator('#ai-run').click();assert len(calls)==1,'same result should be reused in browser'
 page.locator('#ai-question').fill('验证失败重试');assert len(calls)==1
 page.locator('#ai-run').click();page.locator('#ai-out .error-box').wait_for();assert len(calls)==2
 assert page.locator('#ai-run').is_enabled()
 page.locator('#ai-run').click();page.locator('.ai-prose').wait_for();assert len(calls)==3
 visit('cases/official-fx-case');assert page.locator('#research-ai').is_visible();assert len(calls)==3
 page.locator('#ai-run').click();page.locator('.ai-prose').wait_for();assert calls[-1]['context_type']=='case'
 visit('projects');assert not page.locator('#panel-toggle').is_visible();assert page.locator('#panel-ai').text_content()=='';assert not page.locator('#research-ai').count()
 # A project response fixture exercises the UI without adding a sample project to the user's DB.
 project={'id':999,'title':'隔离的浏览器测试','business':'A','description':'仅测试交互','status':'研究中','facts_by':{'fact':[],'assumption':[],'pending':[]},'facts':[],'analyses':{},'comparisons':[],'reports':[]}
 page.route('**/api/projects/999',lambda route:route.fulfill(json=project))
 visit('projects/999?tab=analysis');assert page.locator('#research-ai').is_visible();assert len(calls)==4
 page.locator('#ai-run').click();page.locator('.ai-prose').wait_for();assert calls[-1]['context_type']=='project'
 assert page.locator('textarea.editor').count()==4
 page.set_viewport_size({'width':390,'height':844})
 visit('topics/REAL-A-accounting');assert page.locator('#ai-run').is_visible()
 assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
 assert len(calls)==5 and not errors,(calls,errors)
 page.screenshot(path='artifacts/ai-research-mobile.png',full_page=True)
 print(json.dumps({'explicit_requests':len(calls),'automatic_requests':0,'duplicate_click_requests':1,'project_writes':0,'errors':errors}))
 browser.close()
