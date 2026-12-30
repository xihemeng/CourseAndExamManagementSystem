# 检查上传和切块复验

`test_rag_isolated_reversal` 在事务内新建空白 schema，升级后只回滚本次 revision 再重建，通过。`alembic check` 无新增操作。旧资料表的新列可空，历史孤立行不参与检索。

自动生成的迁移曾先引用复合键再创建约束，执行前已调整顺序。复验覆盖重复上传、预览回指、长段切窗、过期租约接管和敏感件隔离。

[操作步骤](../tutorials/rag-gate-02.md) · [总验收记录](rag-gate-08.md)
