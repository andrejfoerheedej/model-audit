# 如何核查证据

在仓库根目录运行 `bash evidence/verify-all.sh`。工具需要 Python 3.11+、Bash、curl、GitHub CLI 和可信签名根。使用本地留存文件可传入存放 ZIP 和签名的绝对目录。验签工具可能联网更新信任根。脚本核对五次运行与对应提交，四次是实测，一次是汇总复算。没有模型调用。通过表示材料和计算相符，不表示换模指控成立。


| 材料 | 能核对什么 | 不能据此断言什么 |
|---|---|---|
| [首次汇总复算](https://github.com/andrejfoerheedej/model-audit/releases/tag/aggregate-v1) | 匿名频数与相似度矩阵能否得出原统计值 | 原始调用的来源或后台权重 |
| [独立四路盲测](https://github.com/andrejfoerheedej/model-audit/releases/tag/holdout-v1) | 工作流、原厂校准、筛题、留出特征、计数及分类结果 | API 返回标签等于实际部署版本 |
| [两题 Chat 复验](confirmation.md) | 校正后的配对检验、22 项门槛、倒序对照 | 其他题目或时段的表现 |
| [Messages 跨协议复验](messages.md) | 两道题的选项、型号回显和输入分层 | 模型权重与实际扣费 |
| [型号拼写复验](spelling.md) | 大小写两组的 384 个槽位、拒绝、52 项门槛 | 所有配置下的调用效果 |
| [原厂与平台输入计数](inputs.md) | 每题的分布和同题计量波动 | 用户为所有报告的 token 实际支付了费用 |

## 复核四路独立盲测

先审阅[原始判据](../blind/METHOD.md)、[完整结果](holdout.md)和[独立复算脚本](verify_blind.py)。以下命令在仓库根目录执行，使用 Python 3.11+、GitHub CLI、curl 和 unzip。只下载公开材料，不调用模型服务，无需模型密钥。

```bash
set -euo pipefail
repo=andrejfoerheedej/model-audit
d=$(mktemp -d)
for f in comparison-live.zip comparison-live.sigstore.json; do
  curl -fsSL "https://github.com/$repo/releases/download/holdout-v1/$f" -o "$d/$f"
done
gh attestation verify "$d/comparison-live.zip" --repo "$repo" \
  --source-digest 607711bf84a2e6caa570fe99bea821835873e31e \
  --cert-identity "https://github.com/$repo/.github/workflows/blind.yml@refs/heads/main" \
  --deny-self-hosted-runners --bundle "$d/comparison-live.sigstore.json"
unzip -q "$d/comparison-live.zip" -d "$d/run"
python3 -B evidence/verify_blind.py "$d/run" live
python3 -B evidence/input_review.py "$d/run" | cmp - evidence/inputs.md
```

`verified: true` 表示内部统计与报告吻合。`all_gates: false` 表示没有满足预设的强证据门槛。两者可以同时成立。

## 复核两题独立复验

先审阅[原始判据](../confirm/PLAN.md)、[完整结果](confirmation.md)和[独立复算脚本](verify_confirm.py)。以下命令在仓库根目录执行，使用 Python 3.11+、GitHub CLI、curl 和 unzip。只下载公开材料，不调用模型服务，无需模型密钥。

```bash
set -euo pipefail
repo=andrejfoerheedej/model-audit
d=$(mktemp -d)
for f in confirmation-live.zip confirmation-live.sigstore.json; do
  curl -fsSL "https://github.com/$repo/releases/download/confirm-v1/$f" -o "$d/$f"
done
gh attestation verify "$d/confirmation-live.zip" --repo "$repo" \
  --source-digest 3ee4ae3e2a8c7494db5ad977dc3dea0c1a4c5f82 \
  --cert-identity "https://github.com/$repo/.github/workflows/confirm.yml@refs/heads/main" \
  --deny-self-hosted-runners --bundle "$d/confirmation-live.sigstore.json"
unzip -q "$d/confirmation-live.zip" -d "$d/run"
python3 -B evidence/verify_confirm.py "$d/run" live
python3 -B evidence/strata.py "$d/run" | cmp - evidence/strata.md
```

`verified: true` 表示内部统计与报告吻合。`all_gates: false` 表示没有满足预设的强证据门槛。两者可以同时成立。

## 复核 Messages 对照

先审阅[原始判据](../messages/PLAN.md)、[完整结果](messages.md)和[独立复算脚本](verify_confirm.py)。以下命令在仓库根目录执行，使用 Python 3.11+、GitHub CLI、curl 和 unzip。只下载公开材料，不调用模型服务，无需模型密钥。

```bash
set -euo pipefail
repo=andrejfoerheedej/model-audit
d=$(mktemp -d)
for f in messages-live.zip messages-live.sigstore.json; do
  curl -fsSL "https://github.com/$repo/releases/download/messages-v1/$f" -o "$d/$f"
done
gh attestation verify "$d/messages-live.zip" --repo "$repo" \
  --source-digest 13cc57549873e25b70abe9e4fbddc9528aebb97e \
  --cert-identity "https://github.com/$repo/.github/workflows/messages.yml@refs/heads/main" \
  --deny-self-hosted-runners --bundle "$d/messages-live.sigstore.json"
unzip -q "$d/messages-live.zip" -d "$d/run"
python3 -B evidence/verify_confirm.py "$d/run" live --messages
python3 -B evidence/messages_review.py "$d/run" | cmp - evidence/messages.md
```

`verified: true` 表示内部统计与报告吻合。`all_gates: false` 表示没有满足预设的强证据门槛。两者可以同时成立。

## 型号拼写与精简参数

[预设判据](../spelling/PLAN.md) · [逐组结果](spelling.md) · [签名与产物](https://github.com/andrejfoerheedej/model-audit/releases/tag/spelling-v1)

两种拼写和两道题构成四个主比较，统一进行 Holm 校正。用 [独立脚本](verify_spelling.py) 核对全部记录、调度、缺失处理与门槛。可运行本页顶部命令一次性复核。

## 数据保护与证据范围

只使用公开题目，公开特征不含 API 密钥、请求号、回答原文或逐条时间。保留分组和重复序号以便核对统计。公开题目及相近统计可被关联。GitHub 签名认证的是采样程序与产物的关系，未独立证明服务端权重或路由。若需证明特定请求实际走了哪一版模型，仍需平台可核验的路由、降级及部署记录。
