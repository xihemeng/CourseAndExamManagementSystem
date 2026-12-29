# 课程与考试管理系统

已完成 Gate 0～2。Docker Desktop 运行 PostgreSQL 16 和 Redis 7。开发库 `exam` 与测试库 `exam_test` 均已启用 `vector`，并通过 Alembic 建立 10 张业务表。现在可以在本机运行数据库测试。账号、API 与网页留到后续阶段。

[开发计划](BasicSystemDevelopment.md) · [Gate 1 环境教程](docs/tutorials/gate-01.md) · [Gate 2 数据库教程](docs/tutorials/gate-02.md) · [Gate 0～1 验收](docs/verification/gate-00-01.md) · [Gate 2 验收](docs/verification/gate-02.md)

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

本机的 `5432` 和 `6379` 需可用。若同时安装了 Windows 版 PostgreSQL，先看[端口切换说明](#日常启停与端口切换)。两个服务都只向本机开放。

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

## 地址与配置

| 用途 | Windows 上的地址 | 配置项 |
| --- | --- | --- |
| 开发库 | `localhost:5432/exam` | `DATABASE_URL` |
| 自动化测试库 | `localhost:5432/exam_test` | `TEST_DATABASE_URL` |
| Redis | `localhost:6379/0` | `REDIS_URL` |

- `POSTGRES_USER`、`POSTGRES_PASSWORD`、`POSTGRES_DB` 用于 PostgreSQL 首次初始化。后端和 Alembic 都从项目根目录的 `.env` 读取 `postgresql+psycopg` 连接串，同名环境变量优先。
- 默认 `APP_ENV=development`。设为 `test` 时只使用 `TEST_DATABASE_URL`，缺失、空值或与开发库同名都会停止。pytest 在收集用例前自动设为 `test`，每个数据库用例结束时回滚。切换环境应在启动 Python 进程前完成。
- `JWT_SECRET`、`JWT_EXPIRE_MINUTES` 和 `SEED_PASSWORD` 供 Gate 3 使用。模板将登录有效期预设为 60 分钟。当前没有创建应用账号。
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

本机 Windows 服务 `postgresql-x64-17` 和项目容器都使用 `5432`。两者交替使用即可。该 Windows 服务的启动类型仍为自动，电脑重启后若 Docker 报 `port is already allocated` 或 `bind` 错误，先查占用。

```powershell
$listeners = Get-NetTCPConnection -State Listen -LocalPort 5432,6379 -ErrorAction SilentlyContinue
$listeners | Select-Object LocalAddress,LocalPort,OwningProcess
$listeners | ForEach-Object { Get-Process -Id $_.OwningProcess } |
    Select-Object -Unique Id,ProcessName,Path
Get-CimInstance Win32_Service -Filter "Name='postgresql-x64-17'" |
    Select-Object Name,State,PathName
```

用 `OwningProcess` 对照进程的 `Id`。如果进程属于 Docker，先用 `docker compose ps` 检查本项目是否已经启动。若进程是 `postgres`，对照进程路径和服务启动路径，确认它们属于同一套 PostgreSQL 安装。无法确认占用者时不要停服务。

**要用项目的 PostgreSQL 16**，仅在确认本机 PostgreSQL 17 占用了该端口、没有其他使用者且可以暂停时，才在管理员 PowerShell 执行 `Stop-Service -Name postgresql-x64-17`，然后回项目根目录运行 `python backend/scripts/init_dev.py`。

**要恢复本机 PostgreSQL 17**，先在项目根目录运行 `docker compose stop db` 释放端口，再在管理员 PowerShell 执行 `Start-Service -Name postgresql-x64-17`。此时 `localhost:5432` 指向本机 PostgreSQL 17，项目数据库暂停，两个实例的数据各自保留。单独停止 `db` 不会停止 Redis。

## 代码从哪里读

| 路径 | 本阶段用途 |
| --- | --- |
| [docker-compose.yml](docker-compose.yml) | 镜像、端口、数据卷、健康检查 |
| [backend/scripts/init_dev.py](backend/scripts/init_dev.py) | 生成配置、启动、建库和验证 |
| [backend/requirements.txt](backend/requirements.txt) | 后端依赖版本 |
| [配置](backend/app/core/config.py) 和 [会话](backend/app/db/session.py) | 按环境选择数据库，创建引擎与会话工厂 |
| [模型](backend/app/models/) 和 [迁移](backend/alembic/) | 查看表结构、约束和建表顺序 |
| [backend/tests/](backend/tests/) | 配置保护、数据库约束和事务隔离测试 |
| [frontend/](frontend/) | Gate 7 开始接入网页 |
| [docs/tutorials/](docs/tutorials/) | 从 Gate 1 起，每阶段一份入门教程，结合项目代码、动手练习和面试常见问题 |
