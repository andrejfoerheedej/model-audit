"""Exploratory, stratified counts after the planned two-item test. No network calls."""
from pathlib import Path
from fractions import Fraction
from math import comb
import json,sys

folder=Path(sys.argv[1])/'confirm'/'live'
labels={'B01':('E','A'),'B03':('D','C')}
def read(p):
    rows=[json.loads(l) for l in (folder/(p+'.jsonl')).read_bytes().splitlines()]
    if len(rows)!=144 or not all(r['state']=='ok' and r['http']==200 for r in rows):
        raise ValueError('expected 144 complete requests per side')
    data={}
    for r in rows:
        k=(r['item'],r['variant'],r['rep'],r['arm'][-1])
        if k in data or not r['arm'].startswith(p):
            raise ValueError('duplicate or unexpected arm')
        ans=r['answer']
        if r['variant']=='reversed':
            ans='JIHGFEDCBA'['ABCDEFGHIJ'.index(ans)]
        data[k]=(ans,r['prompt_tokens'])
    return data

o,s=read('O'),read('S')
if set(o)!=set(s):raise ValueError('mismatched observations')
print('# 选择与输入计数的关联（事后探索）\n')
print('下表为 M3 特征选择次数 / 有效数。倒序题已还原到原选项含义。M3 特征指 B01 选 E、B03 选 D；M4 特征指 B01 选 A、B03 选 C。分类只描述选项相似性。\n')
print('|题目|顺序|原厂 M3|原厂 M4|平台 M3|平台 M4|平台 M3 输入 < 1000|平台 M3 输入 ≥ 1000|')
print('|---|---|---:|---:|---:|---:|---:|---:|')
tail=Fraction(1)
blocked=Fraction(1)
low_counts=[0,0]
selected=[0,0]; totals=[0,0]; match=0
for item in labels:
    for variant in ('original','reversed'):
        reps=range(1,25 if variant=='original' else 13)
        def obs(src,model):
            return [src[item,variant,r,model] for r in reps]
        def count(v):return sum(x[0]==labels[item][0] for x in v)
        def ratio(v):return f'{count(v)}/{len(v)}' if v else '—'
        arms=[obs(d,m) for d in (o,s) for m in '34']
        match+=sum(x[0]==y[0] for x,y in zip(arms[1],arms[3]))
        lo=[x for x in arms[2] if x[1]<1000]
        hi=[x for x in arms[2] if x[1]>=1000]
        if any(x[0] not in labels[item] for x in arms[2]) or count(hi):
            raise ValueError('extreme-table formula applies only when all marked choices occur in low group')
        half=len(arms[2])//2
        for i,v in enumerate((arms[2][:half],arms[2][half:])):
            low=[x for x in v if x[1]<1000]
            low_counts[i]+=len(low)
            blocked*=Fraction(comb(len(low),count(low)),comb(len(v),count(low)))
        for i,v in enumerate((lo,hi)):
            selected[i]+=count(v)
            totals[i]+=len(v)
        tail*=Fraction(comb(len(lo),count(lo)),comb(len(arms[2]),count(lo)))
        print('|'+item+'|'+('原序' if variant=='original' else '倒序')+'|'+'|'.join(map(ratio,arms+[lo,hi]))+'|')
print(f'\n原厂 M4 与平台 M4 的逐题逐轮同选数为 {match}/72。平台 M3 低计数组的 M3 特征选择为 {selected[0]}/{totals[0]}，高计数组为 {selected[1]}/{totals[1]}。')
print(f'\n分题、分顺序固定边际计数，假设层内标签可交换。所有 M3 特征选择都落在低计数组，因此单侧超几何极端表概率为 {tail}（约 {float(tail):.4g}）。没有低计数样本的层对此计算不提供信息。')
print(f'\n低计数样本在前后两块分别有 {low_counts[0]} 次和 {low_counts[1]} 次。再按前后块分层，单侧极端表概率为 {blocked}（约 {float(blocked):.4g}）。后一块缺少低计数样本，无法独立复现这一关联。')
print('\n该关联在查看结果后提出，未对事后探索校正。重复请求、缓存和时段可能造成相关性。不能把这个数解释为模型替换概率，不能确定模板、计量规则、路由或底层权重。')
