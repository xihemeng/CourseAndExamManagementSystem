# 流式回答和撤权

打开学生答疑后，先问循环退出原因，再追问「换成 continue 呢？」。只有同一会话中仍有效的已完成问题能参与补全。明确更换标识符时，检索会聚焦「continue 的用法」，生成仍保留必要的前文。点击「停止生成」或切换课程可以取消读取。断线后用 `GET /api/v1/qa/conversations/{id}/turns?client_request_id=...` 查收据，不自动重发 POST。

SSE 第 1 版依次为 `meta`、零到多条 `delta` 和 `citation`、最后一条 `done` 或 `error`。`delta` 的 `seq` 从 1 开始，按 `text` 拼接。`done` 包含完整结果。出错时显示未完成，不能继续用作上下文。常见终止码有 `Conflict`、`Forbidden`、`Unauthorized`、`GenerationError`、`ModelUnavailable`。

[本阶段复验](../verification/rag-gate-06.md) · [演示与配置](rag-gate-08.md)
