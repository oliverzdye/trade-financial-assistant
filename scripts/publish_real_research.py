"""Build source-backed reading topics and disclosure cases, without invented conclusions."""
import sys,json,re,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import database as db,config
from app.ingest import store
from app.topic_judgments import publish_processing_topics

def publish():
 c=db.get_conn();store.init_ingest()
 manifest=json.loads(Path('docs/acquisition-manifest.json').read_text())
 docs=[]
 for item in manifest:
  if item.get('error') or not item.get('doc_id'):continue
  doc=dict(c.execute('select * from ingest_documents where id=?',(item['doc_id'],)).fetchone())
  if not doc['is_latest']:continue
  if not Path(doc['snapshot_path']).is_file() or not (doc['content_text'] or '').strip():raise ValueError('Missing source file/body')
  if any(x in doc['content_text'][:200] for x in ('çå','æ¯','è¯')):raise ValueError('Malformed encoding')
  result=store.review_document(doc['id'],'approve')
  if not result['ok']:raise ValueError(result)
  doc['group']=item['group'];docs.append(doc)
 # Real public disclosures: extract source pages, label scope, link full original.
 specs={
  '中化国际':('C','accounting',['风险管理','套期','关联'],'年报披露'),
  '东华能源':('A','treasury',['期货','套期','衍生'],'年报披露'),
  '广电计量':('B','accounting',['新能源','检测','试验'],'年报披露'),
  '黄河旋风':('A','accounting',['净额法','控制权','贸易'],'问询回复'),
 }
 case_ids={}
 for d in docs:
  if d['group']!='disclosure':continue
  name=next((k for k in specs if k in d['title']),None)
  if not name:continue
  business,field,terms,kind=specs[name]
  pages=re.split(r'(?=\[PDF 第 \d+ 页\])',d['content_text'])
  ranked=sorted(pages,key=lambda p:sum(min(p.count(k),5) for k in terms),reverse=True)
  chosen=ranked[:2]
  excerpts='\n\n'.join(chosen)
  cid='disclosure-'+str(d['id']);case_ids[name]=cid
  page_numbers=[re.match(r'\[PDF 第 (\d+) 页\]',p).group(1) for p in chosen if re.match(r'\[PDF 第 (\d+) 页\]',p)]
  source=d['url']+('#page='+page_numbers[0] if page_numbers else '')
  db.upsert_case({'id':cid,'title':d['title'],'case_type':kind,'business':business,'field':field,
    'summary':'来自巨潮资讯公开披露，选取PDF第'+ '、'.join(page_numbers)+'页；原文见来源链接。',
    'structure':excerpts,'comparables':['本页展示原文披露，请沿原文核对交易背景与处理依据。'],
    'differences':['企业披露仅反映该报告主体及其报告期间，不能替代本公司的交易事实或监管规定。'],
    'source_url':source,'source_type':'巨潮资讯·企业公开披露','verified':'captured'})
 # Officially published practice case, preserving the source's anonymised entities.
 for d in docs:
  if d['url']=='https://www.safe.gov.cn/beijing/2022/0909/1948.html':
   cid='official-fx-case';case_ids['国企汇率避险']=cid
   db.upsert_case({'id':cid,'title':d['title'],'case_type':'官方实践案例','business':'A','field':'treasury',
    'summary':'外汇局北京市分局公开案例：国有企业汇率风险管理与套保考核。企业名称沿用原文匿名表述。',
    'structure':d['content_text'],'comparables':['原文包含化肥出口、套保动力与期现结合考核的业务情境。'],
    'differences':['原文为历史案例，不代表本企业适用结论；业务规模和时间以原文为准。'],
    'source_url':d['url'],'source_type':'外汇局·官方实践案例','verified':'captured'})
 # Topics are indexes and verbatim source passages; no fabricated case facts or decisions.
 topics=[
 ('A','accounting','收入列报与套期会计', ['accounting'], ['黄河旋风','东华能源'], '收入确认、总额净额和套期关系分别需要哪些条款与业务事实支持？'),
 ('A','tax','进口、出口与加工贸易税务', ['tax'], [], '不同贸易安排的税务与海关适用条件如何从原文中识别？'),
 ('A','treasury','贸易外汇与衍生工具资金安排', ['treasury'], ['东华能源','国企汇率避险'], '贸易收付汇手续与企业公开披露中的资金风险管理有何联系？'),
 ('A','sasac','贸易真实性与十不准适用范围', ['sasac'], ['黄河旋风'], '十不准的适用范围如何界定，企业如何披露贸易实质和收入处理？'),
 ('B','accounting','研发试制服务的收入研究', ['accounting'], ['广电计量'], '研发试制业务如何对照收入准则，并与技术服务企业的披露比较？'),
 ('B','tax','研发费用归集与加工贸易', ['tax','firm'], [], '研发费用归集、材料费用和加工贸易安排应分别查阅哪些原文？'),
 ('B','treasury','研发服务跨境收付与资金研究', ['treasury'], ['广电计量'], '跨境服务或货物安排需要如何区分，哪些原文仅适用于货物贸易？'),
 ('B','sasac','研发与加工业务的合规边界', ['sasac'], [], '生产采购、委托加工和两头在外贸易在官方答复中如何区分？'),
 ('C','accounting','集团合作的收入与风险管理', ['accounting'], ['中化国际'], '集团内合作如何对照准则，并区分单体和集团披露口径？'),
 ('C','tax','集团加工安排与研发税务资料', ['tax','firm'], [], '加工、材料和研发支出分别有哪些真实原文可供比对？'),
 ('C','treasury','集团合作的外汇与资金研究', ['treasury'], ['中化国际'], '哪些外汇手续适用于具体业务，公开披露展示了哪些资金风险？'),
 ('C','sasac','集团内生产合作与贸易监管边界', ['sasac'], [], '集团内生产合作与两头在外贸易如何区分，合规管理有哪些原文依据？'),
 ]
 for biz,field,title,groups,names,question in topics:
  refs=[d for d in docs if d['group'] in groups and d['source_kind']=='gov']
  opinions=[d for d in docs if d['group'] in groups and d['source_kind']!='gov']
  if not refs:continue
  content={'interpretation':{
   'background':[{'origin':'official','text':r['title']+'\n'+r['content_text'][:600]+'\n来源：'+r['url']} for r in refs[:3]],
   'logic':[],
   'elements':{'原文资料':[r['title'] for r in refs], '专业机构观点':[d['title']+'（机构分析，非官方规定） '+d['url'] for d in opinions], '研究问题':[question]}},
   'judgments':[],
   'scenarios':[], 'risks':[],
   'actions':[{'action':'带入本公司的业务项目','precondition':'记录具体业务事实与发生时间','steps':['阅读全文并记录条款位置','补充合同与实际履约资料','比较业务条件后形成判断'],'review':['引用是否能追溯到原文','结论是否符合原文的适用条件']}]}
  tid=f'REAL-{biz}-{field}'
  db.upsert_topic({'id':tid,'business':biz,'field':field,'title':title,'question':question,'summary':f'{len(refs)}份官方原文 · {len(opinions)}份机构解读 · '+str(sum(n in case_ids for n in names))+'条公开披露','demo':0,'content':content})
  c.execute('delete from topic_rules where topic_id=?',(tid,));c.execute('delete from topic_cases where topic_id=?',(tid,))
  for r in refs:db.link_topic_rule(tid,'ingest-'+str(r['id']),'真实原文·研究相关性关联，不代表当然适用')
  for n in names:
   if n in case_ids:db.link_topic_case(tid,case_ids[n],'公开披露·请核对可比条件')
 publish_processing_topics()
 c.commit()
 print(json.dumps({'published_documents':len(docs),'topics':db.list_topics()['total'],'cases':db.list_cases()['total'],'projects':db.list_projects()['total']},ensure_ascii=False))
if __name__=='__main__':publish()
