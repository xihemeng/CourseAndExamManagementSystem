# 隔离环境和样例复验

原项目 95 项 pytest 通过，Redis 返回 PONG。三库均有 vector 1.0.0，原始资料行数均为 0。`exam_test` 从 `b2d687c14f61` 升级到 `cf2b67220a8f`。原 `exam` 和 `exam_demo` 均停留在 `5dd02f7906ec`，未升级其业务表。

以独立 schema 运行浏览器流程，避免改动原账号、作业与成绩。

[操作步骤](../tutorials/rag-gate-00.md) · [总验收记录](rag-gate-08.md)
