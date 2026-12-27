# 算能，同一道题，为什么有时算 473 个 token，有时算 1,578 个？

**同一个 M3 请求，原样发送 12 次。** MiniMax 原厂每次都报 473 个输入 token。SophNet 一次报 473，另 11 次报 1,563–1,578。换成 M4，两端 24 次均报 473。[逐题计量表](evidence/inputs.md)

| 证据 | 真实运行 | 签名产物 |
|---|---|---|
| [四路盲测 · 744 次](evidence/holdout.md) | [Actions](https://github.com/andrejfoerheedej/model-audit/actions/runs/52130419823) | [下载并验签](https://github.com/andrejfoerheedej/model-audit/releases/tag/holdout-v1) |
| [两题复验 · 288 次](evidence/confirmation.md) | [Actions](https://github.com/andrejfoerheedej/model-audit/actions/runs/52133063384) | [下载并验签](https://github.com/andrejfoerheedej/model-audit/releases/tag/confirm-v1) |

[独立复核指南](evidence/README.md) · [事先判据](blind/METHOD.md) · [复验方案](confirm/PLAN.md) · [早期匿名汇总](audit/summary.md)（早期仅有[复算签名](https://github.com/andrejfoerheedej/model-audit/releases/tag/aggregate-v1)）

## M4 有没有被换成 M3？

**两轮实测都没有取得支持换模的强证据。** 第一轮，分类器把原厂 M4 的 13/96、平台 M4 的 15/96 判成 M3，差异不显著。它对平台 M3 也只认出 13/96，不能把投票当作换模比例。

第二轮只测两道题，加入选项倒序。平台 M4 与原厂 M4 的 **72 对回答逐次同选**。这不能排除其他时间、接口或请求出现过降级。

## 输入计量与回答为什么一起变？

第一轮的 8 道留出题，平台 M3 每题都出现两档输入计数。第二轮平台 M3 低计数的 13 次中有 8 次选了原厂 M3 的特征答案，高计数的 59 次中一次也没有。低计数都集中在前半段。[分题对照](evidence/strata.md)

这是事后观察。模板、缓存和时段都可能影响结果。未核对实际账单，无法认定多收费。

**请算能公开说明多出的输入 token 来自哪里，用户是否为此付费。模型版本与降级记录如何逐笔核验？如查实交付或计费有误，请公告影响范围并主动退赔。**
