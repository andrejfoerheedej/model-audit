"""Fixed casing comparison. Delivery metadata is intentionally excluded."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'confirm'))
from collect import question, HOSTS, raw, sketch, post
from concurrent.futures import ThreadPoolExecutor
import json, time, threading, os, argparse, random

LABELS=('MiniMax-M3','MiniMax-M4','minimax-m3','minimax-m4')
STATES=('skipped','transport','http','refused','invalid','mismatch','length','unscored','ok')


def label(job):
    m='MiniMax-M'+job['arm'][-1]
    return m if job['spelling']=='canonical' else m.lower()


def schedule(side):
    rng=random.Random(4319)
    jobs=[]
    for rep in range(1,25):
        group=[dict(item=item,arm=side+number,spelling=style,rep=rep,
                    variant='original' if rep%2 else 'reversed')
               for item in ('B01','B03') for number in '34' for style in ('canonical','lower')]
        rng.shuffle(group)
        jobs.extend(group)
    return jobs


def body(j):
    q=question(j['item'],j['variant'])
    msg=q['prompt']+'\nReply only with the single uppercase letter of the correct answer (A-J).'
    return raw(dict(model=label(j),stream=False,messages=[dict(role='user',content=msg)],max_tokens=4096))


def blank(j):
    return dict(j,http=None,echo=None,state='skipped',prompt_tokens=None,completion_tokens=None,answer=None)


def attempt(j,mode,key):
    r=blank(j)
    r['state']='transport'
    try:
        if mode=='offline':
            text={'B01':'A','B03':'C'}[j['item']]
            if j['variant']=='reversed': text=chr(139-ord(text))
            status,buf=200,raw(dict(model=label(j),choices=[dict(finish_reason='stop',message=dict(content=text))],
                                     usage=dict(prompt_tokens=300,completion_tokens=17)))
        elif mode=='live' and key:
            status,buf=post(j['arm'][0],body(j),key)
        else:raise ValueError('mode')
        r.update(http=status,state='http')
        if status in (400,404,422):
            r['state']='refused'
        if status!=200:return r
        r['state']='invalid'
        data=json.loads(buf)
        if str((data.get('base_resp') or {}).get('status_code'))=='2013':
            r['state']='refused'
            return r
        if data.get('error') or (data.get('base_resp') or {}).get('status_code') not in (None,0,'0'):
            return r
        r['echo']=data['model'] if data.get('model') in LABELS else 'other'
        if r['echo'].lower()!=label(j).lower():
            r['state']='mismatch'
            return r
        for field in ('prompt_tokens','completion_tokens'):
            x=data['usage'][field]
            if type(x)!=int or not 0<=x<=4096:return r
            r[field]=x
        choice,=data['choices']
        if choice['finish_reason']=='length': r['state']='length'
        elif choice['finish_reason']=='stop' and not choice['message'].get('tool_calls'):
            a=sketch(j['item'],choice['message'].get('content'))
            if a:r.update(state='ok',answer=chr(65+a.index(1)))
            else:r['state']='unscored'
    except Exception:
        pass
    return r


def run(side,mode,dest):
    key=None
    if mode=='live':
        if tuple(os.getenv(x) for x in ('GITHUB_ACTIONS','GITHUB_RUN_NUMBER','GITHUB_RUN_ATTEMPT','GITHUB_REF'))!=('true','2','1','refs/heads/main'):
            raise ValueError('first approved attempt only')
        key=os.environ[HOSTS[side][2]]
        if not key:raise ValueError('missing credential')
    lock=threading.Lock()
    banned=set()
    last=[0.]
    failures=[0]
    stop=threading.Event()
    def work(job):
        with lock:
            if stop.is_set() or label(job) in banned:return blank(job)
            if mode=='live':
                time.sleep(max(0,last[0]+.8-time.monotonic()))
                last[0]=time.monotonic()
        r=attempt(job,mode,key)
        with lock:
            if r['state']=='refused':banned.add(label(job))
            if r['state'] in ('http','transport','invalid'):failures[0]+=1
            if failures[0]>=4 or r['state']=='invalid' or r['http'] in (401,402,403,429):
                stop.set()
        return r
    with dest.open('xb') as fp,ThreadPoolExecutor(6) as ex:
        jobs=schedule(side)
        for group in (jobs[:96],jobs[96:]):
            for row in ex.map(work,group):
                fp.write(raw(row)+b'\n')
                fp.flush()


def validate(side,path):
    rows=[]
    for line,j in zip(path.read_bytes().splitlines(keepends=True),schedule(side),strict=True):
        r=json.loads(line)
        if (raw(r)+b'\n'!=line or r.keys()!=blank(j).keys() or any(type(r[k])!=type(v) or r[k]!=v for k,v in j.items())
            or r['state'] not in STATES or r['echo'] not in (*LABELS,None,'other')):
            raise ValueError('schema')
        for k,hi in [('http',599),('prompt_tokens',4096),('completion_tokens',4096)]:
            if r[k] is not None and (type(r[k])!=int or not 0<=r[k]<=hi):raise ValueError('range')
        if r['state']=='ok':
            if (r['answer'] not in list('ABCDEFGHIJ') or r['http']!=200 or None in (r['prompt_tokens'],r['completion_tokens'])
                or (r['echo'] or '').lower()!=label(j).lower()):
                raise ValueError('answer')
        elif r['answer'] is not None:raise ValueError('unexpected answer')
        if r['state']=='skipped' and r!=blank(j):raise ValueError('skip')
        rows.append(r)
    return rows


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('mode',choices=['live','offline'])
    ap.add_argument('side',choices=['O','S'])
    ap.add_argument('--verify',action='store_true')
    args=ap.parse_args()
    folder=Path(args.mode)
    folder.mkdir(exist_ok=True)
    path=folder/(args.side+'.jsonl')
    if args.verify: validate(args.side,path)
    else: run(args.side,args.mode,path)
