"""Fetch a reviewed URL catalog; preserve original bytes and a reproducible manifest.
Run from repository root. Failures stay in manifest; no sample fallback.
"""
import sys,json,re,time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import config,database as db
from app.ingest import adapters,store

def collect():
 db.init_db();store.seed_sources()
 catalog=json.loads(Path(config.DATA_DIR,'source_catalog.json').read_text())
 manifest=[]
 def one(entry):
  try:return entry,adapters.catalog_detail(entry,25),None
  except Exception as e:return entry,None,type(e).__name__+': '+str(e)[:240]
 sources={x['list_url']:x['id'] for x in store.list_sources() if x['adapter']=='catalog'}
 jobs={group:store.create_job(sid,'catalog') for group,sid in sources.items()}
 with ThreadPoolExecutor(max_workers=3) as pool:
  for entry,meta,error in pool.map(one,catalog):
   row={**entry,'error':error}
   if meta:
    body=meta['content_text'].strip()
    if len(body)<150:
     row['error']='正文不足150字符，需检查是否为错误页'
    else:
     # Catalog labels identify PDF documents where PDF metadata is empty.
     if not meta.get('title'):
      meta['title']=entry['label']
     # Reject JS generated headings and error titles instead of publishing them.
     if any(x in meta['title'].lower() for x in ['document.write','access denied','404','error']):
      row['error']='标题为脚本或错误信息，需修复元信息提取'
     else:
      r=store.save_document(sources.get(entry['group']),meta['source_kind'],meta['url'],meta['raw'],meta,
         extractor='pypdf' if meta['format']=='pdf' else 'trafilatura',extractor_version='2.0')
      row.update(doc_id=r['doc_id'],skipped=r['skipped'],title=meta['title'],characters=len(body),bytes=len(meta['raw']),warnings=meta.get('parse_warnings',[]))
   manifest.append(row)
   print(json.dumps({k:v for k,v in row.items() if k not in ('url',)},ensure_ascii=False),flush=True)
 for group,jid in jobs.items():
  rows=[r for r in manifest if r['group']==group]
  failures=[r for r in rows if r.get('error')]
  store.update_job(jid,status='done_with_errors' if failures else 'done',progress=100,
   success=sum(not r.get('error') and not r.get('skipped') for r in rows),failed=len(failures),
   fail_reason='；'.join(r['url']+': '+r['error'] for r in failures)[:1000],finished_at=store._now())
 target=Path('docs/acquisition-manifest.json')
 temporary=target.with_suffix('.json.tmp')
 temporary.write_text(json.dumps(manifest,ensure_ascii=False,indent=2));temporary.replace(target)
 return manifest
if __name__=='__main__':collect()
