# 引用与外发检查

执行 `python -m scripts.rag_debug trace --case py-break --verbose` 可检查合成问题、模拟消息、证据编号和回答。此命令强制使用模拟生成。禁止把真实讲义、学生问题或服务端密钥写到调试脚本中。

`POST /api/v1/qa/ask` 支持 `course_id`、`question` 和 `stream=false`。事实段必须带 `[S1]` 这样的合法编号。只给本地摘录时返回 `sources_only`，缺少证据时返回 `insufficient_evidence`。编号核验能定位出处，仍需师生检查事实是否由原文支持。

[本阶段复验](../verification/rag-gate-05.md) · [演示与配置](rag-gate-08.md)
