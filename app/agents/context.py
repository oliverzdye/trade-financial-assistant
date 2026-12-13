"""Select small, traceable passages locally; no model calls during retrieval."""
import hashlib
import json
import re
from .. import database as db

CONTEXT_HARD_CAP = 4200  # characters in serialized input, before short prompts/question
TASKS = {
    'regulation': ('explain_rule', 'extract_elements'),
    'topic': ('extract_elements', 'missing_facts', 'relate_cases'),
    'case': ('extract_elements', 'relate_cases'),
    'project': ('missing_facts', 'compare_schemes', 'draft_report'),
}


def load_context(context_type, context_id):
    loaders = {'regulation': db.get_regulation, 'topic': db.get_topic,
               'case': db.get_case, 'project': lambda key: db.get_project(int(key))}
    load = loaders.get(context_type)
    item = load(context_id) if load else None
    return {'kind': context_type, context_type: item} if item else None


def _score(text, query):
    query = re.sub(r'\s+', '', query or '').lower()[:600]
    terms = set(re.findall(r'[a-z0-9]{2,}', query))
    terms.update(query[i:i+2] for i in range(len(query)-1)
                 if re.fullmatch(r'[\u4e00-\u9fff]{2}', query[i:i+2]))
    text = (text or '').lower()
    return sum(term in text for term in terms)


def _excerpt(paragraphs, query, budget=1000):
    chunks = []
    for number, paragraph in enumerate(paragraphs or [], 1):
        # Long PDF pages and regulatory paragraphs are split before ranking.
        units = re.split(r'(?<=[。；！？])|\n', str(paragraph))
        current = ''
        for unit in units:
            if len(current) + len(unit) > 450 and current:
                chunks.append((number, current));current = ''
            for offset in range(0, len(unit), 450):
                part = unit[offset:offset+450]
                if len(current)+len(part)>450:
                    chunks.append((number,current));current=''
                current += part
        if current.strip():chunks.append((number,current.strip()))
    ranked = sorted(enumerate(chunks), key=lambda x: (-_score(x[1][1], query), x[0]))
    chosen=[];remaining=budget
    for index,(number,text) in ranked:
        if remaining < 40:break
        text=text[:remaining-12];chosen.append((index,f'[段落{number}] {text}'));remaining-=len(text)+12
    return '\n'.join(text for _,text in sorted(chosen))


def _source(item, kind, query, budget):
    paragraphs = item.get('clauses') if kind == 'regulation' else [item.get('structure') or item.get('summary') or '']
    return {'title': str(item.get('title') or '')[:120], 'kind': kind,
            'url': item.get('source_url') or '', 'record_id': str(item.get('id') or ''),
            'excerpt': _excerpt(paragraphs, query, budget)}


def _facts(items, limit=6, query=""):
    items=sorted(items or [], key=lambda x:-_score(str(x.get("key", ""))+str(x.get("value", "")),query))
    return [{key:str(item.get(key) or '')[:(60 if key=='key' else 160)] for key in ('key','value','note') if item.get(key)}
            for item in (items or [])[:limit]]


def _fit(base):
    """Keep valid JSON and source identities; shorten text rather than cut serialized JSON."""
    while len(json.dumps(base,ensure_ascii=False)) > CONTEXT_HARD_CAP:
        candidates=[]
        def visit(obj):
            if isinstance(obj,dict):
                for key,value in obj.items():
                    if key not in ('title','url','record_id','kind','id') and isinstance(value,str) and len(value)>40:
                        candidates.append((len(value),obj,key))
                    elif isinstance(value,(dict,list)):visit(value)
            elif isinstance(obj,list):
                for value in obj:visit(value)
        visit(base)
        if not candidates:
            if base.get('sources'):base['sources'].pop();continue
            raise ValueError('研究资料过长，请缩小研究范围')
        _,obj,key=max(candidates,key=lambda x:x[0]);obj[key]=obj[key][:max(40,len(obj[key])-300)]
        base['excerpted']=True
    for index,source in enumerate(base.get('sources',[]),1):source['id']=f'S{index}'
    # IDs add a few bytes; reserve space above the wire limit.
    if len(json.dumps(base,ensure_ascii=False)) > CONTEXT_HARD_CAP:
        for source in base.get('sources',[]):source['excerpt']=source['excerpt'][:-50]
    return base


def trim_for_task(task, ctx, question=''):
    kind=ctx['kind'];item=ctx[kind]
    query=question or item.get('question') or item.get('title') or ''
    base={'kind':kind,'title':str(item.get('title') or '')[:120], 'sources':[], 'excerpted':True}
    if kind=='regulation':
        base.update({key:item.get(key) or '' for key in ('doc_no','issuer','issue_date','effective_date','status')})
        base['sources']=[_source(item,kind,query,2400)]
    elif kind=='topic':
        base['research_question']=str(item.get('question') or '')[:240]
        rules=sorted(item.get('rules',[]),key=lambda r:-_score(r.get('title','')+' '.join(r.get('clauses',[]))[:3000],query))
        cases=item.get('case_refs',[]) if task=='relate_cases' else []
        if cases:
            base['sources']=[_source(c,'case',query,850) for c in cases[:2]]
            base['sources'] += [_source(r,'regulation',query,600) for r in rules[:1]]
        else:base['sources']=[_source(r,'regulation',query,750) for r in rules[:3]]
    elif kind=='case':base['sources']=[_source(item,kind,query,2400)]
    elif kind=='project':
        facts=item.get('facts_by',{})
        base.update(business=item.get('business'),description=str(item.get('description') or '')[:500],
                    facts=_facts(facts.get('fact'),3 if task=='compare_schemes' else 6,query),
                    assumptions=_facts(facts.get('assumption'),2 if task=='compare_schemes' else 3,query),
                    missing=_facts(facts.get('pending'),2 if task=='compare_schemes' else 4,query))
        if task=='compare_schemes':
            base['comparisons']=[{'title':str(c.get('title') or '')[:80],
                 'assumptions':str(c.get('assumptions') or '')[:160],
                 'schemes':[{'name':str(s.get('name') or '')[:60],'structure':str(s.get('structure') or '')[:100],
                   'dimensions':[{k:str(d.get(k) or '')[:80] for k in ('dim','mono','group')}
                                 for d in (s.get('dimensions') or [])[:6]]}
                             for s in (c.get('schemes') or [])[:4]]}
                for c in item.get('comparisons',[])[:2]]
        if task=='draft_report':
            base['analyses']={key:{'content':str(value.get('content') or '')[:450]} for key,value in item.get('analyses',{}).items()}
    return _fit(base)


def content_hash(trimmed):
    return hashlib.sha256(json.dumps(trimmed,ensure_ascii=False,sort_keys=True).encode()).hexdigest()


def citations_for_context(trimmed, context_id):
    return [{'id':s['id'],'title':s['title'],'url':s['url'],
             'href':f"#/{'regulations' if s['kind']=='regulation' else 'cases'}/{s['record_id']}"}
            for s in trimmed.get('sources',[]) if s.get('excerpt')]
