"""Fixed four-way model discrimination. No timestamps, request IDs, raw text or free-form errors."""
import argparse
import concurrent.futures as futures
import hashlib
import http.client
import json
import os
from pathlib import Path
import random
import re
import sys
import threading
import time
import unicodedata

import classifier

ROOT=Path(__file__).resolve().parent
HOSTS={'O':('api.minimax.cn','/v1/chat/completions','MINIMAX_API_KEY'),
       'S':('www.sophnet.com','/api/open-apis/v1/chat/completions','SOPHNET_API_KEY')}
PARAMS=dict(temperature=1,top_p=0.95,max_tokens=2048,reasoning_effort='max',stream=False)
ALPHABET='ABCDEFGHIJ'
LIMIT=2**20


def raw(x):
    return json.dumps(x,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(',',':')).encode()


def bank():
    data=(ROOT/'items.json').read_bytes()
    if hashlib.sha256(data).hexdigest()!='1b0017b11f4a60d73f65d2d7b6610fa64728c2bad9a8bb0a7774106903f8702a':
        raise ValueError('bank changed')
    return {q['id']:q for q in json.loads(data)}


def request(q,m):
    prompt=q['prompt']
    if q['id'].startswith('B'):
        prompt+='\nReply only with the single uppercase letter of the correct answer (A-J).'
    if len(prompt.encode())>1500:
        raise ValueError('prompt length')
    return raw(dict(PARAMS,model='MiniMax-M'+m,messages=[dict(role='user',content=prompt)]))


def plan(provider,training=None):
    fit=training is None
    if fit and provider!='O':
        raise ValueError('reference only')
    qs=sorted(bank()) if fit else sorted(classifier.select(training))
    rng=random.Random(151 if fit else 312)
    seq=[]
    for rep in range(1,6 if fit else 13):
        order=qs[:]
        rng.shuffle(order)
        for i,q in enumerate(order):
            for m in ('34' if (rep+i)%2 else '43'):
                seq.append(dict(item=q,rep=rep,arm=provider+m))
    return seq


def sketch(q,text):
    if not isinstance(text,str):
        return None
    txt=re.sub(r'\A\s*<think>.*?</think>\s*','',text,count=1,flags=re.S).strip()
    if not txt or '<think>' in txt or '</think>' in txt:
        return None
    if q.startswith('B'):
        m=re.fullmatch(r'(?:\*\*([A-J])\*\*|([A-J]))[.。]?',txt)
        return [int(c==(m[1] or m[2])) for c in ALPHABET] if m else None
    txt=unicodedata.normalize('NFKC',txt).casefold()
    txt='^'+' '.join(txt.split())[:512]+'$'
    features=[0]*256
    for j in range(len(txt)-2):
        features[hashlib.sha256(txt[j:j+3].encode()).digest()[0]]+=1
    return features


def post(provider,body,key):
    host,path,_=HOSTS[provider]
    conn=http.client.HTTPSConnection(host,timeout=210)
    try:
        conn.request('POST',path,body,headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
        with conn.getresponse() as response:
            data=response.read(LIMIT+1)
            if response.length or len(data)>LIMIT:
                raise ValueError('size')
            return response.status,data
    finally:
        conn.close()


def sample(job,q,mode,key):
    r=dict(job,state='transport',features=None,http=None,prompt_tokens=None,completion_tokens=None)
    provider,model=job['arm']
    try:
        if mode=='live' and key:
            status,b=post(provider,request(q,model),key)
        elif mode=='offline':
            txt=('A' if model=='3' else 'B') if q['id'].startswith('B') else ('Moonlight.' if model=='3' else 'Rain.')
            status,b=200,raw(dict(model='MiniMax-M'+model,usage=dict(prompt_tokens=25,completion_tokens=10),
                            choices=[dict(finish_reason='stop',message=dict(content=txt))]))
        else:
            raise ValueError('mode')
        r.update(http=status,state='http')
        if status!=200:
            return r
        r['state']='invalid'
        obj=json.loads(b)
        if obj.get('error') or (obj.get('base_resp') or {}).get('status_code') not in (None,0,'0'):
            return r
        if obj.get('model')!='MiniMax-M'+model:
            r['state']='mismatch'
            return r
        for f in ['prompt_tokens','completion_tokens']:
            x=obj['usage'][f]
            if type(x)!=int or not 0<=x<=(4096 if f=='prompt_tokens' else 2048):
                return r
            r[f]=x
        one,=obj['choices']
        if one['finish_reason']=='length':
            r['state']='length'
        elif one['finish_reason']=='stop' and not one['message'].get('tool_calls'):
            text=one['message'].get('content')
            if key and key in (text or ''):
                return r
            r['features']=sketch(q['id'],text)
            r['state']='ok' if r['features'] else 'unscored'
    except Exception:
        pass
    return r


def validate(path,provider,training=None,complete=True):
    jobs=plan(provider,training)
    records=[]
    lines=path.read_bytes().splitlines(keepends=True)
    if len(lines)>len(jobs) or not lines or complete and len(lines)!=len(jobs):
        raise ValueError('wrong count')
    for j,line in zip(jobs,lines):
        r=json.loads(line)
        if set(r)!=set(j)|{'state','features','http','prompt_tokens','completion_tokens'} or raw(r)+b'\n'!=line:
            raise ValueError('schema')
        if any(type(r[k])!=type(v) or r[k]!=v for k,v in j.items()):
            raise ValueError('ordering')
        if r['state'] not in ('ok','length','unscored','invalid','http','mismatch','transport'):
            raise ValueError('state')
        for k,hi in [('http',599),('prompt_tokens',4096),('completion_tokens',2048)]:
            if r[k] is not None and (type(r[k])!=int or not 0<=r[k]<=hi):
                raise ValueError('range')
        if r['state'] in ('ok','length','unscored') and (r['http']!=200 or None in (r['prompt_tokens'],r['completion_tokens'])):
            raise ValueError('missing usage')
        f=r['features']
        if r['state']=='ok':
            choice=r['item'].startswith('B')
            if not isinstance(f,list) or len(f)!=(10 if choice else 256) or any(type(x)!=int or x<0 for x in f) or not 1<=sum(f)<=(1 if choice else 512):
                raise ValueError('bad features')
        elif f is not None:
            raise ValueError('unexpected feature')
        records.append(r)
    return records


def collect(mode,provider,dest,training=None):
    key=None
    if mode=='live':
        key=os.environ.get(HOSTS[provider][2])
        if not key or (os.getenv('GITHUB_ACTIONS'),os.getenv('GITHUB_REF'),os.getenv('GITHUB_RUN_NUMBER'),os.getenv('GITHUB_RUN_ATTEMPT'))!=('true','refs/heads/main','2','1'):
            raise ValueError('requires approved run')
    jobs=plan(provider,training)
    pool=bank()
    stopped=threading.Event()
    lock=threading.Lock()
    last=[0.0]
    errors=[0]
    def run(j):
        with lock:
            if stopped.is_set():return None
            if mode=='live':
                time.sleep(max(0,last[0]+0.7-time.monotonic()))
                last[0]=time.monotonic()
        r=sample(j,pool[j['item']],mode,key)
        with lock:
            if r['state'] not in ('ok','length','unscored'):
                errors[0]+=1
            if errors[0]>=4 or r['state'] in ('invalid','mismatch') or r['http'] in (401,402,403,429):
                stopped.set()
        return r
    with dest.open('xb') as fp,futures.ThreadPoolExecutor(max_workers=6) as ex:
        for row in ex.map(run,jobs):
            if row is not None:
                fp.write(raw(row)+b'\n')
                fp.flush()
    return int(stopped.is_set())


if __name__=='__main__':
    p=argparse.ArgumentParser(allow_abbrev=False)
    p.add_argument('mode',choices=('live','offline'))
    p.add_argument('phase',choices=('fit','O','S'))
    p.add_argument('--verify',action='store_true')
    args=p.parse_args()
    arm='O' if args.phase=='fit' else args.phase
    folder=Path(args.mode)
    folder.mkdir(exist_ok=True)
    dest=folder/(args.phase+'.jsonl')
    training=None if args.phase=='fit' else validate(folder/'fit.jsonl','O')
    if args.verify:
        checked=validate(dest,arm,training)
        if training is None:
            print('Selected',classifier.select(checked))
    else:
        sys.exit(collect(args.mode,arm,dest,training))
