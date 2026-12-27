"""Report descriptive Messages counts after verifying the signed data and score file."""
from pathlib import Path
from collections import Counter
import json,sys

folder=Path(sys.argv[1])/'messages'/'live'
data=sum((list(map(json.loads,(folder/(p+'.jsonl')).read_bytes().splitlines())) for p in 'OS'),[])
results=json.loads((folder/'results.json').read_bytes())
if results['mode']!='live' or len(data)!=288:raise ValueError('not a complete set of attempts')
print('# Messages 对照复验\n')
print('[采样计划](../messages/PLAN.md) · [真实运行](https://github.com/andrejfoerheedej/model-audit/actions/runs/52134674753) · [实测签名](https://github.com/andrejfoerheedej/model-audit/releases/tag/messages-v1)\n')
print('仅限两道题，与 Chat 批次分开判定。原题每路每题 24 次，倒序每路每题 12 次。下表是特征选择次数 / 有效回答数，包含倒序的语义还原。B01 的 E 和 B03 的 D 代表原厂历史样本的 M3 特征选择，不代表识别出实际型号。\n')
print('|题目|顺序|原厂 M3|原厂 M4|平台 M3|平台 M4|跨端 M4 同选 / 可配对|\n|---|---|---|---|---|---|---|')
match=paired=0
for q in ('B01','B03'):
    for v in ('original','reversed'):
        z=(results if v=='original' else results[v])['per_item'][q]
        outcome={}
        for arm in ('O4','S4'):
            outcome[arm]={r['rep']:r['answer'] for r in data if r['item']==q and r['arm']==arm and r['variant']==v and r['state']=='ok'}
        ix=set(outcome['O4'])&set(outcome['S4'])
        m=sum(outcome['O4'][i]==outcome['S4'][i] for i in ix)
        match+=m
        paired+=len(ix)
        def rate(x):return str(x['m3'])+'/'+str(x['valid'])
        print('|'+q+'|'+('原序' if v=='original' else '倒序')+'|'+'|'.join(rate(z['arms'][a]) for a in ['O3','O4','S3','S4'])+f'|{m}/{len(ix)}|')
print(f"\nM4 跨端同选 {match}/{paired}。预设条件有 {len(results['failed_gates'])}/{len(results['gates'])} 项未通过。详情见签名包 messages/live/results.json。\n")
for arm in ('O3','O4','S3','S4'):
    a=[r for r in data if r['arm']==arm]
    same=sum((r['echo'] or '').lower()=='minimax-m'+arm[-1] for r in a)
    print(f"- {arm} 型号回显一致 {same}/{len(a)}，状态 "+'、'.join(f'{k} {n}' for k,n in sorted(Counter(r['state'] for r in a).items()))+'。')
print('\n## 平台 M3 的计量分层\n')
print('每格为 M3 特征选择次数 / 有效数。按接口报告 input_tokens 分组，未计入其他缓存字段。分组不参与换模判定，未核算费用。\n')
print('|题目|顺序|前后块|低于 1,000|至少 1,000|\n|---|---|---|---|---|')
for q in ('B01','B03'):
    for v in ('original','reversed'):
        for h in range(2):
            a=[r for r in data if r['item']==q and r['arm']=='S3' and r['state']=='ok' and r['variant']==v and (r['rep']>(12 if v=='original' else 6))==bool(h)]
            choice={'B01':'E','B03':'D'}[q]
            if v=='reversed':choice=chr(139-ord(choice))
            def cell(values):
                return f"{sum(r['answer']==choice for r in values)}/{len(values)}" if values else '—'
            print('|'+q+'|'+('原序' if v=='original' else '倒序')+'|'+str(h+1)+'|'+cell([r for r in a if r['prompt_tokens']<1000])+'|'+cell([r for r in a if r['prompt_tokens']>=1000])+'|')
print('\n模型回显、特征选择和输入计数均不能独立认证权重。采样覆盖当前公开接口，无法还原过去请求的具体路由。')
print('\n## B01 专项描述\n')
print('B01 在本批原厂两型号间具有区分度。下表按选项语义还原。B03 的两个官方型号没有区分度，不能据此辨别型号。\n')
print('|B01 分组|同选 E（倒序 F）|同选 A（倒序 J）|其他或无效|\n|---|---:|---:|---:|')
for label,arm,bucket in [('原厂 M3','O3',None),('原厂 M4','O4',None),('平台 M4','S4',None),('平台 M3 低计数','S3',False),('平台 M3 高计数','S3',True)]:
    vals=[r for r in data if r['item']=='B01' and r['arm']==arm and (bucket is None or (r['prompt_tokens']>=1000)==bucket)]
    def pick(letter):
        return sum(r['answer']==(letter if r['variant']=='original' else chr(139-ord(letter))) for r in vals)
    print(f"|{label}|{pick('E')}|{pick('A')}|{len(vals)-pick('A')-pick('E')}|")
print('\n平台 M3 的高计数请求全部在后半段。计量与答案的关联可能受时间、模板和缓存影响。分层只描述本次样本，不给出模型替换率。')
