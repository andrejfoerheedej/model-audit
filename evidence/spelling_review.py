"""Read only records with allowlisted, normalized fields. Requires verified input."""
from collections import Counter
from pathlib import Path
import json,sys

folder=Path(sys.argv[1])/'spelling'/'live'
rows=[json.loads(v) for p in ('O','S') for v in (folder/(p+'.jsonl')).read_bytes().splitlines()]
s=json.loads((folder/'results.json').read_bytes())
if s['mode']!='live' or len(rows)!=384: raise ValueError('wrong plan')
def p(x):return f'{x:.5g}' if x is not None else '—'
def vr(a):
    return f"{a['m3']}/{a['valid']}" if a['valid'] else '—'
print('# 型号大小写与精简参数对照\n')
print('[预设方案](../spelling/PLAN.md) · [工作流](https://github.com/andrejfoerheedej/model-audit/actions/runs/52135896348) · [签名包](https://github.com/andrejfoerheedej/model-audit/releases/tag/spelling-v1)\n')
print('本次测试仅发送模型名、非流式标志、单条消息和 4,096 的输出上限。比较的是最终选择，不按推理用量判定型号。原厂与平台简称 O 和 S。B01 选 E、B03 选 D 为预设 M3 特征。奇偶轮选项顺序不同，判分时已按语义还原。\n')
print('计划槽位 384 个。实际尝试 '+str(sum(x['state']!='skipped' for x in rows))+' 次，有效回答 '+str(sum(x['state']=='ok' for x in rows))+' 次。未发送的槽位和拒绝不计入命中率。\n')
for style,label in [('canonical','标准拼写'),('lower','全小写')]:
    z=s[style]
    print('## '+label+'\n')
    print('|目标|尝试|有效|拒绝|截断|回显异常|未发|\n|---|---:|---:|---:|---:|---:|---:|')
    for k in ('O3','O4','S3','S4'):
        vals=[v for v in rows if v['spelling']==style and v['arm']==k]
        c=Counter(r['state'] for r in vals)
        print('|'+k+'|'+'|'.join(str(n) for n in [len(vals)-c['skipped'],c['ok'],c['refused'],c['length'],c['mismatch'],c['skipped']])+'|')
    print('\n每格表示 M3 特征选择数 / 有效数。最后两列只比较同题同轮两端都有效的 M4 答案。\n')
    print('|题目|原厂 M3|原厂 M4|平台 M3|平台 M4|两端 M4 同选|单侧 Holm p|\n|---|---|---|---|---|---|---|')
    for item in ('B01','B03'):
        a=z['per_item'][item]
        byarm={k:{v['rep']:v['answer'] for v in rows if v['spelling']==style and v['arm']==k and v['item']==item and v['state']=='ok'} for k in ('S4','O4')}
        ix=set(byarm['S4'])&set(byarm['O4'])
        n=sum(byarm['S4'][i]==byarm['O4'][i] for i in ix)
        if len(ix)!=a['paired']['valid']:raise ValueError('pair mismatch')
        print('|'+item+'|'+'|'.join(vr(a['arms'][k]) for k in ('O3','O4','S3','S4'))+'|'+(f'{n}/{len(ix)}' if ix else '—')+'|'+p(a['paired']['p_holm'])+'|')
    print(f"\n预设条件中 {len(z['failed_gates'])}/{len(z['gates'])} 项未通过。缺失的比较不作显著性判断。\n")
print('型号拼写只在本批内部比较。早先实验的输出预算、参数及时间与本批不同，不能将所有跨批差异归因于大小写。任何拒绝、缺答或回显均不独立证明后台权重。')
