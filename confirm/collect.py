"""Collect pre-registered original and reversed answer distributions, without trace identifiers."""
from pathlib import Path
import sys
import json
import argparse
import os
import random
import re
import time
import threading
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'blind'))
from measure import HOSTS, bank, post, raw, request, sketch

def question(item,variant):
    q=bank()[item].copy()
    if variant=='reversed':
        lines=q['prompt'].splitlines()
        opts=lines[-10:]
        if not all(s.startswith(chr(65+i)+'. ') for i,s in enumerate(opts)):
            raise ValueError('option order')
        q['prompt']='\n'.join(lines[:-10]+[chr(65+i)+'. '+s[3:] for i,s in enumerate(opts[::-1])])
    return q


def plan(provider):
    rng=random.Random(83561)
    out=[]
    for block in range(2):
        work=[(item,v,block*n+i+1) for v,n in [('original',12),('reversed',6)]
              for item in ('B01','B03') for i in range(n)]
        rng.shuffle(work)
        for i,(item,v,r) in enumerate(work):
            for m in ('34' if i%2 else '43'):
                out.append(dict(arm=provider+m,item=item,variant=v,rep=r))
    return out


def one(j,mode,key):
    provider,m=j['arm']
    q=question(j['item'],j['variant'])
    out=dict(j,state='transport',answer=None,http=None,prompt_tokens=None,completion_tokens=None)
    try:
        if mode=='offline':
            letter=('A' if j['item']=='B01' else 'C') if m=='4' else ('E' if j['item']=='B01' else 'D')
            if j['variant']=='reversed':
                letter=chr(139-ord(letter))
            code,b=200,raw(dict(model='MiniMax-M'+m,choices=[dict(finish_reason='stop',message=dict(content=letter))],
                                usage=dict(prompt_tokens=111,completion_tokens=10)))
        elif mode=='live' and key:
            code,b=post(provider,request(q,m),key)
        else:
            raise ValueError('mode')
        out.update(http=code,state='http')
        if code!=200:
            return out
        out['state']='invalid'
        obj=json.loads(b)
        if (obj.get('model')!='MiniMax-M'+m or obj.get('error') or
                (obj.get('base_resp') or {}).get('status_code') not in (None,'0',0)):
            return out
        for k,upper in (('prompt_tokens',4096),('completion_tokens',2048)):
            x=obj['usage'][k]
            if type(x)!=int or not 0<=x<=upper:
                return out
            out[k]=x
        choice,=obj['choices']
        if choice['finish_reason']=='length':
            out['state']='length'
        elif choice['finish_reason']=='stop' and not choice['message'].get('tool_calls'):
            v=sketch(j['item'],choice['message'].get('content'))
            if v:
                out.update(state='ok',answer=chr(65+v.index(1)))
            else:
                out['state']='unscored'
    except Exception:
        pass
    return out


def collect(mode,p,dest):
    key=None
    if mode=='live':
        if tuple(os.getenv(k) for k in ('GITHUB_ACTIONS','GITHUB_RUN_NUMBER','GITHUB_RUN_ATTEMPT','GITHUB_REF'))!=('true','2','1','refs/heads/main'):
            raise ValueError('only first approved attempt')
        key=os.environ[HOSTS[p][2]]
        if not key: raise ValueError('missing key')
    jobs=plan(p)
    lock=threading.Lock()
    last=[0.]
    errors=[0]
    stop=threading.Event()
    def run(j):
        with lock:
            if stop.is_set():return None
            if mode=='live':
                time.sleep(max(0,last[0]+.8-time.monotonic()))
                last[0]=time.monotonic()
        row=one(j,mode,key)
        with lock:
            if row['state'] not in ('ok','length','unscored'):
                errors[0]+=1
            if errors[0]>=4 or row['state']=='invalid' or row['http'] in (401,402,403,429):
                stop.set()
        return row
    with dest.open('xb') as fp,ThreadPoolExecutor(max_workers=6) as pool:
        for start in (0,72):
            for row in pool.map(run,jobs[start:start+72]):
                if row is None:continue
                fp.write(raw(row)+b'\n')
                fp.flush()
            if stop.is_set():return 1
    return 0


def check(path,p):
    data=path.read_bytes().splitlines(keepends=True)
    rows=[]
    for line,j in zip(data,plan(p),strict=True):
        r=json.loads(line)
        if set(r)!=set(j)|{'answer','state','http','prompt_tokens','completion_tokens'} or raw(r)+b'\n'!=line:
            raise ValueError('schema')
        if any(r[k]!=v or type(r[k])!=type(v) for k,v in j.items()):
            raise ValueError('order')
        if r['state'] not in ('transport','http','invalid','length','unscored','ok'):
            raise ValueError('category')
        for k,upper in [('http',599),('prompt_tokens',4096),('completion_tokens',2048)]:
            if r[k] is not None and (type(r[k])!=int or not 0<=r[k]<=upper):
                raise ValueError('range')
        if r['state']=='ok':
            if r['http']!=200 or r['answer'] not in list('ABCDEFGHIJ') or None in (r['prompt_tokens'],r['completion_tokens']):
                raise ValueError('bad answer')
        elif r['answer'] is not None:
            raise ValueError('unexpected answer')
        rows.append(r)
    return rows


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('mode',choices=('live','offline'))
    ap.add_argument('provider',choices=('O','S'))
    ap.add_argument('--verify',action='store_true')
    a=ap.parse_args()
    dest=Path(a.mode)
    dest.mkdir(exist_ok=True)
    f=dest/(a.provider+'.jsonl')
    if a.verify:check(f,a.provider)
    else:sys.exit(collect(a.mode,a.provider,f))
