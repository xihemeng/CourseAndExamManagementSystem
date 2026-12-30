# 课程与考试管理系统

已完成 Gate 0～5。Docker Desktop 运行 PostgreSQL 16 和 Redis 7，Windows 上的 FastAPI 后端提供注册登录、建课选课、作业与测试、阅卷、成绩查询和教学分析。初始化开发库后可用基础账号在 [Swagger](http://127.0.0.1:8000/docs) 完成[师生演示](#gate-4-从建课到查分)和[三类分析核对](#5-核对试题个人和班级分析gate-5)。业务网页从 Gate 7 开始接入。

[开发计划](BasicSystemDevelopment.md) · [Gate 1 环境教程](docs/tutorials/gate-01.md) · [Gate 2 数据库教程](docs/tutorials/gate-02.md) · [Gate 3 登录与权限教程](docs/tutorials/gate-03.md) · [Gate 4 交卷与批改教程](docs/tutorials/gate-04.md) · [Gate 5 分析教程](docs/tutorials/gate-05.md)

验收记录可按阶段查看 [Gate 0～1](docs/verification/gate-00-01.md)、[Gate 2](docs/verification/gate-02.md)、[Gate 3](docs/verification/gate-03.md)、[Gate 4](docs/verification/gate-04.md)、[Gate 5](docs/verification/gate-05.md)。

## 先把环境跑起来

打开 Docker Desktop，使用 Linux 容器。在包含 `docker-compose.yml` 的项目根目录打开 PowerShell。若当前位于项目的上一级，先运行 `Set-Location .\CourseAndExamManagementSystem`。

### 1. 核对工具

| 命令 | 目标 | 本机实测 |
| --- | --- | --- |
| `python --version` | 3.13.x | `Python 3.13.2` |
| `node --version` | 24.x | `v24.14.1` |
| `docker compose version` | 5.x | `Docker Compose version v5.1.4` |
| `git --version` | 2.x | `git version 2.51.0.windows.1` |
| `docker info --format '{{.ServerVersion}}'` | 引擎能响应 | `29.5.2` |
| `docker info --format '{{.OSType}}'` | Linux 容器 | `linux` |

### 2. 首次初始化

默认使用本机的 `5432` 和 `6379`。若同时安装了 Windows 版 PostgreSQL，先看[端口切换说明](#日常启停与端口切换)。两个服务都只向本机开放。

```powershell
python backend/scripts/init_dev.py
```

[初始化脚本](backend/scripts/init_dev.py) 只用 Python 标准库，无需提前安装后端依赖。首次运行会拉取镜像，可能需要几分钟。

1. 缺少 `.env` 时，脚本读取 [配置模板](.env.example)，生成随机数据库密码、JWT 密钥和演示密码。已有 `.env` 会保留。请直接运行脚本，无需先复制模板。
2. 脚本执行 `docker compose up -d --wait --wait-timeout 120 db redis`，等待两项服务健康。PostgreSQL 首次初始化空卷时创建用户 `exam` 和开发库 `exam`。
3. 脚本查询 `pg_database`。仅当 `exam_test` 不存在时才执行 `docker compose exec -T db createdb -U exam exam_test`。
4. 分别连接两个库执行 `CREATE EXTENSION IF NOT EXISTS vector;`，查询扩展版本，并检查 Redis 的 `PING` 响应。

看到两个库的 `vector` 版本和 `Redis: PONG` 即可继续。再次执行同一命令可以复查环境，已有测试库会显示 `exam_test already exists, skipping createdb`。

### 3. 手动验收

```powershell
docker compose ps
docker compose exec -T db psql -U exam -d exam -c "\dx"
docker compose exec -T db psql -U exam -d exam_test -c "\dx"
docker compose exec -T redis redis-cli ping
git check-ignore -v .env
git ls-files -- .env
```

两项服务应显示 `Up` 和 `(healthy)`，两次 `\dx` 均应包含 `vector`，Redis 应返回 `PONG`。最后两条命令分别应显示忽略规则和空输出。完整示例见[验收记录](docs/verification/gate-00-01.md)。

## Gate 2 安装与迁移

先按上文完成首次初始化。在项目根目录的 PowerShell 中执行以下命令。已有 `backend/.venv` 时可跳过创建步骤。

```powershell
Set-Location .\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip check
alembic heads
```

本阶段的迁移文件已在仓库中，无需再执行 `alembic init` 或 `revision`。首次迁移前，打开[初始脚本](backend/alembic/versions/5dd02f7906ec_init_schema.py)，核对 `upgrade()` 的表、约束和索引，以及 `downgrade()` 的删表顺序。确认后在同一终端执行。

```powershell
$previousEnv = $env:APP_ENV
try {
    foreach ($environment in 'development', 'test') {
        $env:APP_ENV = $environment
        alembic upgrade head
        if ($LASTEXITCODE -ne 0) { throw "$environment 迁移失败" }
        alembic current
        if ($LASTEXITCODE -ne 0) { throw "$environment 版本检查失败" }
        alembic check
        if ($LASTEXITCODE -ne 0) { throw "$environment 模型与数据库不一致" }
    }
} finally {
    $env:APP_ENV = $previousEnv
}
pytest -q
```

Gate 2 两次 `current` 都应显示 `5dd02f7906ec (head)`，两次 `check` 都应显示 `No new upgrade operations detected.`。以后打开新终端，启动容器后进入 `backend/`，激活虚拟环境即可运行 `pytest -q`。退出时用 `deactivate`，再用 `Set-Location ..` 回到项目根目录。

**日常启动不需要回滚。** 初始迁移的 `downgrade()` 会删除业务表及其中全部记录。本次仅在空测试库做过回滚与重建，见[实际输出](docs/verification/gate-02.md)。想练习如何撤销一次写入，可以运行[教程中的事务实验](docs/tutorials/gate-02.md)。

## Gate 3 账号与登录

已完成 Gate 2 的同学从项目根目录打开 PowerShell。第一次升级到 Gate 3 需更新虚拟环境中的依赖，数据库沿用 Gate 2 的版本。

```powershell
docker compose up -d --wait db redis
Set-Location .\backend
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:APP_ENV = 'development'
python -m scripts.seed --base
if ($LASTEXITCODE -ne 0) { throw '账号初始化失败' }
uvicorn app.main:app --reload --port 8000
```

从空库开始，第一次运行显示 `exam: added 2 classes, 5 users`，重复运行显示 `exam: added 0 classes, 0 users`。脚本按班级代码和账号查找已有记录，保留已有密码，不生成课程和成绩。若同名账号的角色或班级冲突，整次初始化回滚。日常启动只需启动容器、进入后端目录、激活环境并运行最后一条命令。按 Ctrl+C 停止后端。

| 账号 | 姓名 | 角色 | 班级代码 |
| --- | --- | --- | --- |
| `student1` | 学生甲 | student | C01（一班） |
| `student2` | 学生乙 | student | C02（二班） |
| `teacher1` | 张老师 | teacher | 无 |
| `teacher2` | 李老师 | teacher | 无 |
| `admin` | 管理员 | admin | 无 |

在本机编辑器打开项目根目录的 `.env`，查看首次初始化账号时的 `SEED_PASSWORD`。五个本地演示账号共用这个初始密码。修改环境变量再运行脚本不会重置已建账号。请勿把密码、令牌或 Swagger 自动生成的带授权请求头的命令发给他人。

### 在 Swagger 中验证

1. 打开 [接口文档](http://127.0.0.1:8000/docs)，展开 `GET /api/v1/auth/me`，点击 **Try it out → Execute**。未登录返回 401。
2. 点页面上方 **Authorize**，在 `username` 和 `password` 填入 `student1` 和上面的演示密码。其余字段保持默认，点击 **Authorize → Close**。Swagger 会调用登录接口并在后续请求中携带令牌。
3. 再执行 `GET /api/v1/auth/me`，应返回 200、`student1`、`student`、`C01` 和“一班”。从授权窗口点 **Logout** 再换用 `teacher1`，应看到 `teacher` 和三个为 `null` 的班级字段。
4. 需要试注册时，展开 `POST /api/v1/auth/register`，填写未使用的 `username`、`name`、自选 `password` 与有效 `class_code`，点击 **Execute**。成功返回 201 并在开发库保留这个学生，之后用新账号授权。若只想练习且不留数据，运行下方测试。

| 接口 | 请求格式 | 结果 |
| --- | --- | --- |
| `POST /api/v1/auth/register` | JSON，只接受上述四个字段 | 201 返回学生资料。未知班级 400、重复账号 409、额外传入 `role` 或 `class_id` 等字段 422 |
| `POST /api/v1/auth/login` | `application/x-www-form-urlencoded` 表单，字段为 `username`、`password` | 200 返回 `access_token` 与 `token_type`，凭据错误 401 |
| `GET /api/v1/auth/me` | 请求头 `Authorization: Bearer <access_token>` | 200 返回用户及班级信息，凭证缺失、无效或过期 401 |

[OpenAPI 契约](http://127.0.0.1:8000/openapi.json) 列出字段类型和响应结构。浏览器跨域来源允许 `http://localhost:5173`。在另一个已激活虚拟环境的 `backend/` 终端运行 `pytest -q`，或只运行 `pytest -q tests/test_auth.py tests/test_seed.py`。pytest 使用 `exam_test`，教师专用验证路由只挂在测试应用中。

## Gate 4 从建课到查分

从 Gate 3 继续时沿用原有依赖和数据库版本。按[账号与登录](#gate-3-账号与登录)启动服务，打开 [Swagger](http://127.0.0.1:8000/docs)。可用三个浏览器标签页分别授权 `teacher1`、`student1`、`student2`。同一标签页换人需先退出原账号。不确定身份时执行 `GET /auth/me`。

下文省略 `/api/v1`。展开对应接口，点 **Try it out**，填写路径参数、查询参数或请求体，再点 **Execute**。手动操作会保留开发库里的课程、提交和附件。只想验证功能且不保留数据时，在已激活虚拟环境的 `backend/` 中运行 `pytest -q tests/test_coursework.py tests/test_concurrent_submission.py`。

### 1. 建课、选课和核对名单

| 身份 | 操作 | 应看到的结果 |
| --- | --- | --- |
| teacher1 | `GET /classes` | 根据 `code` 找出 C01、C02 的 `id` |
| teacher1 | `POST /courses`，例 `{"name":"程序设计（Gate 4 演示）","class_ids":[1,2]}`，替换为刚查到的两个 ID | 201。保存课程 `id`，检查 `teacher_id` 和两个班级。需要改名或增加班级时用 `PATCH /courses/{id}`，`class_ids` 只追加 |
| student1、student2 | 各执行 `GET /courses`，找到刚建的课程，再分别 `POST /courses/{id}/enroll` | 选课前 `enrolled=false`，选课返回 201，再查变为 `true`。无需传班级。重复选课返回 409 |
| teacher1 | `GET /courses/{id}/students`，分别省略和填写 `class_id` | 该课共两人，按班各一人。teacher2 查询同一名单返回 403 |

### 2. 发布全课作业和一班测试

teacher1 执行两次 `POST /assignments`。下方的 `course_id=10`、一班 `target_class_id=1` 和时间均为示例。**换成实际 ID 和包含当前时刻的时间段**，可以在 PowerShell 用以下命令生成开始和结束时间。保留时区，末尾的 `Z` 表示 UTC。

```powershell
$now = [DateTime]::UtcNow
$now.AddMinutes(-5).ToString('yyyy-MM-ddTHH:mm:ssZ')
$now.AddHours(1).ToString('yyyy-MM-ddTHH:mm:ssZ')
```

全课作业

```json
{
  "course_id": 10, "target_class_id": null,
  "type": "homework", "title": "循环与函数作业",
  "starts_at": "2026-12-30T00:00:00Z", "ends_at": "2026-12-30T01:00:00Z",
  "questions": [
    {"position": 1, "content": "range(3) 循环几次？", "knowledge_point": "循环", "max_score": 6},
    {"position": 2, "content": "解释 return 的作用。", "knowledge_point": "函数", "max_score": 4}
  ]
}
```

一班测试

```json
{
  "course_id": 10, "target_class_id": 1,
  "type": "test", "title": "一班小测",
  "starts_at": "2026-12-30T00:00:00Z", "ends_at": "2026-12-30T01:00:00Z",
  "questions": [
    {"position": 1, "content": "写出 list(range(2,8,2)) 的值。", "knowledge_point": "循环", "max_score": 5},
    {"position": 2, "content": "abs(-4) 的值是多少？", "knowledge_point": "函数", "max_score": 5}
  ]
}
```

两次均应返回 201、`status=draft`、`max_score=10`。分别记录任务的 `id`。需要修改时，发布前执行 `PATCH /assignments/{id}`，只填要改的字段。传 `questions` 会整体替换题目，传 `target_class_id: null` 会改为面向全课。

1. teacher1 分别执行 `POST /assignments/{id}/publish`。成功后题目和受众锁定。以上时段换对后状态为 `active`。若为 `scheduled`，开始前学生的 `questions` 为空。
2. 两名学生执行 `GET /assignments`，用 `course_id` 筛选，亦可组合 `type` 和 `status`。student1 看到两项，student2 只看到作业。student2 直接请求一班测试的 `GET /assignments/{id}` 返回 403。
3. student1 分别执行 `GET /assignments/{id}`。按题目顺序记下两组 `questions[].id`。下一步的 `question_id` 必须取这里的 ID，`position` 只表示题号。

### 3. 作业重交与测试交卷

student1 在 `POST /assignments/{id}/submissions` 的 `id` 填任务 ID。此接口用 `multipart/form-data`，在 **answers** 文本框粘贴整段 JSON 数组，每题都要有一行，留空的题填 `"answer_text":""`。下面假定作业题目 ID 为 11、12，测试为 21、22，请换成实际值。

| 操作 | answers | 其他字段与结果 |
| --- | --- | --- |
| 第一次交作业 | `[{"question_id":11,"answer_text":"2"},{"question_id":12,"answer_text":"返回结果"}]` | `confirmed=false`，可在 `file` 选一个文本文件。200，保存答卷 `id` 和 `submitted_at` |
| 截止前更新作业 | `[{"question_id":11,"answer_text":"3"},{"question_id":12,"answer_text":"返回结果"}]` | 再次选择想保留的附件。200，答卷 ID 相同，时间和答案更新。不传文件会移除原附件 |
| 确认测试交卷 | `[{"question_id":21,"answer_text":"[2,4,6]"},{"question_id":22,"answer_text":"3"}]` | 改用测试任务 ID，清空 `file`，核对后选 `confirmed=true`。200，保存测试答卷 ID。再次交卷返回 409 |

**Swagger 会保留上次选中的文件。** 从作业切到测试时，确认文件框显示未选择文件，并取消勾选文件的 **Send empty value**。若浏览器仍保留附件，可另开一个 Swagger 标签页登录 student1，再只填测试字段。测试带附件会返回 400。

执行 `GET /assignments/{id}/submissions/me`，核对两份答卷均为 `submitted`，作业第一题是 `3`。若交卷请求超时，也先用这个接口确认服务器是否已收到。student2 在本次演示中不提交作业，用于核对未交名单。

### 4. 教师阅卷、统一公布、学生查分

1. teacher1 对两个任务分别执行 `POST /assignments/{id}/close`。返回 `closed`，实际截止时间为 `effective_ends_at`。已经自然截止的任务可跳过此步。此后交卷或更新作业均返回 409。
2. teacher1 执行 `GET /assignments/{id}/submissions`。作业名单中 student1 为 `submitted`，student2 为 `missing`。一班测试只有 student1。填 `class_id` 可按班查看。用列表的 **submission_id** 请求 `GET /submissions/{id}` 查看答卷。若 `has_attachment=true`，可用 `GET /submissions/{id}/attachment` 下载。下载名为 `submission-答卷ID.bin`，示例文本可用记事本打开。
3. teacher1 对两份答卷分别执行 `POST /submissions/{id}/grade`。路径填写**答卷 ID**，请求体为下表的 JSON 数组，仍要替换题目 ID。逐题得分最多两位小数，空题评 0 分。未公布前允许重新批改。
4. teacher1 执行 `GET /assignments/{id}/grades?class_id=一班ID`，核对总分。二班作业应为 `missing` 且总分为 `null`。此时 student1 查 `GET /students/me/grades` 还看不到这两项，查询本人答卷能看到 `graded`，总分、评分时间、逐题得分和正误均为 `null`。
5. teacher1 对每个任务分别执行 `POST /assignments/{id}/publish-grades`，成功为 204，响应体为空。任务至少要有一份答卷，且已提交的答卷全部批改完成。未交学生不阻塞公布。再次批改或公布返回 409。
6. student1 再执行 `GET /students/me/grades` 和两次 `GET /assignments/{id}/submissions/me`。应看到下表结果，只有满分题的 `is_correct` 为 `true`。student2 查不到这两项成绩。

| 任务 | 批改请求体 | 已公布成绩 |
| --- | --- | --- |
| 作业 | `[{"question_id":11,"score":6},{"question_id":12,"score":3}]` | 6 + 3 = 9 / 10，第二题有部分得分 |
| 测试 | `[{"question_id":21,"score":5},{"question_id":22,"score":0}]` | 5 + 0 = 5 / 10，第二题为零分 |

提交窗口以服务端时间为准，含开始时刻，不含实际截止时刻。实际截止时刻及之后选课的学生在本人任务列表中显示 `not_required`，不计入应交名单。作业附件保存在 `backend/uploads/`，通过身份校验后才可下载。详细规则和回滚实验见 [Gate 4 教程](docs/tutorials/gate-04.md)。

### 5. 核对试题、个人和班级分析（Gate 5）

沿用上面新建的课程和两项任务，无需新增依赖或迁移。在 Swagger 展开 **教学分析**，路径仍省略 `/api/v1`。使用第 1 步查到的课程 ID、班级 ID 和第 2 步记下的任务 ID。表中每个参数都必填，`class_id` 填数字 ID，班级代码 C01、C02 仅供查找。

| 身份 | 操作 | 按上面的评分核对 |
| --- | --- | --- |
| teacher1 | `GET /assignments/{id}/analysis/questions?class_id=…`，`id` 填作业 ID，选一班 | 按题号返回两行。每题 `answer_count=1`，`avg_score` 依次为 6、3，`correct_rate` 为 1、0。第二题 3/4 分计入均分。样本不足，两题 `discrimination` 都为 `null` |
| teacher1 | `GET /courses/{id}/analysis?class_id=…&assignment_id=…`，`id` 填课程 ID，选一班和作业 | `required_count=1`、`missing_count=0`、`pending_count=0`、`graded_count=1`，`avg_score=9`。9/10 落入 `[90,100]`，`weak_knowledge_points` 第一项是函数 |
| teacher1 | 两个接口都换成二班，仍查作业 | 应交 1、未交 1，五段人数全为 0，均分为 `null`，薄弱知识点为空数组。两题 `answer_count=0`，均分、正确率和区分度均为 `null` |
| teacher1 | 两个接口都换成一班和测试 | 逐题均分为 5、0，正确率为 1、0。班级均分 5，5/10 落入 `[0,60)`。测试改查二班，或换 teacher2 查这门课，返回 403 |
| student1 | `GET /students/me/analysis?course_id=…`，填课程 ID | `knowledge_points` 中循环两题全对，函数两题均未得满分，正确率分别为 1、0。`trend` 按 `starts_at` 升序，同一时刻按任务 ID 升序。对照 `assignment_id`，作业和测试的 `total_score / max_score` 分别为 9/10 和 5/10，`score_rate` 为 0.9 和 0.5 |
| student2 | 同一个人接口、同一门课 | 已选课但没有本人成绩，两个数组均为空。未选课学生访问返回 403 |

也可在第 4 步公布前先查一次。教师能看到待批改人数和已批改答卷的统计值。即使教师已打分，学生的两个数组中也不会出现尚未公布的成绩。公布后，可按趋势中的 `assignment_id` 查 `GET /assignments/{id}/submissions/me`，用逐题 `is_correct` 核对知识点统计。

**读数规则**　正确率和得分率使用 0～1 的比例，0.5 表示 50%。区分度为高、低分组正确率之差，范围 -1～1。每组取已批改人数的 27% 向下取整。组为空或任一分界线拆开同分答卷时返回 `null`。分布按未取整的百分比统计，依次为 `[0,60)`、`[60,70)`、`[70,80)`、`[80,90)`、`[90,100]`。所有字段的类型和可空性见 [OpenAPI](http://127.0.0.1:8000/openapi.json)。

**独立验算**　在已激活虚拟环境的 `backend/` 执行 `pytest -q tests/test_analysis.py`。该测试在 `exam_test` 建立四人样例，用例结束时回滚。样例的一班应交 3 人、未交 1 人、均分 80，两题正确率为 100% 和 50%，二班均分 20。手动演示的两名基础学生与这套样例分开，详见[计算过程](docs/tutorials/gate-05.md)。

## 地址与配置

| 用途 | Windows 上的默认地址 | 配置项 |
| --- | --- | --- |
| 开发库 | `localhost:5432/exam` | `DATABASE_URL` |
| 自动化测试库 | `localhost:5432/exam_test` | `TEST_DATABASE_URL` |
| Redis | `localhost:6379/0` | `REDIS_URL` |

- `POSTGRES_USER`、`POSTGRES_PASSWORD`、`POSTGRES_DB` 用于 PostgreSQL 首次初始化。`POSTGRES_PORT` 决定 Docker 映射到 Windows 的端口，缺省为 `5432`。后端和 Alembic 从项目根目录的 `.env` 读取 `postgresql+psycopg` 连接串，同名环境变量优先。
- 默认 `APP_ENV=development`。设为 `test` 时只使用 `TEST_DATABASE_URL`，缺失、空值或与开发库同名都会停止。pytest 在收集用例前自动设为 `test`，每个数据库用例结束时回滚。切换环境应在启动 Python 进程前完成。
- `JWT_SECRET` 使用初始化脚本生成的随机密钥，至少 32 个字符。`JWT_EXPIRE_MINUTES` 默认为 60 分钟。`SEED_PASSWORD` 只用于创建演示账号。密码不能全为空白、含空字符或超过 72 个 UTF-8 字节。
- 请妥善保留本机 `.env`。Git 只跟踪 `.env.example`。已有数据卷沿用初始化时的数据库密码，单独修改或重新生成 `.env` 无法替服务器改密。遇到密码不符，先检查原配置和同名系统环境变量。

## 日常启停与端口切换

```powershell
# 已初始化过，重新启动并等待服务就绪
docker compose up -d --wait db redis
# 查看最近日志
docker compose logs --tail 30 db redis
# 开发结束后停止容器，保留数据库
docker compose stop
```

PostgreSQL 数据放在具名卷 `pgdata`。**不要用 `docker compose down -v` 排查启动错误**，该选项会删除项目数据卷。

本机 Windows 服务 `postgresql-x64-17` 自动启动后会占用 `5432`。Gate 3 复验时，本机项目已改用 `5433`，两个 PostgreSQL 实例可同时运行。其他电脑仍可沿用默认配置。若 Docker 报 `port is already allocated` 或 `bind` 错误，先查占用。

```powershell
$listeners = Get-NetTCPConnection -State Listen -LocalPort 5432,5433,6379 -ErrorAction SilentlyContinue
$listeners | Select-Object LocalAddress,LocalPort,OwningProcess
$listeners | ForEach-Object { Get-Process -Id $_.OwningProcess } |
    Select-Object -Unique Id,ProcessName,Path
Get-CimInstance Win32_Service -Filter "Name='postgresql-x64-17'" |
    Select-Object Name,State,PathName
```

用 `OwningProcess` 对照进程的 `Id`。如果进程属于 Docker，先用 `docker compose ps` 检查本项目是否已经启动。若进程是 `postgres`，对照进程路径和服务启动路径，确认它们属于同一套 PostgreSQL 安装。无法确认占用者时不要停服务。

**两个实例同时运行**。确认 `5433` 空闲后，在项目根目录的本地 `.env` 做三处修改。若首次初始化遇到端口冲突，脚本已生成此文件。

1. 加入或修改 `POSTGRES_PORT=5433`。
2. 把 `DATABASE_URL` 末尾改成 `@localhost:5433/exam`。
3. 把 `TEST_DATABASE_URL` 末尾改成 `@localhost:5433/exam_test`。

保留其余配置和原密码。运行 `python backend/scripts/init_dev.py`，用 `docker compose port db 5432` 核对输出 `127.0.0.1:5433`，再重启后端。容器内部仍用 `5432`，原数据卷继续使用，`docker compose exec` 命令也无需修改。若以后希望切回默认端口，先确认 `5432` 空闲，再把以上三处一起改回并执行同样的步骤。

## 代码从哪里读

| 路径 | 本阶段用途 |
| --- | --- |
| [docker-compose.yml](docker-compose.yml) | 镜像、端口、数据卷、健康检查 |
| [backend/scripts/init_dev.py](backend/scripts/init_dev.py) | 生成配置、启动、建库和验证 |
| [backend/requirements.txt](backend/requirements.txt) | 后端依赖版本 |
| [配置](backend/app/core/config.py) 和 [会话](backend/app/db/session.py) | 按环境选择数据库，创建引擎与会话工厂 |
| [模型](backend/app/models/) 和 [迁移](backend/alembic/) | 查看表结构、约束和建表顺序 |
| [初始化账号](backend/scripts/seed.py) 和 [认证工具](backend/app/core/security.py) | 演示数据、bcrypt、JWT |
| [应用入口](backend/app/main.py)、[路由](backend/app/api/) 和 [依赖](backend/app/api/deps.py) | HTTP 接口、会话、身份与角色校验 |
| [业务层](backend/app/services/)、[数据访问](backend/app/repositories/) 和 [请求响应模型](backend/app/schemas/) | 课程归属、任务状态、提交和批改事务、数据库查询、输入与输出字段 |
| [分析查询](backend/app/repositories/analysis.py)、[分析服务](backend/app/services/analysis.py) 和 [响应模型](backend/app/schemas/analysis.py) | 班级范围、逐题聚合、区分度、个人趋势、分数段及知识点排行 |
| [backend/tests/](backend/tests/) | 配置、数据库、登录、权限、初始化、师生业务、并发与分析测试 |
| [frontend/](frontend/) | Gate 7 开始接入网页 |
| [docs/tutorials/](docs/tutorials/) | 从 Gate 1 起，每阶段一份入门教程，结合项目代码、动手练习和面试常见问题 |
