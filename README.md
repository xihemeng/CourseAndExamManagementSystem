# 课程与考试管理系统

已完成 Gate 0～3。Docker Desktop 运行 PostgreSQL 16 和 Redis 7，Windows 上的 FastAPI 后端提供学生注册、登录和个人信息查询。初始化开发库后可用五个演示账号在 [Swagger](http://127.0.0.1:8000/docs) 操作。业务网页从 Gate 7 开始接入。

[开发计划](BasicSystemDevelopment.md) · [Gate 1 环境教程](docs/tutorials/gate-01.md) · [Gate 2 数据库教程](docs/tutorials/gate-02.md) · [Gate 3 登录与权限教程](docs/tutorials/gate-03.md)

验收记录可按阶段查看 [Gate 0～1](docs/verification/gate-00-01.md)、[Gate 2](docs/verification/gate-02.md)、[Gate 3](docs/verification/gate-03.md)。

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
| [应用入口](backend/app/main.py)、[路由](backend/app/api/auth.py) 和 [依赖](backend/app/api/deps.py) | HTTP 接口、会话、身份与角色校验 |
| [业务层](backend/app/services/auth.py)、[数据访问](backend/app/repositories/users.py) 和 [请求响应模型](backend/app/schemas/auth.py) | 注册事务、用户查询、输入与输出字段 |
| [backend/tests/](backend/tests/) | 配置、数据库、登录、权限和初始化测试 |
| [frontend/](frontend/) | Gate 7 开始接入网页 |
| [docs/tutorials/](docs/tutorials/) | 从 Gate 1 起，每阶段一份入门教程，结合项目代码、动手练习和面试常见问题 |
