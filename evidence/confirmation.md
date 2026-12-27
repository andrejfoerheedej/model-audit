# 两题独立复验

**没有取得支持平台 M4 混用 M3 的强行为证据。** 预先登记的 22 项条件有 11 项未通过。以下仅统计新采集的 288 次调用，均得到有效选项。

[事先判据](https://github.com/andrejfoerheedej/model-audit/blob/4760f6dc7849b46c02d576664740b431a90dbac4/confirm/PLAN.md) · [采样运行](https://github.com/andrejfoerheedej/model-audit/actions/runs/52133063384) · [验签命令](../confirm/VERIFY.md)

| 原题的 M3 特征选择 | 原厂 M3 | 原厂 M4 | SophNet M3 | SophNet M4 | M4 跨端配对增幅 | Holm p |
|---|---:|---:|---:|---:|---:|---:|
| B01 选 E | 21/24 | 0/24 | 4/24 | 0/24 | 0 个百分点 | 1 |
| B03 选 D | 16/24 | 0/24 | 2/24 | 0/24 | 0 个百分点 | 1 |

两道原题中，平台 M4 与官方 M4 都没有选出预设的 M3 特征答案。两块的单侧配对检验均为 p = 1。平台 M3 在两题均未达到 75% 阳性对照要求，官方 M3 在 B03 也未达到此要求。因此无法将此测试用于估算替换率。

换位对照还原选项后，平台 M4 与原厂 M4 仍为 24/24 同选。原题加倒序共 72 次仅涉及两道题，不能当作 72 道独立题目，也不能外推其他时间、协议或用户的交付情况。

另见 [M3 输入计数与回答关联](strata.md)。它属于事后分析，不参与上述判据。解压到 checked 目录后，在仓库根目录执行以下命令独立重算。

```bash
python3 -B evidence/verify_confirm.py checked live
python3 -B evidence/strata.py checked | cmp - evidence/strata.md
```
