# 混合检索和重排

在教师试问里依次输入「为什么提前退出循环」与 `str.split`。查看分词和各路名次。未命中的路贡献 0，同一块两路相加。`A,B,C` 和 `B,C,D` 两路融合时，B 的分数为 `1/62 + 1/61`，高于只在第一路出现的 A。

在 `backend/` 执行 `python -m scripts.rag_debug trace --case py-break`。检索按课程限定范围，去重后最多 10 个候选进入重排，按 logit 门槛 0 选择最多 4 个不同证据。重排服务异常只返回授权线索。

[本阶段复验](../verification/rag-gate-04.md) · [演示与配置](rag-gate-08.md)
