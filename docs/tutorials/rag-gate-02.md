# 检查上传和切块

教师从「课程知识库」上传讲义，先核对规范化原文。点右侧分块，黄色高亮应精确覆盖同一段文字。`start_char` 包含起点，`end_char` 不包含终点。页面按 Unicode 码点处理偏移。

在 `backend/` 运行 `python -m pytest -q tests/test_rag.py -k 'split or takeover'`。600 个单字 token 的段落应得到 `[0,256)`、`[224,480)`、`[448,600)`。若处于隔离状态，移除敏感内容并重传。一般解析和编码失败可以修复环境后重试。

[本阶段复验](../verification/rag-gate-02.md) · [演示与配置](rag-gate-08.md)
