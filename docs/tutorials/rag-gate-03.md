# 发布与撤回

审阅时选定班级并核对外发许可，建立索引，在待发布版本点击「试问草稿」。只有发布后学生才能看到。上传新版时保留旧版，发布新版会同步撤回旧版，直接撤回不会恢复更早的版本。

在 `backend/` 执行 `python -m pytest -q tests/test_rag.py -k 'quarantine or private_questions'`。检查 [visible](../../backend/app/repositories/rag.py) 的授权条件。向量按余弦距离升序取 20 个，候选不足且授权范围内还有其他资料时，用同一条件物化后做精确排序。

[本阶段复验](../verification/rag-gate-03.md) · [演示与配置](rag-gate-08.md)
