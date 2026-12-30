# Gate 5 分析 API 与自动化测试验收记录

2026-12-30 在 Windows PowerShell、Python 3.13.2、Docker Desktop 和本机 Edge 验收。**Gate 5 通过，Gate 6 的前置条件已满足。** 新增 3 个 GET 操作，18 个新用例与原有 58 个用例均通过。未改动模型、迁移、依赖、前端或初始化脚本。

[开发计划](../../BasicSystemDevelopment.md) · [师生操作步骤](../../README.md#5-核对试题个人和班级分析gate-5) · [手算讲解](../tutorials/gate-05.md)

## 1. 改动文件

| 文件 | 用途 |
| --- | --- |
| `backend/tests/test_analysis.py` | 独立四人样例，核对原始成绩、分析结果、角色、资源范围和 OpenAPI |
| `backend/app/repositories/submissions.py` | 提取应交名单与学生已公布成绩的查询，供成绩和分析接口共用 |
| `backend/app/services/assignments.py`、`backend/app/services/submissions.py` | 复用任课教师、开课班级及任务目标班级校验 |
| `backend/app/repositories/analysis.py` | SQL 范围过滤、答卷排名、逐题与知识点聚合、人数和分数段统计 |
| `backend/app/services/analysis.py` | 选课和任务归属校验，计算比率与区分度，排列趋势、分布及薄弱知识点 |
| `backend/app/schemas/analysis.py`、`backend/app/api/analysis.py`、`backend/app/main.py` | 响应类型、单位、必填参数、身份依赖与路由挂载 |
| `README.md`、`docs/tutorials/gate-05.md`、`docs/verification/gate-05.md` | Swagger 复算步骤、教程与本记录 |

## 2. 环境与自动化测试

项目根目录执行，PostgreSQL 和 Redis 使用已有数据卷。

```text
> docker compose up -d --wait db redis
 Container courseandexammanagementsystem-db-1 Healthy
 Container courseandexammanagementsystem-redis-1 Healthy
> docker compose ps --format "{{.Service}} {{.Health}}"
db healthy
redis healthy
```

以下在 `backend/` 使用 `.venv` 下的 Python。略去 Alembic 的环境探测日志。首次单独核对固定样例时，分析接口尚未实现，查询使用 Gate 4 的成绩接口。

```text
> python --version
Python 3.13.2
> python -m pip check
No broken requirements found.
> $env:APP_ENV='test'
> python -m alembic current
5dd02f7906ec (head)
> python -m alembic check
No new upgrade operations detected.
> python -m pytest -q --tb=short tests/test_analysis.py
.                                                                        [100%]
1 passed in 3.25s
```

接口和用例全部完成后重复验收。

```text
> python -m pytest -q --tb=short tests/test_analysis.py
..................                                                       [100%]
18 passed in 4.31s
> python -m pytest -q --tb=short
........................................................................ [ 94%]
....                                                                     [100%]
76 passed in 16.27s
> python -m compileall -q app tests
> Write-Output "compileall exit code $LASTEXITCODE"
compileall exit code 0
```

| 检查内容 | 实际结果 |
| --- | --- |
| 班级与人员 | 一班应交 3、未交 1、待批改 0、已批改 2，均分 80。二班应交 1、已批改 1，均分 20 |
| 试题 | 一班两题正确率为 1 和 0.5，函数排在薄弱知识点首位。二班第二题均分 20，正确率为 0。已交卷中的空题计 0 分 |
| 个人 | 两次任务按开始时间排序，得分率为 15/20 和 60/100。循环知识点共 3 次作答、2 次满分。排除了另一门课和未公布的成绩 |
| 名单边界 | 自然截止与提前结束均只计入截止前选课的学生。空名单不产生虚构的缺交人数。待批改和缺交保留各自状态，均分及逐题比率在无样本时为 `null` |
| 改分与公布 | 教师从 80 改为 0 后可立即看到更新，学生公布前两个数组为空，公布后看到真实的 0 分和 0 得分率 |
| 分数段与知识点 | 满分 200，含 119.99、120、179.99、180 及两个端点的 10 个样本，五段各 2 人。相同知识点合并计数，同率按名称排序，最多返回 5 项 |
| 区分度 | 8 份已批改答卷，两端各取 2 份，两题区分度为 1、−0.5。样本不足或分界处同分返回 `null`，同分者全部位于同组时可计算 |
| 权限与参数 | 未登录 401。角色不符、未选课、非任课教师、无关班级或任务与课程不匹配 403。缺少必填参数或 ID 为 0 时为 422 |

## 3. OpenAPI 和 Swagger

用测试客户端请求 `/docs` 和 `/openapi.json`，验证三个操作的必填参数、OAuth2 依赖及字段约束。逐题均分、正确率和区分度、班级均分均为必返字段，允许返回 `null`。正确率与得分率范围为 0～1，区分度为 -1～1。可用以下命令核对操作清单。

```powershell
python -c "from app.main import app; spec=app.openapi(); print('operations:',sum(len(ops) for ops in spec['paths'].values())); print('analysis:',[path for path in spec['paths'] if '/analysis' in path]); print('unprotected:',[(path,m) for path,ops in spec['paths'].items() for m,op in ops.items() if not op.get('security')])"
```

```text
operations: 27
analysis: ['/api/v1/assignments/{id}/analysis/questions', '/api/v1/students/me/analysis', '/api/v1/courses/{id}/analysis']
unprotected: [('/api/v1/auth/register', 'post'), ('/api/v1/auth/login', 'post')]
```

本次还在临时 Uvicorn 进程上运行同一应用，复用 `exam_test` 的四人样例和回滚事务。通过无头 Edge 的两个 Swagger 页面，用临时教师账号和学生乙的账号分别授权，执行 **Try it out → Execute**。以下为本次页面请求和回滚输出节选，省略响应体。复现时请使用自己查询到的 ID。

```text
/docs 200 operations 27
Authorize teacher 200
/docs 200 operations 27
Authorize student 200
teacher /api/v1/assignments/361/analysis/questions?class_id=685 200
teacher /api/v1/courses/270/analysis?class_id=685&assignment_id=361 200
teacher /api/v1/assignments/361/analysis/questions?class_id=686 200
teacher /api/v1/courses/270/analysis?class_id=686&assignment_id=361 200
student /api/v1/students/me/analysis?course_id=270 200
Gate 5 Swagger UI OK
after rollback {'db': 'exam_test', 'courses': 0, 'submissions': 0}
```

教师先查一班再切到二班，均分从 80 变为 20，两题正确率从 `[1, 0.5]` 变为 `[0, 0]`。学生乙看到本人 60/100 分、得分率 0.6，函数正确率 0，循环正确率 1。浏览器验收完成后临时服务已关闭。在项目根目录另开连接核对八张表的已提交记录数。

```text
> docker compose exec -T db psql -U exam -d exam_test -Atc "SELECT current_database(),(SELECT count(*) FROM classes),(SELECT count(*) FROM users),(SELECT count(*) FROM courses),(SELECT count(*) FROM enrollments),(SELECT count(*) FROM assignments),(SELECT count(*) FROM questions),(SELECT count(*) FROM submissions),(SELECT count(*) FROM submission_answers);"
exam_test|0|0|0|0|0|0|0|0
```

## 4. 下一阶段

Gate 6 可以沿用 README 的建课到查分流程和新增的分析核对步骤。下一阶段再建立独立的 `exam_demo`，扩展 `--demo`，生成可重复演示的数据并进行端到端核对。当前固定样例仅用于测试。
