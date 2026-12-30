# Gate 3 后端、认证与基础账号验收记录

2026-12-30 在 Windows PowerShell、Python 3.13.2 和 Docker Desktop 上验收。**Gate 3 通过，Gate 4 的前置条件已满足。** 学生可以注册、登录和查询个人信息。教师和管理员由初始化脚本创建。没有增加课程接口或修改 Gate 2 的表结构。

[启动与账号](../../README.md#gate-3-账号与登录) · [Gate 3 入门教程](../tutorials/gate-03.md) · [开发计划](../../BasicSystemDevelopment.md)

## 1. 改动文件

| 路径 | 用途 |
| --- | --- |
| `.env.example`、`docker-compose.yml` | 说明演示密码，可配置本机 PostgreSQL 端口，默认仍为 5432 |
| `backend/requirements.txt` | 固定 FastAPI、Uvicorn、bcrypt、Passlib、PyJWT、表单和测试依赖版本 |
| `backend/app/core/{config.py,security.py,errors.py}` | 认证与初始化配置、密码哈希、JWT 签发与验证、领域异常 |
| `backend/app/repositories/{__init__.py,users.py}` | 用户和班级查询、写入与唯一账号冲突处理 |
| `backend/app/schemas/{__init__.py,auth.py}` | 注册请求、个人资料、令牌与错误响应 |
| `backend/app/services/{__init__.py,auth.py}` | 学生注册事务、登录和当前用户查询 |
| `backend/app/api/{__init__.py,auth.py,deps.py}` | API 前缀、认证路由、数据库会话与角色依赖 |
| `backend/app/main.py` | 应用工厂、CORS、异常处理和正式路由 |
| `backend/scripts/{__init__.py,seed.py}` | 添加两个班级和五个开发账号 |
| `backend/tests/{conftest.py,test_auth.py,test_seed.py}` | 隔离测试密钥、接口权限、初始化与回滚用例 |
| `README.md`、`docs/tutorials/gate-03.md`、`docs/verification/gate-03.md` | 启动步骤、入门教程和本记录 |

本机 `.env` 和 `backend/.venv/` 均由 Git 忽略。下面是本次命令及输出节选，未收录密钥、密码、哈希值或令牌。

## 2. 环境与数据保留

首次验收使用默认端口。恢复工作时 Windows 的 `postgresql-x64-17` 已占用 `5432`。为同时运行两个实例，本机将 `POSTGRES_PORT` 和两条 URL 的端口设为 `5433`。保留 Windows 服务、容器内部端口、已有密码及具名卷。项目根目录运行结果如下。

```text
> docker desktop start --timeout 120
✓ Starting Docker Desktop
> docker volume inspect courseandexammanagementsystem_pgdata --format '{{.Name}}'
courseandexammanagementsystem_pgdata
> python backend/scripts/init_dev.py
Keeping existing .env
db: running (healthy) 127.0.0.1:5433->5432/tcp
redis: running (healthy) 127.0.0.1:6379->6379/tcp
exam_test already exists, skipping createdb
exam: vector 1.0.0
exam_test: vector 1.0.0
Redis: PONG
> docker compose port db 5432
127.0.0.1:5433
```

此后 Python、Uvicorn、Alembic 和 pytest 均在已激活虚拟环境的 `backend/` 中运行。

```text
> python --version
Python 3.13.2
> python -m pip install --no-index --disable-pip-version-check -r requirements.txt -q
> python -m pip check
No broken requirements found.
```

以上安装命令用于复核本机已装好的包。首次安装请按 README 使用 `python -m pip install -r requirements.txt`。

## 3. 基础账号与幂等性

```text
> $env:APP_ENV='development'
> python -m scripts.seed --base
exam: added 2 classes, 5 users
> python -m scripts.seed --base
exam: added 0 classes, 0 users
```

在开发库执行只读查询核对班级归属和哈希数量。

```powershell
docker compose exec -T db psql -U exam -d exam -c 'SELECT u.username, u.name, u.role, c.code, c.name AS class_name FROM users u LEFT JOIN classes c ON c.id = u.class_id ORDER BY u.username;' -c 'SELECT count(*) AS users, count(DISTINCT password_hash) AS different_hashes FROM users;'
```

```text
 username |  name  |  role   | code | class_name
----------+--------+---------+------+------------
 admin    | 管理员 | admin   |      |
 student1 | 学生甲 | student | C01  | 一班
 student2 | 学生乙 | student | C02  | 二班
 teacher1 | 张老师 | teacher |      |
 teacher2 | 李老师 | teacher |      |
(5 rows)

 users | different_hashes
-------+------------------
     5 |                5
(1 row)
```

换端口重启后，在再次初始化前先查到 `users` 仍为 5 行。重复运行 `--base` 仍为 `added 0 classes, 0 users`。另在临时终端将环境设为测试，初始化命令会拒绝写入。

```text
> $env:APP_ENV='test'
> python -m scripts.seed --base
Seed data is only for development. APP_ENV must be development.
```

## 4. 正式服务与 Swagger 操作

```text
> $env:APP_ENV='development'
> uvicorn app.main:app --reload --port 8000
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
INFO:     Application startup complete.
```

从另一个终端查询接口契约。测试用教师路由未出现在路径清单中。

```text
> $spec = Invoke-RestMethod 'http://127.0.0.1:8000/openapi.json'
> $spec.paths.PSObject.Properties.Name
/api/v1/auth/register
/api/v1/auth/login
/api/v1/auth/me
> $spec.components.securitySchemes.OAuth2PasswordBearer.flows.password.tokenUrl
/api/v1/auth/login
```

在隔离的无头 Edge 中用 Playwright 打开 [Swagger](http://127.0.0.1:8000/docs)。先展开 `/api/v1/auth/me`，点击 Try it out 和 Execute。再通过 Authorize 依次登录学生、教师，两次登录后分别执行查询并退出，最后在退出状态再次查询。输入账号前将页面网络请求限制到本机项目服务。下方为页面响应检查输出，`None` 表示对应字段缺失或值为 `null`。Playwright 只用于本机验收，日常启动和 pytest 无需安装它。

```text
/docs 200
Swagger GET /me 401 None None None None
Swagger POST /login student1 200
Swagger GET /me 200 student1 student C01 一班
Swagger POST /login teacher1 200
Swagger GET /me 200 teacher1 teacher None None
Swagger GET /me 401 None None None None
Swagger UI OK
```

另向 Uvicorn 实际发出表单登录和带 Bearer 请求头的查询请求。五个账号的两步响应均为 200，姓名、角色和班级与上表一致。未携带令牌和请求测试专用路由时，实际结果如下。

```text
anonymous: 401 {'detail': '请先登录'} Bearer
/test/teacher 404
```

## 5. 约束、权限与回归结果

```text
> pytest -q tests/test_auth.py -k 'register_login or registration_rejects_privileged or unknown_class'
5 passed, 12 deselected in 4.41s
> pytest -q tests/test_auth.py -k 'login_uses_form or bad_credentials'
2 passed, 15 deselected in 3.67s
> pytest -q tests/test_auth.py::test_teacher_route_checks_database_role
1 passed in 3.69s
> pytest -q tests/test_auth.py tests/test_seed.py
20 passed in 7.99s
> $env:APP_ENV='development'
> pytest -q --tb=short
...........................................                              [100%]
43 passed in 8.98s
```

| 验证内容 | 实际结果 |
| --- | --- |
| 用存在的班级代码注册，登录，再查资料 | 201、200、200，响应只包含公开字段 |
| 未知班级、重复账号、额外指定角色或班级 ID | 分别为 400、409、422，未覆盖原用户 |
| 登录时误发 JSON、账号不存在、密码错误 | 422、401、401。错误响应不回显密码 |
| 令牌缺失、无效、过期或用户不存在 | 401，身份错误带 `WWW-Authenticate: Bearer` |
| 独立测试应用的 `/test/teacher` | 学生 403、教师 200。教师改为管理员后，用原令牌再访问返回 403 |
| 浏览器预检请求 | 允许 `http://localhost:5173`。对端口 5174 的请求不返回允许来源头 |
| 初始化冲突及重复执行 | 角色冲突时回滚，同一账号再次初始化时不重置密码 |

还验证了 72 个 UTF-8 字节的密码上限、令牌有效期和环境区分、内部错误信息保护，以及教程中哈希练习的输出 `False`、`True`、`False`。

分别在两个环境中运行 `alembic check`，均得到 `No new upgrade operations detected.`。通过 `SessionLocal` 查询当前库、`alembic_version` 和每张业务表的记录数，结果如下。

```text
exam 5dd02f7906ec
{'classes': 2, 'users': 5, 'courses': 0, 'course_classes': 0, 'course_materials': 0, 'assignments': 0, 'enrollments': 0, 'questions': 0, 'submissions': 0, 'submission_answers': 0}
exam_test 5dd02f7906ec
{'classes': 0, 'users': 0, 'courses': 0, 'course_classes': 0, 'course_materials': 0, 'assignments': 0, 'enrollments': 0, 'questions': 0, 'submissions': 0, 'submission_answers': 0}
```

Gate 4 可以复用师生账号、班级、会话和身份依赖，开始实现建课与选课。课程归属、作业和测试时段、批改以及成绩发布的业务校验留到下一阶段。
