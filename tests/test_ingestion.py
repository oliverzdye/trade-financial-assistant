import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from app import database as db, config
from app.ingest import adapters, extract, safety, store

class IngestTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.old=db._CONN;db._CONN=None
  self.cfg=patch.multiple(config,DB_PATH=self.tmp.name+'/test.db',INGEST_SNAPSHOT_DIR=self.tmp.name+'/snapshots');self.cfg.start();db.init_db();store.init_ingest()
 def tearDown(self):
  db.get_conn().close();db._CONN=self.old;self.cfg.stop();self.tmp.cleanup()
 def test_expected_source_hosts(self):
  for host in ['kjs.mof.gov.cn','wap.sasac.gov.cn','static.cninfo.com.cn']:
   self.assertTrue(safety.allowed_domain(host),host)
 def test_web_keeps_raw_bytes_and_government_type(self):
  raw=b'<html><head><title>Policy title</title></head><body><article>'+b'Substantive policy paragraph. '*50+b'</article></body></html>'
  with patch.object(extract,'fetch',return_value=(raw,'https://kjs.mof.gov.cn/policy.htm','text/html')):
   m=adapters.web_detail('https://kjs.mof.gov.cn/policy.htm')
  self.assertEqual(m.get('raw'),raw)
  self.assertEqual(m.get('source_kind'),'gov')
 def test_utf8_without_encoding_meta(self):
  raw=('<html><head><title>国资监管官方答复</title></head><body><article>'+('真实贸易业务适用范围。'*80)+'</article></body></html>').encode('utf-8')
  m=extract.extract_web(raw,'https://gzw.gz.gov.cn/article.html')
  self.assertIn('真实贸易',m['content_text']);self.assertIn('国资监管',m['title'])
 def test_reference_numbers_are_not_article_number(self):
  raw=('<html><head><title>官方答记者问</title></head><body><article>'+('关于财会〔2010〕10号的历史背景。'*30)+'</article></body></html>').encode()
  m=extract.extract_web(raw,'https://kjs.mof.gov.cn/article.html')
  self.assertEqual(m['doc_no'],'')
 def test_no_body_rejected_even_when_raw_exists(self):
  with self.assertRaises(ValueError):store.save_document(None,'gov','https://www.mof.gov.cn/empty',b'<html>error</html>',{'title':'Error','content_text':''})
 def test_snapshot_versions_are_preserved(self):
  url='https://www.mof.gov.cn/policy.htm'
  a=store.save_document(None,'gov',url,b'first',{'title':'Policy','content_text':'First body'})
  b=store.save_document(None,'gov',url,b'second',{'title':'Policy','content_text':'Second body'})
  docs=store.list_documents();old=db.get_conn().execute('select snapshot_path from ingest_documents where id=?',(a['doc_id'],)).fetchone()[0]
  self.assertEqual(Path(old).read_bytes(),b'first')
  self.assertNotEqual(old,docs[0]['snapshot_path'])
 def test_accounting_not_classified_as_tax_by_default(self):
  _,fields=store.classify_regulation('企业会计准则 套期会计')
  self.assertIn('accounting',fields);self.assertNotIn('tax',fields)
 def test_review_idempotent(self):
  r=store.save_document(None,'firm','https://www.pwccn.com/article',b'raw',{'title':'Real article','content_text':'Article body'})
  store.review_document(r['doc_id'],'approve');store.review_document(r['doc_id'],'approve')
  self.assertEqual(db.get_conn().execute('select count(*) from knowledge').fetchone()[0],1)
 def test_legacy_sample_rows_are_not_readable(self):
  db.upsert_topic({'id':'old-demo','business':'A','field':'tax','title':'sample','content':{},'demo':1})
  db.upsert_case({'id':'sample','title':'sample','verified':'demo'})
  self.assertEqual(db.list_topics()['total'],0)
  self.assertIsNone(db.get_topic('old-demo'))
  self.assertEqual(db.list_cases()['total'],0)
  self.assertIsNone(db.get_case('sample'))
 def test_dynamic_html_does_not_create_document_version(self):
  url='https://www.mof.gov.cn/policy.htm';meta={'title':'Policy','content_text':'Same body'}
  a=store.save_document(None,'gov',url,b'nonce=1',meta)
  b=store.save_document(None,'gov',url,b'nonce=2',meta)
  self.assertTrue(b['skipped']);self.assertEqual(a['doc_id'],b['doc_id'])
 def test_transient_retry_and_permanent_failure(self):
  import httpx
  with patch.object(extract,'_fetch_once',side_effect=[httpx.ReadTimeout('timeout'),(b'raw','url','text/html')]) as fetch, patch.object(extract.time,'sleep'):
   self.assertEqual(extract.fetch('https://www.mof.gov.cn/a')[0],b'raw');self.assertEqual(fetch.call_count,2)
  with patch.object(extract,'_fetch_once',side_effect=httpx.ConnectError('CERTIFICATE_VERIFY_FAILED')) as fetch, patch.object(extract.time,'sleep'):
   with self.assertRaises(httpx.ConnectError):extract.fetch('https://www.mof.gov.cn/a')
   self.assertEqual(fetch.call_count,1)
 def test_source_health_and_inflight_coalescing(self):
  from app.ingest import runner
  store.seed_sources();source=store.list_sources()[0]
  with patch.object(runner.threading,'Thread'):
   a=runner.submit(source['id']);b=runner.submit(source['id']);self.assertEqual(a,b)
  runner._ACTIVE.clear();runner._SOURCE_JOBS.clear()
  store.update_job(a,status='failed',failed=1,finished_at=store._now(),fail_reason='real failure')
  self.assertEqual(store.list_sources()[0]['last_status'],'failed')

 def test_retry_while_previous_job_is_stopping_reports_wait(self):
  from app.ingest import runner
  store.seed_sources()
  source_id = store.list_sources()[0]['id']
  with patch.object(runner.threading, 'Thread'), patch.dict(runner._ACTIVE), patch.dict(runner._SOURCE_JOBS):
   job_id = runner.submit(source_id)
   runner.stop(job_id)
   with self.assertRaisesRegex(ValueError, '正在停止'):
    runner.submit(source_id)

 def test_pdf_without_metadata_and_scan_without_text(self):
  from types import SimpleNamespace
  page=SimpleNamespace(extract_text=lambda:'Actual PDF text')
  with patch.object(extract,'PdfReader',return_value=SimpleNamespace(pages=[page],metadata=None)):
   self.assertIn('Actual PDF text',extract.extract_pdf(b'raw','url')['content_text'])
  page=SimpleNamespace(extract_text=lambda:'')
  with patch.object(extract,'PdfReader',return_value=SimpleNamespace(pages=[page],metadata=None)):
   self.assertEqual(extract.extract_pdf(b'raw','url')['content_text'],'')
 def test_failed_snapshot_does_not_replace_latest_version(self):
  url='https://www.mof.gov.cn/policy.htm'
  old=store.save_document(None,'gov',url,b'raw',{'title':'Old','content_text':'Old text'})
  with patch.object(store,'_snapshot',return_value=None):
   with self.assertRaises(ValueError):store.save_document(None,'gov',url,b'new',{'title':'New','content_text':'New text'})
  self.assertEqual(store.list_documents()[0]['id'],old['doc_id'])
  self.assertEqual(store.list_documents()[0]['is_latest'],1)
 def test_clean_start_does_not_seed_simulation(self):
  from app.data import seeds
  seeds.load_all()
  for table in ['projects','reports','cases','regulations','knowledge','topics']:
   self.assertEqual(db.get_conn().execute('select count(*) from '+table).fetchone()[0],0,table)
 def test_policy_discovery_keeps_good_pages_and_normalizes_urls(self):
  root = "https://www.safe.gov.cn/safe/zcfg/index.html"
  article = "https://www.safe.gov.cn/safe/2026/0929/27935.html"
  raw = (f'<a href="{article}">Policy</a><a href="{article}?x=1">Duplicate</a>'
         '<a href="/safe/zcfg/index_3.html">Pagination</a>'
         '<a href="https://other.example/safe/2026/0929/27935.html">External</a>').encode()
  source = {"list_url": root, "timeout": 1, "retries": 0}
  with patch.object(extract, "fetch", side_effect=[(raw, root, "text/html"), ValueError("failed")]) as fetch:
   links, errors = adapters.policy_list_pages(source, 2, lambda: False)
  self.assertEqual(links, [article])
  self.assertEqual(len(errors), 1)
  self.assertIn("index_2.html", fetch.call_args.args[0])

 def test_pending_revision_preserves_approved_evidence(self):
  url = "https://kjs.mof.gov.cn/policy.htm"
  original = store.save_document(None, "gov", url, b"original",
                                 {"title": "Policy", "content_text": "Original text"})
  doc_id = original["doc_id"]
  store.review_document(doc_id, "approve")
  revision = store.save_document(None, "gov", url, b"revision",
                                 {"title": "Policy", "content_text": "Updated text"})
  self.assertEqual([row["id"] for row in store.list_documents(status="approved")], [doc_id])
  store.review_document(revision["doc_id"], "approve")
  self.assertEqual([row["id"] for row in store.list_documents(status="approved")],
                   [revision["doc_id"]])

 def test_review_preview_is_bounded_and_excludes_storage_details(self):
  result = store.save_document(None, "gov", "https://kjs.mof.gov.cn/preview.htm", b"source",
                               {"title": "Policy", "content_text": "条款" * 5000})
  preview = store.document_preview(result["doc_id"])
  self.assertEqual(preview["excerpt"], "条款" * 3000)
  self.assertTrue(preview["truncated"])
  self.assertEqual(set(preview), {"excerpt", "truncated"})
  self.assertIsNone(store.document_preview(result["doc_id"] + 1))

 def test_accounting_policy_discovery_stops_at_official_last_page(self):
  root = "https://kjs.mof.gov.cn/zhengcejiedu/"
  article = root + "202611/t20261126_4005500.htm"
  raw = (f'<a href="{article}">解读</a><script>\nvar countPage = 1</script>').encode()
  source = {"list_url": root, "timeout": 1, "retries": 0}
  with patch.object(extract, "fetch", return_value=(raw, root, "text/html")) as fetch:
   links, errors = adapters.policy_list_pages(source, 0, lambda: False)
  self.assertEqual(links, [article])
  self.assertEqual(errors, [])
  self.assertEqual(fetch.call_count, 1)

 def test_accounting_archive_includes_official_reposts_only(self):
  root = "https://kjs.mof.gov.cn/zhengcejiedu/"
  archive = "https://www.mof.gov.cn/zhengwuxinxi/zhengcejiedu/2006/200805/t20080519_25635.htm"
  raw = (f'<ul class="liBox"><li><a href="{archive}">原文</a></li></ul>'
         '<a href="/zhengcejiedu/202611/t20261126_4005500.htm">栏目外推荐</a>').encode()
  source = {"list_url": root, "timeout": 1, "retries": 0}
  with patch.object(extract, "fetch", return_value=(raw, root, "text/html")):
   links, errors = adapters.policy_list_pages(source, 1, lambda: False)
  self.assertEqual(links, [archive])
  self.assertEqual(errors, [])

 def test_accounting_draft_is_published_with_status_and_accounting_field(self):
  url = "https://kjs.mof.gov.cn/gongzuotongzhi/202611/t20261109_4004283.htm"
  result = store.save_document(None, "gov", url, b"official", {
      "title": "关于公开征求意见的函", "publish_date": "2026-11-11", "content_text": "官方通知正文"})
  store.publish_accounting_document(result["doc_id"])
  self.assertEqual(db.list_regulations(business_related=False)["total"], 0)
  visible = db.list_regulations(business_related=False, effective_only=False, field="accounting")
  self.assertEqual(visible["items"][0]["status"], "征求意见")
  self.assertEqual(db.list_regulations(business_related=False, effective_only=False, offset=1)["items"], [])

if __name__=='__main__':unittest.main()
