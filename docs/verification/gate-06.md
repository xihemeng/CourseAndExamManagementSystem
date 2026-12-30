# Gate 6 演示数据与后端端到端验收记录

2026-12-30 在 Windows PowerShell、Python 3.13.2、Docker Desktop 和本机 Edge 验收。**Gate 6 通过，Gate 7 的前置条件已满足。** 首次在独立空库生成 40 份答卷、200 条逐题答案。第二次初始化新增为零。两条 Swagger 流程和 84 项自动化用例通过。开发库和原有数据卷保留。

[开发计划](../../BasicSystemDevelopment.md) · [建库、切换连接和复算步骤](../../README.md#gate-6-独立演示库) · [演示数据教程](../tutorials/gate-06.md)

## 1. 改动文件

| 文件 | 改动 |
| --- | --- |
| `backend/app/core/config.py`、`backend/tests/test_config.py` | 保留演示库名，拒绝将演示库用作自动化测试库 |
| `backend/app/repositories/courses.py` | 按教师、课名和已发布的任务标题查找已有课程，也能发现未绑定班级的同名课 |
| `backend/scripts/seed.py` | `--base` 和 `--demo` 共用账号逻辑，检查目标库，在一个事务中完成初始化 |
| `backend/scripts/demo_data.py`、`backend/scripts/demo.py` | 编排两班名单、两门课、六项任务，按固定种子生成作答和历史成绩 |
| `backend/tests/test_demo.py` | 检查目标库、名单、统计、答案、时间、手工数据保留及整批回滚 |
| `README.md`、`docs/tutorials/gate-06.md`、`docs/verification/gate-06.md` | 运行步骤、可复算的样本、教程和本记录 |

未改表结构、迁移、依赖、HTTP 契约、前端或本地配置文件。

## 2. 从空库初始化两次

从项目根目录连接本项目的 Compose 服务。PostgreSQL 从 `127.0.0.1:5433` 访问，Redis 使用 `6379`。以下为实际输出节选，已略去启动日志和空行。

```text
> docker compose ps --format "{{.Service}} {{.Health}}"
db healthy
redis healthy
> docker compose exec -T db psql -U exam -d exam -Atc "SELECT datname FROM pg_database WHERE datname LIKE 'exam%' ORDER BY datname;"
exam
exam_test
> docker compose up -d --wait db redis
 Container courseandexammanagementsystem-redis-1 Healthy
 Container courseandexammanagementsystem-db-1 Healthy
> docker compose exec -T db createdb -U exam exam_demo
> docker compose exec -T db psql -U exam -d exam_demo -v ON_ERROR_STOP=1 -c "CREATE EXTENSION IF NOT EXISTS vector;" -c "\dx vector"
CREATE EXTENSION
 vector | 1.0.0 | public | vector data type and ivfflat and hnsw access methods
> docker compose exec -T db psql -U exam -d exam_demo -Atc "SELECT current_database(), count(*) FROM pg_tables WHERE schemaname='public';"
exam_demo|0
```

以下命令在 `backend/` 使用 `.venv`。先在默认开发环境和测试环境验证命令会拒绝写入，再按 README 临时设置 `APP_ENV=development` 和 `DATABASE_URL`。读取真实连接的 `current_database()` 确认为 `exam_demo` 后才运行已有迁移。未生成新迁移。

```text
> python --version
Python 3.13.2
> python -m pip check
No broken requirements found.
> python -m scripts.seed --demo
--demo requires DATABASE_URL to point to exam_demo.
> $env:APP_ENV = 'test'
> python -m scripts.seed --demo
Seed data is only for development. APP_ENV must be development.
```

切换到演示库后，迁移和初始化的输出如下。三行以 `exam_demo|` 开头的数据为第 5 节计数查询在首次运行前、首次运行后和重复运行后的结果。

```text
> Write-Output $target
exam_demo
> python -m alembic upgrade head
INFO  [alembic.runtime.migration] Running upgrade  -> 5dd02f7906ec, init schema
> python -m alembic current
5dd02f7906ec (head)
> python -m alembic check
No new upgrade operations detected.
exam_demo|0|0|0|0|0|0|0|0|0
> python -m scripts.seed --demo
exam_demo: added 2 classes, 23 users, 2 courses, 20 enrollments, 6 assignments, 40 submissions
exam_demo|2|23|2|3|20|6|30|40|200
> python -m scripts.seed --demo
exam_demo: added 0 classes, 0 users, 0 courses, 0 enrollments, 0 assignments, 0 submissions
exam_demo|2|23|2|3|20|6|30|40|200
```

## 3. 在 Swagger 核对预置数据

使用 `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000` 启动演示服务。通过 Playwright 1.66.1 在无头 Edge 155.0.4283.62 打开 `http://127.0.0.1:8000/docs`，视口 1366 × 850。五个账号分别在 Swagger 的 **Authorize** 中登录，先查 `/auth/me`。逐项点击 **Try it out → Execute**，同时核对页面中的响应码、JSON 和请求返回值。登录前加载 Swagger 静态资源，授权后仅允许请求本机应用。以下保留本次 ID，复现时按返回值替换。

```text
docs 200 课程与考试管理系统 - Swagger UI operations 27
Authorize teacher1 200
teacher1 GET /api/v1/courses/1/students?class_id=1 200 count=10
teacher1 GET /api/v1/assignments/1/grades?class_id=1 200 count=10
teacher1 GET /api/v1/assignments/1/analysis/questions?class_id=1 200 count=5
teacher1 GET /api/v1/courses/1/analysis?class_id=1&assignment_id=1 200 {'required_count': 10, 'missing_count': 2, 'pending_count': 0, 'graded_count': 8, 'avg_score': 71.25}
bands [2, 1, 2, 1, 2] weak 文件操作
teacher1 GET /api/v1/courses/1/students?class_id=2 200 count=9
teacher1 GET /api/v1/assignments/1/grades?class_id=2 200 count=9
teacher1 GET /api/v1/assignments/1/analysis/questions?class_id=2 200 count=5
teacher1 GET /api/v1/courses/1/analysis?class_id=2&assignment_id=1 200 {'required_count': 9, 'missing_count': 1, 'pending_count': 0, 'graded_count': 8, 'avg_score': 55.0}
bands [4, 2, 1, 1, 0] weak 字符串
teacher2 GET /api/v1/courses/2/students?class_id=1 200 count=1
teacher2 GET /api/v1/assignments/1/grades?class_id=1 403 {'detail': '仅任课教师可以访问该课程'}
student1 GET /api/v1/students/me/grades 200 count=3
student1 GET /api/v1/students/me/analysis?course_id=1 200 {}
student1 GET /api/v1/students/me/analysis?course_id=2 200 {}
student2 GET /api/v1/assignments?course_id=1 200 count=4
student2 GET /api/v1/assignments/5 403 {'detail': '无权访问该任务'}
c02_10 GET /api/v1/students/me/analysis?course_id=1 403 {'detail': '请先选修该课程'}
Gate 6 Swagger UI OK charts
```

日志中的 `{}` 是只提取状态、人数和均分的摘要。个人分析响应的趋势和知识点另做了完整断言。

| 检查 | 页面返回值 |
| --- | --- |
| H1 逐题分析 | 各题均有 8 人。一班正确率依次为 0.75、0.75、0.5、0.5、0.375，区分度为 0、0.5、0、1、1。二班正确率为 0.625、0.375、0.375、0.125、0.5，区分度为 1、0.5、0.5、0.5、0.5 |
| T1 和 H2 | T1 两班均分为 67.5、57.5，分布为 `[1,3,2,1,1]`、`[3,2,3,0,0]`，两班分组边界同分。H2 两班均有 2 份待批，均分为空 |
| 学生切课、切人 | student1 的主课得分率为 0.5、0.8，对照课只有 0.7。主课函数正确率 0.5、字符串 0，循环和数组均为 1，文件操作 0.5。student2 主课成绩为 70、40，无权访问对照课分析 |
| 教师切课、切班 | teacher2 查对照课 D1 只有 student1，均分 70。查主课名单、成绩、试题分析和班级分析均为 403。teacher1 混用对照课 ID 和主课任务 ID，或选二班查一班专属 T2，也为 403 |

## 4. 再从建课开始完成两条流程

按 [Gate 4～5 练习](../../README.md#gate-4-从建课到查分) 的请求体和评分，在同一演示库另开临时服务 `http://127.0.0.1:8001/docs`。沿用 Gate 4 的验证方法，仅将请求的数据库会话绑定到外层事务，使用保存点。师生在不同 Swagger 页面上操作。结束后回滚练习课程，使预置名单和成绩可以再次核对。数据库序列可能跳号。直接使用 README 的常规启动命令时，手工操作会持久保存。

```text
teacher1 POST /api/v1/courses 201 {'id': 3}
student1 POST /api/v1/courses/3/enroll 201 {'username': 'student1'}
student2 POST /api/v1/courses/3/enroll 201 {'username': 'student2'}
teacher1 GET /api/v1/courses/3/students 200 count=2
teacher1 POST /api/v1/assignments/7/publish 200 {'id': 7, 'status': 'active', 'submission_status': None}
teacher1 POST /api/v1/assignments/8/publish 200 {'id': 8, 'status': 'active', 'submission_status': None}
student2 GET /api/v1/assignments/8 403 {'detail': '无权访问该任务'}
student1 POST /api/v1/assignments/7/submissions 200 {'id': 41, 'status': 'submitted', 'total_score': None}
student1 POST /api/v1/assignments/7/submissions 200 {'id': 41, 'status': 'submitted', 'total_score': None}
homework receipt, changed answer 41 2 -> 3
student1 POST /api/v1/assignments/8/submissions 200 {'id': 42, 'status': 'submitted', 'total_score': None}
student1 POST /api/v1/assignments/8/submissions 409 {'detail': '测试已交卷，不能重复提交'}
teacher1 POST /api/v1/submissions/41/grade 200 {'id': 41, 'status': 'graded', 'total_score': 9.0}
student1 GET /api/v1/assignments/7/submissions/me 200 {'id': 41, 'status': 'graded', 'total_score': None}
teacher1 POST /api/v1/submissions/42/grade 200 {'id': 42, 'status': 'graded', 'total_score': 5.0}
student1 GET /api/v1/assignments/8/submissions/me 200 {'id': 42, 'status': 'graded', 'total_score': None}
student1 POST /api/v1/assignments/7/submissions 409 {'detail': '当前不在提交时段内'}
student1 GET /api/v1/students/me/grades 200 count=3
teacher1 POST /api/v1/assignments/7/publish-grades 204
teacher1 POST /api/v1/assignments/8/publish-grades 204
student1 GET /api/v1/students/me/grades 200 count=5
student1 new grades [('一班小测', 5.0, [5.0, 0.0]), ('循环与函数作业', 9.0, [6.0, 3.0])]
new course student1 trend [('循环与函数作业', 0.9), ('一班小测', 0.5)]
homework, test, class, questions, student checks OK
console or page errors besides expected HTTP statuses []
Gate 6 Swagger UI OK practice
after rollback ('exam_demo', 2, 6, 40)
```

两次重交检查都通过本人答卷接口复核。作业第一题变为 3，测试仍保留首次答案 `[2,4,6]`。新课作业和测试的一班逐题均分分别为 6、3 和 5、0，第二题正确率均为 0。二班作业应交 1 人、缺交 1 人、均分为空，student2 查新课个人分析的两个数组均为空。两轮页面均有正常标题和操作区，无框架错误遮罩，无未解释的控制台错误。

## 5. 回归和最终状态

在 `backend/` 运行。初次冲突测试发现未绑定班级的同名课程会被漏掉，改为从课程表左连接已发布的任务，修正后重跑通过。

```text
> python -m pytest -q --tb=short tests/test_demo.py tests/test_seed.py
..........                                                               [100%]
10 passed in 11.20s
> python -m pytest -q --tb=short
........................................................................ [ 85%]
............                                                             [100%]
84 passed in 28.11s
> python -m compileall -q app scripts tests
> Write-Output "compileall exit code $LASTEXITCODE"
compileall exit code 0
```

测试在 `exam_test` 中模拟了改课名、补选、重交已有作业和首次交卷。再次初始化后，按主键排序比较所有业务表，各行内容均未变。另一个用例让对照课发生冲突，确认同一事务中已写入的主课和账号回滚。

两个临时服务均已关闭。项目根目录用独立连接读取各库。每行依次为库名、班级、用户、课程、开课关系、选课、任务、题目、提交和逐题答案数。

```powershell
foreach ($db in 'exam', 'exam_test', 'exam_demo') {
    docker compose exec -T db psql -U exam -d $db -Atc "SELECT current_database(),(SELECT count(*) FROM classes),(SELECT count(*) FROM users),(SELECT count(*) FROM courses),(SELECT count(*) FROM course_classes),(SELECT count(*) FROM enrollments),(SELECT count(*) FROM assignments),(SELECT count(*) FROM questions),(SELECT count(*) FROM submissions),(SELECT count(*) FROM submission_answers);"
}
```

```text
exam|2|5|0|0|0|0|0|0|0
exam_test|0|0|0|0|0|0|0|0|0
exam_demo|2|23|2|3|20|6|30|40|200
```

开发库与验收前一致。按服务器时间查询进行中的任务，依次输出标题、UTC 截止时间、已交人数、student1 与 c01_10 两人中的已交人数。最后两行为账号与已选课程数。

```powershell
docker compose exec -T db psql -U exam -d exam_demo -Atc "
SELECT a.title, a.ends_at AT TIME ZONE 'UTC', count(s.id),
       count(s.id) FILTER (WHERE u.username IN ('student1','c01_10'))
FROM assignments a LEFT JOIN submissions s ON s.assignment_id=a.id
LEFT JOIN users u ON u.id=s.student_id
WHERE a.published_at IS NOT NULL AND a.starts_at<=now() AND now()<least(a.ends_at,a.closed_at)
GROUP BY a.id ORDER BY a.id;
SELECT u.username,count(e.id) FROM users u LEFT JOIN enrollments e ON u.id=e.student_id
WHERE u.username IN ('student1','c02_10') GROUP BY u.username ORDER BY u.username;"
```

```text
【演示 H3】序列与文本|2027-03-30 03:16:17|2|0
【演示 T2】一班随堂测验|2027-03-30 03:16:17|1|0
c02_10|0
student1|2
```

最后按 README 再次临时切换并执行 `python -m scripts.seed --demo`，新增仍全为 0。退出 `finally` 后读取 `Settings()`，确认终端恢复到原连接。

```text
exam_demo: added 0 classes, 0 users, 0 courses, 0 enrollments, 0 assignments, 0 submissions
exam_demo|2|23|2|3|20|6|30|40|200
restored: development exam
```

## 6. 下一阶段

可以进入 Gate 7。启动演示库后，先核对 `/openapi.json`。用 c02_10 练习选课，用 student1 或 c01_10 练习首次作答，用 c01_02 比较作业重交与测试锁定，用 student2 检查跨班限制。H2 还有 4 份待批答卷。浏览器端业务页面、移动端适配和完整部署留给后续阶段。
