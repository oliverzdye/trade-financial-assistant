"""Explicit research requests: bounded context, exact-question cache, in-flight reuse."""
import json
import logging
from contextlib import closing
import sqlite3
import time
import threading
from concurrent.futures import Future
from .. import config
from . import context, prompts
from .llm import DeepSeekClient

_CACHE = {}
_CACHE_TTL = 86400
_CACHE_LOCK = threading.Lock()
_CACHE_MAX = 200
_INFLIGHT = {}
OUTPUT_LIMITS = {'explain_rule':600,'extract_elements':500,'missing_facts':450,
                 'relate_cases':550,'compare_schemes':750,'draft_report':900}


def _disk_cache_impl(key, value=None):
    # An independent connection keeps cache transactions separate from research edits.
    with closing(sqlite3.connect(config.DB_PATH, timeout=2)) as conn, conn:
        conn.execute('CREATE TABLE IF NOT EXISTS ai_research_cache (key TEXT PRIMARY KEY, created REAL, result TEXT)')
        if value is not None:
            conn.execute('DELETE FROM ai_research_cache WHERE created<?',(time.time()-_CACHE_TTL,))
            conn.execute('INSERT OR REPLACE INTO ai_research_cache VALUES (?,?,?)',(key,time.time(),json.dumps(value,ensure_ascii=False)))
            conn.execute('DELETE FROM ai_research_cache WHERE key NOT IN (SELECT key FROM ai_research_cache ORDER BY created DESC LIMIT 200)')
        else:
            row=conn.execute('SELECT result FROM ai_research_cache WHERE key=? AND created>?',(key,time.time()-_CACHE_TTL)).fetchone()
            return json.loads(row[0]) if row else None


def _disk_cache(key, value=None):
    try:return _disk_cache_impl(key,value)
    except sqlite3.Error:
        logging.getLogger(__name__).warning('AI persistent cache unavailable; using session cache')
        return None


class ResearchAgent:
    def __init__(self, client=None):self.client=client or DeepSeekClient()

    def run(self, task, context_type, context_id, question=''):
        if task not in context.TASKS.get(context_type,()):raise ValueError('此页面不支持该研究任务')
        question=question.strip()
        if len(question)>600:raise ValueError('补充问题请控制在600字以内')
        ctx=context.load_context(context_type,context_id)
        if ctx is None:raise ValueError('研究资料不存在，请重新打开当前页面')
        if context_type=='project':
            project=ctx['project']
            if task=='compare_schemes' and not any(len(c.get('schemes') or [])>=2 for c in project.get('comparisons',[])):
                raise ValueError('请先在方案比较中记录至少两个方案并保存')
            if not project.get('description') and not any(project.get('facts_by',{}).values()):
                raise ValueError('请先填写并保存业务概况或业务事实，再开始辅助研究')
        trimmed=context.trim_for_task(task,ctx,question)
        if context_type!='project' and not any(s.get('excerpt') for s in trimmed['sources']):
            raise ValueError('当前资料没有可用正文，请先导入原文')
        messages=prompts.build_messages(task,trimmed,question)
        limit=min(config.AI_MAX_TOKENS,OUTPUT_LIMITS[task])
        key=context.content_hash({'version':3,'messages':messages,'model':config.AI_MODEL,
                                  'endpoint':config.AI_BASE_URL,'output_limit':limit,
                                  'context_type':context_type,'context_id':str(context_id)})
        with _CACHE_LOCK:
            hit=_CACHE.get(key)
            if hit and time.time()-hit[0]<_CACHE_TTL:return {**hit[1],'cached':True}
            future=_INFLIGHT.get(key)
            owner=future is None
            if owner:future=Future();_INFLIGHT[key]=future
        if not owner:return {**future.result(timeout=config.AI_TIMEOUT+15),'cached':True}
        try:
            hit=_disk_cache(key)
            if hit:result={**hit,'cached':True}
            else:
                text=self.client.chat(messages,max_tokens=limit,retries=0)
                result={'ok':True,'engine':'deepseek','cached':False,'task':task,'content':text,
                        'engine_note':'基于所列原文节选和当前业务资料生成，请结合完整原文核对适用条件。',
                        'citations':context.citations_for_context(trimmed,context_id),
                        'usage':getattr(self.client,'last_usage',{}),'truncated':getattr(self.client,'truncated',False),
                        'input_characters':sum(len(m['content']) for m in messages),'output_limit':limit}
                if result['truncated']:
                    result['engine_note'] += ' 本次结果达到长度上限，可缩小问题后再研究。'
                _disk_cache(key,result)
            with _CACHE_LOCK:
                if len(_CACHE)>=_CACHE_MAX:_CACHE.pop(next(iter(_CACHE)))
                _CACHE[key]=(time.time(),result)
            future.set_result(result)
            return result
        except Exception as exc:
            future.set_exception(exc)
            raise
        finally:
            with _CACHE_LOCK:_INFLIGHT.pop(key,None)


def run_assist(task, context_type, context_id, question=''):
    return ResearchAgent().run(task,context_type,context_id,question)
