# 检查向量距离

在 `backend/` 执行 `python -m scripts.rag_debug vectors`。使用 `RAG_RETRIEVER=mock` 能复验临时表和向量运算，切换到 `bge` 后需要先[准备模型](rag-gate-08.md)。仅在需要查看完整合成向量时指定 `--full-vector`。

查询向量 `[1,0,0]` 与 `[2,0,0]` 方向相同，因此余弦相似度是 1，欧氏距离是 1。`<#>` 给出负内积，需要取反。对 BGE 的输出，查看 768 维、范数、重复编码余弦和 `PY-A` 的排名。

[本阶段复验](../verification/rag-gate-01.md) · [演示与配置](rag-gate-08.md)
