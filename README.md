# 算能，同一道题，为什么有时算 473 个 token，有时算 1,578 个？

**同一个 M3 请求，原样发 12 次。** MiniMax 原厂 12 次均报 473 个输入 token。SophNet 一次报 473，另 11 次报 1,563–1,578。换成 M4，两端 24 次均报 473。[查看逐题频数](evidence/inputs.md)

[下载真实采样和签名](https://github.com/andrejfoerheedej/model-audit/releases/tag/holdout-v1) · [查看 Actions](https://github.com/andrejfoerheedej/model-audit/actions/runs/52130419823) · [独立复核指南](evidence/README.md)

## M4 有没有被换成 M3？

**没有取得支持换模的强证据。** 原厂 M4 自身有 13/96 个回答被判为 M3，SophNet M4 为 15/96，相差 2.1 个百分点，配对单侧 p = 0.377。分类器对 SophNet M3 也只认出 13/96，不能把分类票数当作换模比例。

先用 360 次原厂调用筛题，再用 384 次新回答盲测。[预设判据](blind/METHOD.md) · [全部结果与未通过项](evidence/holdout.md) · [两题独立复验](https://github.com/andrejfoerheedej/model-audit/actions/runs/52133063384)

## 多出的输入 token 由谁买单？

上述盲测的 8 道题里，SophNet M3 每题都出现了两档计数。96 次中有 79 次达到 1,000 个输入 token，原厂 M3 一次也没有。这是事后观察，未核对实际扣费。

早期同参实验也观察到类似现象。[匿名汇总](audit/summary.md) · [汇总复算签名](https://github.com/andrejfoerheedej/model-audit/releases/tag/aggregate-v1)。该签名只覆盖复算；上面的 744 次独立盲测另有采样签名。

**请算能说明计量差额的来源、实际收费方式，以及用户如何逐笔核验模型版本和降级记录。若查实交付或收费有误，请公告影响范围并主动退赔。**
