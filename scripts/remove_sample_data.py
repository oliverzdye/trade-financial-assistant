"""One-time removal of identified shipped samples; SQLite backup stays outside project."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import sqlite3,datetime,json
from app import database as db

def run():
 c=db.get_conn();db.init_db()
 backup='/tmp/tfa-before-real-data-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.db'
 with sqlite3.connect(backup) as dest:c.backup(dest)
 before={t:c.execute('select count(*) from '+t).fetchone()[0] for t in ['topics','cases','projects','reports','knowledge','regulations']}
 with c:
  # Delete reports derived from shipped sample projects/topics before removing refs.
  c.execute("delete from reports where (ref_type='topic' and ref_id in(select id from topics where demo=1)) or (ref_type='project' and ref_id in(select cast(id as text) from projects where title like '%（演示）'))")
  for t in ['project_facts','project_analyses','comparisons']:
   c.execute(f"delete from {t} where project_id in(select id from projects where title like '%（演示）')")
  c.execute("delete from projects where title like '%（演示）'")
  c.execute("delete from topic_rules where topic_id in(select id from topics where demo=1) or regulation_id in(select id from regulations where verified!='captured')")
  c.execute("delete from topic_cases where topic_id in(select id from topics where demo=1) or case_id in(select id from cases where verified='demo')")
  c.execute('delete from topics where demo=1')
  c.execute("delete from cases where verified='demo'")
  c.execute("delete from regulations where verified!='captured'")
  c.execute("delete from knowledge where source like '%演示%' or source like '%arxiv.org%'")
  c.execute("delete from ingest_documents where url like '%arxiv.org%'")
  c.execute("update ingest_sources set enabled=0 where adapter='web_list'")
 after={t:c.execute('select count(*) from '+t).fetchone()[0] for t in before}
 print(json.dumps({'backup':backup,'before':before,'after':after},ensure_ascii=False))
if __name__=='__main__':run()
