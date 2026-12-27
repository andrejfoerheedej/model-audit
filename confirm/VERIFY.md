# 核查独立复验

复验题目和主要判据在代码之前[单独提交](https://github.com/andrejfoerheedej/model-audit/blob/4760f6dc7849b46c02d576664740b431a90dbac4/confirm/PLAN.md)。仅原题进入主判据，逆序题为事先规定的敏感性检查。四路使用相同的题目调度；每段先将两题的原版与逆序版混排，同题同次 M3/M4 交替先后发起。并发、网络时延和调度可能使发起顺序与完成顺序相异。计划与输入统一，实际采样时间没有强制同步。

本次只记录题号、条件、重复轮次、所请求型号组别、所选字母、状态、HTTP 状态及输入生成计数。不记录请求号、回答原文或逐条时间。判分只能核验已抽取的选择及统计，不能重建原始回答或认证后台权重。模型不一定执行所有参数。仓库中的题库、共享采集函数和许可证一并纳入校验清单。

下载同一版本的实测 ZIP 与配套签名。在 GitHub CLI、Python 3.11+ 环境复算，命令不调用模型。

```bash
set -euo pipefail
gh attestation verify confirmation-live.zip --repo andrejfoerheedej/model-audit --signer-workflow andrejfoerheedej/model-audit/.github/workflows/confirm.yml --bundle confirmation-live.sigstore.json --deny-self-hosted-runners
unzip -q confirmation-live.zip -d checked
cd checked/confirm
sha256sum -c --strict CHECKSUMS
python3 -B -m unittest discover -q
python3 -B score.py live | cmp - live/results.json
```
