# 算能，同一道题，为什么有时算 473 个 token，有时算 1,578 个？

**同一个 M3 请求，原样发送 12 次。** MiniMax 原厂每次都报 473 个输入 token。SophNet 一次报 473，另 11 次报 1,563–1,578。换成 M4，两端 24 次均报 473。[逐题计量表](evidence/inputs.md)

| 证据 | 真实运行 | 签名产物 |
|---|---|---|
| [四路盲测 · 744 次](evidence/holdout.md) | [Actions](https://github.com/andrejfoerheedej/model-audit/actions/runs/52130419823) | [下载并验签](https://github.com/andrejfoerheedej/model-audit/releases/tag/holdout-v1) |
| [两题复验 · 288 次](evidence/confirmation.md) | [Actions](https://github.com/andrejfoerheedej/model-audit/actions/runs/52133063384) | [下载并验签](https://github.com/andrejfoerheedej/model-audit/releases/tag/confirm-v1) |
| [Messages 复验 · 288 次](evidence/messages.md) | [Actions](https://github.com/andrejfoerheedej/model-audit/actions/runs/52134674753) | [下载并验签](https://github.com/andrejfoerheedej/model-audit/releases/tag/messages-v1) |
| [型号拼写与精简参数 · 384 次](evidence/spelling.md) | [Actions](https://github.com/andrejfoerheedej/model-audit/actions/runs/52135896348) | [下载并验签](https://github.com/andrejfoerheedej/model-audit/releases/tag/spelling-v1) |

[一键验签与复算](evidence/README.md) · [事先判据](blind/METHOD.md) · [复验方案](confirm/PLAN.md) · [早期匿名汇总](audit/summary.md)（早期仅有[复算签名](https://github.com/andrejfoerheedej/model-audit/releases/tag/aggregate-v1)）

在仓库根目录运行 `bash evidence/verify-all.sh` 即可下载并核验签名包。不会调用模型。

## M4 有没有被换成 M3？

**四轮实测均未取得支持换模的强证据。** 第一轮，分类器把原厂 M4 的 13/96、平台 M4 的 15/96 判成 M3，差异不显著。它对平台 M3 也只认出 13/96，不能把投票当作换模比例。

两题复验加入了选项倒序。平台 M4 与原厂 M4 在 Chat 和 Messages 上分别 **72/72 同选**。再按标准拼写和全小写分组复验，每组 48/48 同选。这些是同两道题的重复采样，不能排除其他时间、接口或请求出现过降级。

## AIME 2025 全量成绩

只请求 SophNet MiniMax-M4，按最终整数精确判分，AIME I 和 II 各 **15/15**，全 30 题有效，无 429 重试。公开题可能进入训练数据，未找到 MiniMax 同口径官方分数。此项不能用来认定模型身份。

[判分与题库版本](aime/README.md) · [实测运行](https://github.com/andrejfoerheedej/model-audit/actions/runs/52236062512) · [下载原始签名产物](https://github.com/andrejfoerheedej/model-audit/releases/tag/aime-2025-v1)

## 输入计量与回答为什么一起变？

第一轮的 8 道留出题，平台 M3 每题都出现两档输入计数。第二轮平台 M3 低计数的 13 次中有 8 次选了原厂 M3 的特征答案，高计数的 59 次中一次也没有。低计数都集中在前半段。[分题对照](evidence/strata.md)

换用 Messages，B01 上的原厂 M3、M4 分别稳定选择不同答案。**平台 M3 低计数组 28/28 与原厂 M3 同选，高计数组 8/8 与原厂 M4 同选。** 高计数只出现在后半段。另一题没有区分度。[查看分组结果](evidence/messages.md)

最后一轮，同样请求 M3，原厂 96 次中有 81 次选出预设 M3 特征答案，平台只有 1 次。这里最需要解释的是 **M3 的交付和计量**。

计数分层起于事后观察。模板、缓存和时段都可能影响结果。同选不能证明用了同一模型，未核对实际账单也无法认定多收费。

**请算能公开说明多出的输入 token 来自哪里，用户是否为此付费。模型版本与降级记录如何逐笔核验？如查实交付或计费有误，请公告影响范围并主动退赔。**
