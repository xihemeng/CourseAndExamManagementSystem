# 检查向量距离复验

`rag_debug vectors` 的四组内积、余弦和 L2 分别为 `(1,1,0)`、`(2,1,1)`、`(0,0,√2)`、`(-1,-1,2)`。临时 3 维向量的 `pg_column_size` 为 17。

使用本机 Anaconda 的 PyTorch 2.6.0+cu118 和 Transformers 4.54.0。BGE 真实编码在 `cuda:0` 上运行，维度 768，范数 1.0，重复相似度 1.0，第一段得分 0.6986。首次整组含加载约 8.755 秒。

[操作步骤](../tutorials/rag-gate-01.md) · [总验收记录](rag-gate-08.md)
