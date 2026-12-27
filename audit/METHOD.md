# 从汇总数据复算

使用 Python 3.11 或更高版本的标准库。在本目录运行 `python3 -B recompute.py`，校验通过后标准输出为 JSON，校验失败则以非零状态退出。运行 `python3 -B -m unittest -v test_recompute` 执行测试。两条命令均可离线运行。

## 输入计数

`input-counts.csv` 列出两个型号、六组题目在每端各十次的输入 token 频数。每行至少有一端恒定，故可直接从频数求出同题差值分布，无需推断调用顺序。差值按 SophNet 减去 MiniMax 原厂计算。两端请求体相同是表中声明，汇总数据无法独立验证。

以 1,000 个输入 token 为事后描述分界。M3 的 60 次中有 42 次达到这一分界，比原厂多 1,089–1,105 个，中位差 1,091。题组 1 原厂恒为 224，SophNet 为 224–1,329。M4 有 55 对相同，其余相差 13。计数差异无法直接说明后台原因或实付费用。

## 形式检查与输出分布

`aggregate.json` 的 O4、O3 表示原厂 M4、M3，S4、S3 表示 SophNet M4、M3。六题合计 240 次，237 条有效回答均通过各题规定的形式检查。汇总可核对通过数，无法重新判分或判断内容质量。

分布检验只取四路各有十条有效回答的五题。每题的 40 × 40 矩阵记录两条回答前 128 个 Unicode 字符中相同位置的相等数，短回答右侧用专用符号补齐。矩阵保留相似度和重复关系。按矩阵固定顺序取出每对的二十条，排除自身配对。若 T 为全部无序对的相等数之和、C 为跨组之和，则无偏 Hamming 核 MMD² 估计为 `(10T − 19C) / 450`。各题等权平均。

使用 Python 随机种子 `0x135296B`。题内等量置换标签 9,999 次，每次固定第一条并从其余十九条抽九条，因为互补分组的统计量相同。原始 p 值为置换统计量大于等于实测值的次数加一后除以 10,000。六组比较采用 Holm 校正，程序逐项核对存档数值。

解释 p 值要求题内样本可交换，缓存、批处理或时段变化可能影响前提。结论限于入选题目的可见输出前缀。复算不能验证原始采集过程、模型权重或实际路由。

## 核验复算签名

从本仓库 Release 下载同一版本的 ZIP 与签名。执行以下命令后，核对签名中的提交与工作流。解压后可用 Python 3.11+ 独立复算。签名来自汇总复算，原始模型响应、采集签名和请求编号均未导入。

```bash
gh attestation verify aggregate-review.zip --repo andrejfoerheedej/model-audit --signer-workflow andrejfoerheedej/model-audit/.github/workflows/recompute.yml --deny-self-hosted-runners --bundle aggregate-review.sigstore.json
unzip -q aggregate-review.zip -d review
cd review
python3 -B -m unittest -v test_recompute
python3 -B recompute.py | cmp - results.json
```
