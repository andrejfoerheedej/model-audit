"""Descriptive review of the signed holdout, separate from model classification."""
import sys
import json
from pathlib import Path
from collections import Counter,defaultdict

d=Path(sys.argv[1])/'live'
groups=defaultdict(list)
for source in 'OS':
    rows=list(map(json.loads,(d/(source+'.jsonl')).read_bytes().splitlines()))
    if len(rows)!=192:raise ValueError('wrong sample count')
    for r in rows:
        if r['arm'][0]!=source or r['http']!=200 or not isinstance(r['prompt_tokens'],int):
            raise ValueError('invalid attempt')
        groups[r['item'],r['arm']].append(r['prompt_tokens'])
topics=sorted({q for q,arm in groups})
if len(topics)!=8 or any(len(groups[q,k])!=12 for q in topics for k in ('O3','S3','O4','S4')):
    raise ValueError('expected 8x4x12')
print('# 同题输入计数复核\n')
print('这是对独立盲测留出批次的事后观察。未使用这些计数预测模型。每格表示输入 token 数 × 频数，每题每路各 12 次。\n')
print('|题目|原厂 M3|SophNet M3|原厂 M4|SophNet M4|\n|---|---|---|---|---|')
def counts(xs):
    return '，'.join(f'{v} × {n}' for v,n in sorted(Counter(xs).items()))
for q in topics:
    print('|'+q+'|'+'|'.join(counts(groups[q,k]) for k in ('O3','S3','O4','S4'))+'|')
print()
for k,name in [('O3','原厂 M3'),('S3','SophNet M3'),('O4','原厂 M4'),('S4','SophNet M4')]:
    above=sum(x>=1000 for q in topics for x in groups[q,k])
    both=sum(min(groups[q,k])<1000<=max(groups[q,k]) for q in topics)
    print(f'- {name} 输入计数达到 1,000 的有 {above}/96 次，跨越该分界的题目有 {both}/8 道。')
print('\n该分界为描述性划分。接口返回的输入计数不能直接视为实际扣费，也不能判定模型来源。')
