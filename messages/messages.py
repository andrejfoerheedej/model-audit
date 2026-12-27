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
from measure import HOSTS, raw, sketch
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'confirm'))
from collect import question, plan
import http.client


def request(q,model):
    return raw(dict(model='MiniMax-M'+model,stream=False,max_tokens=2048,
                    output_config={'effort':'max'},temperature=1,top_p=0.95,
                    messages=[dict(role='user',content=q['prompt']+'\nReply only with the single uppercase letter of the correct answer (A-J).')]))


def post(side,body,key):
    if side=='O':
        host,path,auth='api.minimax.cn','/anthropic/v1/messages',{'Authorization':'Bearer '+key}
    elif side=='S':
        host,path,auth='www.sophnet.com','/api/open-apis/anthropic/v1/messages',{'x-api-key':key}
    else:
        raise ValueError('unknown side')
    conn=http.client.HTTPSConnection(host,timeout=210)
    try:
        conn.request('POST',path,body,headers={'Content-Type':'application/json','anthropic-version':'2023-06-01',**auth})
        with conn.getresponse() as res:
            b=res.read(1048577)
            if res.length or len(b)>1048576:raise ValueError('length')
            return res.status,b
    finally:
        conn.close()


def one(j,mode,key):
    provider,m=j['arm']
    q=question(j['item'],j['variant'])
    out=dict(j,echo=None,state='transport',answer=None,http=None,prompt_tokens=None,completion_tokens=None)
    try:
        if mode=='offline':
            letter=('A' if j['item']=='B01' else 'C') if m=='4' else ('E' if j['item']=='B01' else 'D')
            if j['variant']=='reversed':
                letter=chr(139-ord(letter))
            code,b=200,raw(dict(model='MiniMax-M'+m,content=[dict(type='text',text=letter)],
                                stop_reason='end_turn',usage=dict(input_tokens=111,output_tokens=10)))
        elif mode=='live' and key:
            code,b=post(provider,request(q,m),key)
        else:
            raise ValueError('mode')
        out.update(http=code,state='http')
        if code!=200:
            return out
        out['state']='invalid'
        obj=json.loads(b)
        echo=obj.get('model')
        out['echo']=echo if echo in ('MiniMax-M3','MiniMax-M4','minimax-m3','minimax-m4') else 'other'
        if obj.get('error') or (obj.get('base_resp') or {}).get('status_code') not in (None,'0',0):
            return out
        for k,name,upper in [('prompt_tokens','input_tokens',4096),('completion_tokens','output_tokens',2048)]:
            x=obj['usage'][name]
            if type(x)!=int or not 0<=x<=upper:return out
            out[k]=x
        if out['echo'].lower()!='minimax-m'+m:
            out['state']='mismatch'
        elif obj['stop_reason']=='max_tokens':
            out['state']='length'
        elif obj['stop_reason'] in ('end_turn','stop_sequence'):
            texts=[x['text'] for x in obj['content'] if x.get('type')=='text']
            v=sketch(j['item'],texts[0]) if len(texts)==1 else None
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
            if row['state'] not in ('ok','length','unscored','mismatch'):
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
        if set(r)!=set(j)|{'echo','answer','state','http','prompt_tokens','completion_tokens'} or raw(r)+b'\n'!=line:
            raise ValueError('schema')
        if any(r[k]!=v or type(r[k])!=type(v) for k,v in j.items()):
            raise ValueError('order')
        if r['state'] not in ('transport','http','invalid','length','unscored','ok','mismatch'):
            raise ValueError('category')
        for k,upper in [('http',599),('prompt_tokens',4096),('completion_tokens',2048)]:
            if r[k] is not None and (type(r[k])!=int or not 0<=r[k]<=upper):
                raise ValueError('range')
        if r['echo'] not in (None,'MiniMax-M3','MiniMax-M4','minimax-m3','minimax-m4','other'):
            raise ValueError('unexpected label')
        if r['state']=='ok':
            if not r['echo'] or r['echo'].lower()!='minimax-m'+r['arm'][-1]:
                raise ValueError('unmatched echo')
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
