# Messages 协议交叉复验

本次在查看 Chat 两轮结果之后设计。改用另一条公开协议，沿用原两题和判据，单独报告。该测试无法重放历史生产请求，不能用多次实验中的最小 p 值代替预注册结论。

- [原厂 Messages 说明](https://platform.minimax.cn/docs/api-reference/text-anthropic-api.md) 对照 [SophNet M4](https://www.sophnet.com/model/detail?model=MiniMax-M4) 和 [M3](https://www.sophnet.com/model/detail?model=MiniMax-M3) 详情页的 Anthropic 示例。原厂路径 /anthropic/v1/messages，平台路径 /api/open-apis/anthropic/v1/messages。使用各自要求的认证方式。仅使用公开题目。
- 非流式，max_tokens 2048，temperature 1，top_p 0.95，显式 output_config.effort=max。思考开关与默认思考量均不用于判定身份。相同型号两端同一请求体。参数被忽略或额外的提示模板仍可能造成差异。
- 调用顺序、对照、原题及倒序、命中定义、22 个条件全部复用 [Chat 方案](../confirm/PLAN.md)。两题四路不超过 288 次，不重试。仅提取 text 块，不记录思考或任何原始标识，额外保留白名单内的型号回显。若回显不匹配，记录为 mismatch 并排除。回显来自服务方，不作为权重证明。
- 同时检查另一个独立问题。按照输入计数 1000 分界，对平台 M3 按题、顺序和前后块分层，核对高低组特征选择。只作描述，不计入换模判据。计数使用响应内的 input_tokens，未将缓存字段相加，不等于实扣。

下载同次运行的 messages-live.zip 和 messages-live.sigstore.json，验证签名后解压。在解压后的 messages 目录运行以下命令。离线复算不请求模型。

```bash
sha256sum -c --strict CHECKSUMS
python3 -B -m unittest discover -q
python3 -B report.py live | cmp - live/results.json
```
