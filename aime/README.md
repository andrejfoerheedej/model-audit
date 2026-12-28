# AIME 2025 · 30 道题全量测试

唯一作答端是 SophNet MiniMax-M4。未找到 MiniMax 对正式版 M4 公布的同口径 AIME 2025 分数，不调用原厂模型，不把本次结果当作型号鉴定。

- 采用 [Math-AI, AIME25](https://huggingface.co/datasets/math-ai/aime25/tree/563bb8404243c5f09de6ec262f2db674fe5bce9b) 固定版 test.jsonl，前 15 题为 AIME I，后 15 题为 AIME II。答案交叉核对 [I](https://areteem.org/blog/2025-aime-i-answer-key-released/) 和 [II](https://areteem.org/blog/2025-aime-ii-answer-key-released/)。仅下载时读取题库，不上传题面或解答原文。
- 每题一次，非工具调用，单条用户消息，要求最终以 boxed 整数作答。流式、max 推理、输出上限 131072，采样参数使用服务端默认。仅对明确限流的 429 退避，禁止整轮重跑。没有效答案、异常、截断计入全量分母，另列覆盖情况。标准答案不拼入请求。
- 只读最终回答，不读取思考字段。只接受尾部 boxed 整数或仅含整数的答案，前导零不影响结果。按整数相等判分，不调用裁判。每题重复次数为 1；不应将结果与多次采样或选优指标混同。材料保留抽取出的整数、状态和计量，不保留逐条时间、请求标识、账号或模型原文。
- offline 为本地合成，禁止当作实测。下载 live 的签名 ZIP 后按下列命令，从本仓库根目录核对。用本地已校验题库替代下载也可。

```bash
set -euo pipefail
gh attestation verify aime-live.zip --repo andrejfoerheedej/model-audit --signer-workflow andrejfoerheedej/model-audit/.github/workflows/aime.yml --deny-self-hosted-runners --bundle aime-live.sigstore.json
unzip -q aime-live.zip -d checked
cd checked
curl -fsSL https://huggingface.co/datasets/math-ai/aime25/resolve/563bb8404243c5f09de6ec262f2db674fe5bce9b/test.jsonl -o test.jsonl
python3 -B -m unittest discover -q
python3 -B run.py grade live test.jsonl observations.jsonl | cmp - results.json
```
