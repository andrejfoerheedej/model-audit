# 36 道留出题

`items.json` 依次包含 24 道开放题与 12 道选择题。原题号均存为整数 `key`，开头的字母区分数据来源。请将 `id` 视为本文件内的编号，跨批次去重应使用数据来源和 `key`。本组为人工选题，未用模型输出筛选。既有批次和本组题号无交集。所称留出只指本轮未使用过，不能据此判断题目是否进入过模型训练集。

## I01 至 I24

从 [Google Research IFEval 原始输入](https://github.com/google-research/google-research/blob/e6890f85757dd84e27ca6df2dd30651dafad28e0/instruction_following_eval/data/input_data.jsonl) 的 541 条记录中排除既有题号 32、3595、281、3057、2195、1246。选择适合较短回答，且开头措辞、语气或排版有变化空间的题目，保留英语原文和换行。开放题没有唯一标准答案，`answer` 为 JSON 的 `null`。这些题目无需访问外部链接。

原始 JSONL 固定提交为 `e6890f85757dd84e27ca6df2dd30651dafad28e0`，SHA-256 为 `67ffeee0fcb87c317c5b08a2de85557b4a7e96ada6178aa645b4954fe4b53d49`。[官方数据卡](https://huggingface.co/datasets/google/IFEval) 标注 Apache-2.0，随附 [原版许可证](LICENSE-IFEval)。

## B01 至 B12

从 [TIGER-Lab/MMLU-Pro 官方 test 文件](https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro/resolve/b189ec765aa7ed75c8acfea42df31fdae71f97be/data/test-00000-of-00001.parquet) 中选择原始 MMLU 来源的数学、工程、计算机科学和物理题。排除之前 32 题。选题侧重概念易混、依赖隐含条件或干扰项相近的情况。有些题目的解释可能存在分歧，`answer` 仅记录数据集给定字母。保留题干和十个选项的原始内容与顺序，每个选项前加大写字母及点号，不额外添加输出指令。

原始 Parquet 固定提交为 `b189ec765aa7ed75c8acfea42df31fdae71f97be`，SHA-256 为 `0e24a191921c2f453518a537a8b2117bd137e7714d4ef1565e9ba06c1ecb9ad8`。[MMLU-Pro 数据卡](https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro) 和[原始 MMLU 数据卡](https://huggingface.co/datasets/cais/mmlu) 均标注 MIT，随附 [MMLU 许可和版权声明](LICENSE-MMLU)。

## 复现

使用上面的固定版本原文件。在 Python 3.13 和 DuckDB 1.4.4 下将 JSONL 命名为 `input_data.jsonl`，将 Parquet 命名为 `test.parquet`，运行以下代码。复现输出应为 12,501 字节，SHA-256 为 `1b0017b11f4a60d73f65d2d7b6610fa64728c2bad9a8bb0a7774106903f8702a`。

```python
import json
from pathlib import Path
import duckdb

i_keys = [2015, 1629, 1508, 1162, 3001, 1187, 1886, 2517, 3091, 3362, 2266, 2752,
          2820, 1537, 3442, 1220, 1800, 2447, 3414, 3703, 2667, 3256, 1571, 1262]
b_keys = [8346, 11966, 10556, 9996, 8886, 9218, 10422, 12050, 9995, 10731, 9681, 11889]
with open("input_data.jsonl", encoding="utf-8") as f:
    prompts = {x["key"]: x["prompt"] for x in map(json.loads, f)}
items = [dict(id=f"I{n:02d}", prompt=prompts[k], answer=None, key=k)
         for n, k in enumerate(i_keys, 1)]
for n, k in enumerate(b_keys, 1):
    q, opts, ans, idx, src = duckdb.execute(
        "SELECT question, options, answer, answer_index, src "
        "FROM read_parquet('test.parquet') WHERE question_id = ?", [k]
    ).fetchone()
    assert src.startswith("ori_mmlu-") and len(opts) == 10 and ans == chr(65 + idx)
    choices = [f"{label}. {option}" for label, option in zip("ABCDEFGHIJ", opts)]
    items.append(dict(id=f"B{n:02d}", prompt="\n".join([q] + choices), answer=ans, key=k))
assert all(len(x["prompt"].encode()) < 1350 for x in items)
Path("reproduced.json").write_bytes((json.dumps(items, indent=2, ensure_ascii=False) + "\n").encode())
```
