"""AIME 2025. One SophNet M4 answer per public problem, no secondary model."""
import argparse
import concurrent.futures
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import threading
import time

DIGEST='b4e273c02d3e7fe1b74b59eae768fc8230bfb0f79539890cb56f4361caac0331'
SUFFIX=r"Give the final answer as a single integer from 0 to 999 in \boxed{...} at the end."
CAP=131072


def dataset(p):
    buf=Path(p).read_bytes()
    if hashlib.sha256(buf).hexdigest()!=DIGEST:
        raise ValueError('dataset hash')
    questions=[json.loads(s) for s in buf.splitlines()]
    if len(questions)!=30 or len({r['problem'] for r in questions})!=30:
        raise ValueError('wrong coverage')
    for i,q in enumerate(questions):
        if q['id']!=str(i) or type(q['answer'])!=int or not 0<=q['answer']<=999:
            raise ValueError('wrong answer key')
    return questions


def payload(problem):
    return dict(model='MiniMax-M4',messages=[dict(role='user',content=problem+'\n\n'+SUFFIX)],
                stream=True,stream_options=dict(include_usage=True),reasoning_effort='max',max_tokens=CAP)


def parse(txt):
    t=re.sub(r'\A\s*<think>.*?</think>\s*','',txt,count=1,flags=re.S).strip()
    if '<think>' in t or '</think>' in t:
        return None
    hits=re.findall(r'\\boxed\s*\{\s*([0-9]{1,3})\s*\}',t)
    if hits and re.search(r'\\boxed\s*\{\s*[0-9]{1,3}\s*\}[\s$.*!。\\\]\)]*$',t):
        return int(hits[-1])
    if re.fullmatch('[0-9]{1,3}',t):
        return int(t)
    return None


def decode(response,rec):
    pieces=[]
    echo=set()
    stopped=None
    done=False
    size=0
    for line in response:
        size+=len(line)
        if size>128*1024*1024:raise ValueError('large stream')
        if not line.startswith(b'data:'):continue
        buf=line[5:].strip()
        if not buf:continue
        if buf==b'[DONE]':
            done=True
            break
        obj=json.loads(buf)
        if obj.get('error'): raise ValueError('upstream')
        if obj.get('model'):echo.add(obj['model'])
        u=obj.get('usage') or {}
        for name in ('prompt_tokens','completion_tokens'):
            if type(u.get(name))==int and 0<=u[name]<2**22:
                rec[name]=u[name]
        for c in obj.get('choices') or []:
            if c.get('finish_reason'):stopped=c['finish_reason']
            v=(c.get('delta') or {}).get('content')
            if isinstance(v,str):pieces.append(v)
    if echo!={'MiniMax-M4'}:return 'echo_error'
    if stopped=='length':return 'length'
    if not done or stopped!='stop':return 'incomplete'
    rec['choice']=parse(''.join(pieces))
    return 'unscored' if rec['choice'] is None else 'ok'


def attempt(i,problem,key,offline,halt):
    rec=dict(index=i,state='unavailable',http=None,choice=None,prompt_tokens=None,completion_tokens=None,throttles=0)
    if offline:
        rec.update(state='ok',choice=(i*19)%1000,http=200)
        return rec
    body=json.dumps(payload(problem),ensure_ascii=False,separators=(',',':')).encode()
    for wait in (0,75,155,310):
        if halt.wait(wait):return rec
        c=http.client.HTTPSConnection('www.sophnet.com',timeout=600)
        try:
            c.request('POST','/api/open-apis/v1/chat/completions',body,
                      {'Authorization':'Bearer '+key,'Content-Type':'application/json'})
            resp=c.getresponse()
            rec['http']=resp.status
            if resp.status==429:
                rec.update(state='throttled',throttles=rec['throttles']+1)
                continue
            if resp.status!=200:
                if resp.status in (400,401,402,403,404):halt.set()
                rec['state']='http_error'
            else:
                rec['state']=decode(resp,rec)
                if rec['state']=='echo_error':halt.set()
            break
        except Exception:
            rec.update(state='transport',choice=None)
            break
        finally:
            c.close()
    return rec


def collect(path,mode,output):
    bank=dataset(path)
    key=None
    if mode=='live':
        if tuple(os.environ.get(x) for x in ['GITHUB_ACTIONS','GITHUB_REF','GITHUB_RUN_NUMBER','GITHUB_RUN_ATTEMPT'])!=('true','refs/heads/main','2','1'):
            raise ValueError('live run gate')
        key=os.environ['SOPHNET_API_KEY']
        if not key:raise ValueError('secret')
    elif mode!='offline':raise ValueError('mode')
    halt=threading.Event()
    with open(output,'x') as out,concurrent.futures.ThreadPoolExecutor(5) as pool:
        jobs=[pool.submit(attempt,i+1,q['problem'],key,mode=='offline',halt) for i,q in enumerate(bank)]
        for future in concurrent.futures.as_completed(jobs):
            r=future.result()
            print(json.dumps(r,separators=(',',':'),sort_keys=True),file=out,flush=True)


def grade(path,mode,src):
    bank=dataset(path)
    rows=sorted((json.loads(s) for s in Path(src).read_bytes().splitlines()),key=lambda r:r['index'])
    if len(rows)!=30:raise ValueError('coverage')
    for i,(q,r) in enumerate(zip(bank,rows),1):
        if (r.keys()!=set('index choice http state prompt_tokens completion_tokens throttles'.split()) or type(r['index'])!=int or r['index']!=i
                or r['state'] not in ('unavailable','throttled','ok','echo_error','length','incomplete','unscored','http_error','transport')):
            raise ValueError('record')
        for k in ('prompt_tokens','completion_tokens','http','throttles'):
            if r[k] is not None and (type(r[k])!=int or not 0<=r[k]<2**22):
                raise ValueError('metadata')
        if r['state']=='ok':
            if r['http']!=200 or type(r['choice'])!=int or not 0<=r['choice']<=999:raise ValueError('invalid choice')
        elif r['choice'] is not None: raise ValueError('unexpected choice')
        r['correct']=r['choice']==q['answer']
    totals={}
    for k,part in [('first',rows[:15]),('second',rows[15:]),('total',rows)]:
        totals[k]=dict(n=len(part),valid=sum(r['state']=='ok' for r in part),correct=sum(r['correct'] for r in part))
    return dict(mode=mode,dataset_sha256=DIGEST,totals=totals,rows=rows)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('action',choices=['collect','grade'])
    ap.add_argument('mode',choices=['live','offline'])
    ap.add_argument('dataset')
    ap.add_argument('file')
    a=ap.parse_args()
    if a.action=='collect':collect(a.dataset,a.mode,a.file)
    else:print(json.dumps(grade(a.dataset,a.mode,a.file),sort_keys=True,indent=2))
