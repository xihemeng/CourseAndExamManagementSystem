# Gate 4 选课、作业与测试、批改与查分验收记录

2026-12-30 在 Windows PowerShell、Python 3.13.2、Docker Desktop 和本机 Edge 验证。**Gate 4 通过，Gate 5 的前置条件已满足。** 本阶段增加 21 个业务操作，未修改表结构、依赖版本、开发配置或前端。

[开发计划](../../BasicSystemDevelopment.md) · [师生操作步骤与请求体](../../README.md#gate-4-从建课到查分) · [交卷与批改教程](../tutorials/gate-04.md)

## 1. 文件清单

下表用大括号合并同一目录内的文件，共 22 个文件。

| 路径 | 改动 |
| --- | --- |
| `backend/app/{main.py,api/deps.py,core/errors.py}` | 挂载路由、允许 PATCH 跨域预检、提供师生角色依赖及统一异常响应 |
| `backend/app/api/{courses,assignments,submissions}.py` | 课程、任务、答卷、附件和成绩 HTTP 接口 |
| `backend/app/schemas/{courses,assignments,submissions}.py` | 请求与响应字段、题目和分值约束、时区校验 |
| `backend/app/repositories/{courses,assignments,submissions}.py` | 范围查询、选课去重、加锁、应交名单、逐题存储及分数汇总 |
| `backend/app/services/{courses,assignments,submissions,common,attachments}.py` | 资源归属、任务状态、提交和批改事务、附件保存与清理 |
| `backend/tests/{test_coursework,test_concurrent_submission}.py` | 师生接口、权限、时段、事务、OpenAPI 及双连接并发测试 |
| `README.md`、`docs/tutorials/gate-04.md`、`docs/verification/gate-04.md` | 演示流程、配套实验、本记录 |

## 2. 环境与版本

项目根目录执行 `docker compose ps`，PostgreSQL 和 Redis 均为 `healthy`，本机映射分别为 `127.0.0.1:5433->5432/tcp` 与 `127.0.0.1:6379->6379/tcp`。以下命令在已激活虚拟环境的 `backend/` 下执行，输出省略 Alembic 探测已有序列的信息。

```text
> python --version
Python 3.13.2
> python -m pip check
No broken requirements found.
> $env:APP_ENV='development'
> python -m scripts.seed --base
exam: added 0 classes, 0 users
> alembic current
5dd02f7906ec (head)
> alembic check
No new upgrade operations detected.
> $env:APP_ENV='test'
> alembic current
5dd02f7906ec (head)
> alembic check
No new upgrade operations detected.
> $env:APP_ENV='development'
```

从应用生成的 OpenAPI 核对操作数量及授权要求。实际只有注册和登录两个操作无需授权。

```powershell
python -c "from app.main import app; spec=app.openapi(); print('operations:',sum(len(ops) for ops in spec['paths'].values()));print('new:',sum(len(ops) for path,ops in spec['paths'].items() if '/auth/' not in path)); print('unprotected:',[(path,m) for path,ops in spec['paths'].items() for m,op in ops.items() if not op.get('security')]); print(next(v['properties']['answers']['contentSchema'] for k,v in spec['components']['schemas'].items() if k.startswith('Body_submit')))"
```

```text
operations: 24
new: 21
unprotected: [('/api/v1/auth/register', 'post'), ('/api/v1/auth/login', 'post')]
{'items': {'$ref': '#/components/schemas/AnswerInput'}, 'type': 'array'}
```

## 3. 真实浏览器演示

本机验收在 Uvicorn 上运行同一 FastAPI 应用，通过无头 Edge 的三个 Swagger 标签页分别授权，点击 **Try it out → Execute**。加载 Swagger 静态资源后，登录前限制页面只向本机应用发起请求。使用开发库的 `--base` 账号进行演示。为保留原库状态，本次验收将请求会话绑定到同一条连接的外层事务，使用保存点和临时附件目录。验收结束统一回滚，数据库自增序列可能跳号。日常手动演示会保存写入，按 README 使用下列命令启动即可。

```powershell
$env:APP_ENV='development'
uvicorn app.main:app --reload --port 8000
```

以下为页面请求检查输出节选。ID 为本次返回值，复现时需从本人响应中读取。

```text
/docs 200 operations 24
Authorize teacher1 200
Authorize student1 200
Authorize student2 200
teacher1 GET /api/v1/classes 200 count=2
teacher1 POST /api/v1/courses 201 id=7
teacher1 PATCH /api/v1/courses/7 200 id=7
student1 GET /api/v1/courses 200 count=1
student1 POST /api/v1/courses/7/enroll 201
student2 GET /api/v1/courses 200 count=1
student2 POST /api/v1/courses/7/enroll 201
teacher1 GET /api/v1/courses/7/students 200 count=2
teacher1 POST /api/v1/assignments 201 draft id=11
teacher1 POST /api/v1/assignments 201 draft id=12
teacher1 PATCH /api/v1/assignments/11 200 draft id=11
teacher1 POST /api/v1/assignments/11/publish 200 active id=11
teacher1 POST /api/v1/assignments/12/publish 200 active id=12
student1 GET /api/v1/assignments 200 count=2
student2 GET /api/v1/assignments 200 count=1
student2 GET /api/v1/assignments/12 403
student1 GET /api/v1/assignments/11 200 active id=11
student1 GET /api/v1/assignments/12 200 active id=12
student1 POST /api/v1/assignments/11/submissions 200 submitted id=8
student1 POST /api/v1/assignments/11/submissions 200 submitted id=8
student1 POST /api/v1/assignments/12/submissions 200 submitted id=9
student1 POST /api/v1/assignments/12/submissions 409
student1 GET /api/v1/assignments/12/submissions/me 200 submitted id=9
teacher1 POST /api/v1/assignments/11/close 200 closed id=11
teacher1 GET /api/v1/assignments/11/submissions 200 count=2
teacher1 GET /api/v1/submissions/8 200 submitted id=8
teacher1 GET /api/v1/submissions/8/attachment 200 length header 7 browser read 0
direct download bytes 7
Swagger downloaded file bytes 7
teacher1 POST /api/v1/submissions/8/grade 200 graded id=8 score=9
teacher1 GET /api/v1/assignments/11/grades?class_id=1 200 count=1
student1 GET /api/v1/assignments/11/submissions/me 200 graded id=8
teacher1 POST /api/v1/assignments/12/close 200 closed id=12
teacher1 GET /api/v1/assignments/12/submissions 200 count=1
teacher1 GET /api/v1/submissions/9 200 submitted id=9
teacher1 POST /api/v1/submissions/9/grade 200 graded id=9 score=5
teacher1 GET /api/v1/assignments/12/grades?class_id=1 200 count=1
student1 GET /api/v1/assignments/12/submissions/me 200 graded id=9
student1 GET /api/v1/students/me/grades 200 count=0
teacher1 POST /api/v1/assignments/11/publish-grades 204
teacher1 POST /api/v1/assignments/12/publish-grades 204
student1 GET /api/v1/students/me/grades 200 count=2
student1 [{"type":"test","total":5,"points":[5,0]},{"type":"homework","total":9,"points":[6,3]}]
student2 GET /api/v1/students/me/grades 200 count=0
Gate 4 Swagger UI OK
after rollback {'courses': 0, 'submissions': 0}
```

演示覆盖全部 21 个新增操作。两次作业提交返回同一答卷 ID，测试重交被拒绝。任课教师在公布前读到 9 分、5 分，两次学生答卷详情中的评分字段仍为空。公布后学生读到的总分分别等于 6 + 3 和 5 + 0。

附件复核时，Playwright 读取该下载请求的响应体得到 0 字节，输出中显示 `browser read 0`。为确认实际文件，另核对了服务器落盘内容、授权直接下载及点击 Swagger 的下载链接后保存的文件。重交后的文件大小均为 7 字节，两次下载内容都与上传的 `updated` 一致。

## 4. 数据库与接口回归

```text
> pytest -q --tb=short tests/test_coursework.py tests/test_concurrent_submission.py
...............                                                          [100%]
15 passed in 10.28s
> pytest -q --tb=short
..........................................................               [100%]
58 passed in 13.91s
> python -m compileall -q app tests
```

编译检查退出码为 0。原有 43 个用例和本阶段的 15 个用例全部通过。下表记录了 [师生接口测试](../../backend/tests/test_coursework.py) 和 [并发测试](../../backend/tests/test_concurrent_submission.py) 核对的结果。

| 检查内容 | 结果 |
| --- | --- |
| 选课与身份 | 非开课班级选课、学生建课、未选课学生提交、二班访问一班测试、其他教师批改均为 403。重复选课 409，只有一条选课记录 |
| 编题和发布 | 拒绝重复题号、空卷发布、过期草稿发布和发布后修改。学生看不到草稿，待开始任务无题目内容。修改草稿可替换题目并将定向改为全课 |
| 时段与名单 | 作业、测试在开始前一微秒均返回 409，开始时和截止前一微秒可交，截止时与提前结束后均为 409。实际截止时才选课的学生不在应交名单内 |
| 重交与附件 | 作业维持一份答卷、每题一行，替换或移除附件后无失效文件。模拟写入异常后原文和原件仍可读。提交人和任课教师可下载，其他学生或教师为 403 |
| 交卷并发 | 两条连接同时提交不同内容，响应为 200 和 409，只留一张答卷，逐题内容与成功请求一致。未确认或携带附件的测试不能交卷 |
| 批改与回滚 | 缺题、重复、跨任务题号、负分、超分和超精度均未留下部分写入。在事务中读到逐题 6.50、2.25 后模拟汇总故障，接口返回 500。重新读库时答卷仍为 `submitted`，原文完整，逐题分数、正误、总分和评分时间均为空 |
| 公布条件与可见性 | 无人交卷、仍有待批答卷时无法公布。未交学生不阻塞公布。公布前不显示成绩，公布后得分与总分一致，部分得分判错，零分与未交区分，再次批改或公布均为 409 |
| 接口契约 | 答案表单保留数组及题目字段定义，附件路径未出现在响应中。来自 `http://localhost:5173` 的 PATCH 预检通过 |

普通用例在 `exam_test` 的外层事务中回滚。并发用例需要两个独立事务看到相同的准备数据，所以在同一测试库创建独立的临时 schema，测试结束后清理。开发库的基础账号及数据卷均保留。通过独立连接只读核对各表的已提交记录数，测试库另查 `pg_namespace` 中是否遗留临时 schema。

```text
exam {'classes': 2, 'users': 5, 'courses': 0, 'enrollments': 0, 'assignments': 0, 'questions': 0, 'submissions': 0, 'submission_answers': 0}
exam_test {'classes': 0, 'users': 0, 'courses': 0, 'enrollments': 0, 'assignments': 0, 'questions': 0, 'submissions': 0, 'submission_answers': 0}
remaining test schemas 0
```

## 5. 下一阶段

可以开始 Gate 5。已有课程与班级范围校验、实际截止时间计算、应交名单、逐题终审分和成绩发布时间。下一步先在独立测试库创建开发文档第 6.1 节的固定样例，再实现试题、个人和班级分析。本次未添加分析接口、完整演示数据或网页。
