import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch, sentinel
from app import config,database as db
from app.agents import context,orchestrator

class FakeClient:
 def __init__(self):self.calls=[]
 def chat(self,messages,**kwargs):self.calls.append((messages,kwargs));return '来源支持：[S1]。研究判断：结合交易事实分析。'

class AIResearchTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old=db._CONN;db._CONN=None
  self.cfg=patch.object(config,'DB_PATH',self.tmp.name+'/test.db');self.cfg.start();db.init_db()
  orchestrator._CACHE.clear()
  db.upsert_regulation({'id':'rule','title':'收入确认规定','verified':'captured','source_type':'采集','source_url':'https://kjs.mof.gov.cn/rule','clauses':['条文内容：主要责任人应根据控制权判断收入。'*100]})
  db.upsert_topic({'id':'topic','business':'A','field':'accounting','title':'收入研究','content':{},'demo':0});db.link_topic_rule('topic','rule','basis');db.get_conn().commit()
 def tearDown(self):
  db.get_conn().close();db._CONN=self.old;self.cfg.stop();self.tmp.cleanup()
 def test_different_question_does_not_reuse_answer(self):
  client=FakeClient();a=orchestrator.ResearchAgent(client)
  a.run('extract_elements','topic','topic','总额法？');a.run('extract_elements','topic','topic','净额法？')
  self.assertEqual(len(client.calls),2)
  self.assertTrue(a.run('extract_elements','topic','topic','净额法？')['cached']);self.assertEqual(len(client.calls),2)
 def test_topic_has_actual_source_body_with_citations(self):
  client=FakeClient();r=orchestrator.ResearchAgent(client).run('extract_elements','topic','topic')
  self.assertIn('控制权',str(client.calls));self.assertTrue(any(isinstance(x,dict) and x.get('url') for x in r['citations']))
 def test_source_and_question_input_is_bounded(self):
  client=FakeClient();orchestrator.ResearchAgent(client).run('extract_elements','topic','topic','控制权')
  text=json.dumps(client.calls[0][0],ensure_ascii=False)
  self.assertLess(len(text),6000);self.assertLessEqual(client.calls[0][1]['max_tokens'],600)
 def test_case_context_is_supported(self):
  db.upsert_case({'id':'case','title':'真实案例','structure':'净额法业务实际披露','source_url':'https://static.cninfo.com.cn/a.pdf','verified':'captured'});db.get_conn().commit()
  client=FakeClient();orchestrator.ResearchAgent(client).run('relate_cases','case','case')
  self.assertIn('净额法业务实际披露',str(client.calls))
 def test_missing_facts_includes_known_facts(self):
  ctx={'kind':'project','project':{'id':1,'title':'Project','description':'业务背景','business':'A','facts_by':{'fact':[{'key':'货权','value':'属于委托方'}],'assumption':[],'pending':[]},'comparisons':[],'analyses':{}}}
  self.assertIn('属于委托方',str(context.trim_for_task('missing_facts',ctx)))
 def test_bad_task_and_excess_question_do_not_call_model(self):
  client=FakeClient();a=orchestrator.ResearchAgent(client)
  with self.assertRaises(ValueError):a.run('invalid','topic','topic')
  with self.assertRaises(ValueError):a.run('extract_elements','topic','topic','问'*601)
  self.assertEqual(len(client.calls),0)

 def test_disk_cache_survives_session_cache_clear(self):
  client=FakeClient();agent=orchestrator.ResearchAgent(client)
  agent.run('extract_elements','topic','topic');orchestrator._CACHE.clear()
  self.assertTrue(agent.run('extract_elements','topic','topic')['cached']);self.assertEqual(len(client.calls),1)
 def test_changed_source_invalidates_cache(self):
  client=FakeClient();agent=orchestrator.ResearchAgent(client)
  agent.run('extract_elements','topic','topic')
  db.get_conn().execute('update regulations set clauses=? where id=?',(json.dumps(['修订后的控制权判断条文']), 'rule'));db.get_conn().commit()
  self.assertFalse(agent.run('extract_elements','topic','topic')['cached']);self.assertEqual(len(client.calls),2)
 def test_concurrent_same_question_calls_model_once(self):
  from concurrent.futures import ThreadPoolExecutor
  import threading
  started=threading.Event();release=threading.Event()
  client=FakeClient();original=client.chat
  def slow(*args,**kwargs):started.set();release.wait(2);return original(*args,**kwargs)
  client.chat=slow;agent=orchestrator.ResearchAgent(client)
  with ThreadPoolExecutor(max_workers=2) as pool:
   a=pool.submit(agent.run,'extract_elements','topic','topic');self.assertTrue(started.wait(2))
   b=pool.submit(agent.run,'extract_elements','topic','topic');release.set()
   results=[a.result(),b.result()]
  self.assertEqual(len(client.calls),1);self.assertTrue(any(r['cached'] for r in results))
 def test_project_comparison_keeps_multiple_schemes_and_valid_json(self):
  facts=[{'key':'关键事实'*100,'value':'业务事实'*300,'note':'原文记录'*200} for _ in range(20)]
  schemes=[{'name':'方案'+str(i),'structure':'结构'*100,'dimensions':[{'dim':'资金','mono':'单体'*100,'group':'集团'*100} for _ in range(6)]} for i in range(3)]
  ctx={'kind':'project','project':{'title':'项目','description':'交易概况'*500,'facts_by':{'fact':facts,'assumption':facts,'pending':facts},'comparisons':[{'title':'比较','schemes':schemes}]}}
  result=context.trim_for_task('compare_schemes',ctx)
  self.assertLessEqual(len(json.dumps(result,ensure_ascii=False)),context.CONTEXT_HARD_CAP)
  self.assertEqual(len(result['comparisons'][0]['schemes']),3)
 def test_auth_failure_is_not_retried(self):
  import urllib.error,io
  from app.agents.llm import DeepSeekClient,LLMError
  error=urllib.error.HTTPError('https://provider',401,'Unauthorized',{},io.BytesIO(b'private provider message'))
  with patch('urllib.request.urlopen',side_effect=error) as send:
   with self.assertRaisesRegex(LLMError,'鉴权失败'):DeepSeekClient(api_key=sentinel.placeholder_credential).chat([])
   self.assertEqual(send.call_count,1)
  error.close()

if __name__=='__main__':unittest.main()
