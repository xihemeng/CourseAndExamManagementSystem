# 隔离环境和样例

在仓库根目录执行 `docker compose up -d --wait db redis` 和 `docker compose exec -T redis redis-cli ping`。在 `backend/` 激活虚拟环境并确认 `APP_ENV=test`，核对 `python -m alembic current`。`exam_test` 先按 README 完成基础迁移及本次已审核迁移。开发库、测试库和演示库的账号与数据彼此独立。

[合成讲义](../../backend/scripts/seed_rag.py) 仅含独立编写的知识点。`student1` 可以在两门课分别提问，`student2` 不能查看 `C01-LOOP`。`teacher1` 无法试问另一位老师的课程。测试期间可正常答疑，题库和成绩没有入库入口。

[本阶段复验](../verification/rag-gate-00.md) · [演示与配置](rag-gate-08.md)
