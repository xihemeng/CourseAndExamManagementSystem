# Gate 8 全容器化与 CI 验收记录

2026-12-30，Windows PowerShell、Docker Desktop Linux 容器、Edge。候选提交 `0417c30` 的本地验收通过。**远端 CI 待验证**，本地结果不计作 GitHub Actions 通过。

[开发计划](../../BasicSystemDevelopment.md) · [运行与复验](../../README.md#gate-8-全容器模式) · [部署教程](../tutorials/gate-08.md)

## 1. 改动文件

| 文件 | 变更 |
| --- | --- |
| `docker-compose.yml`、`.env.example` | full 配置、健康检查、本机网页端口和附件目录挂载 |
| `backend/Dockerfile`、`backend/.dockerignore` | Python 3.13 环境，排除本机虚拟环境、附件和密钥 |
| `backend/scripts/start.py`、`backend/tests/test_start.py` | 准备演示库、确认扩展、应用已有迁移、启动服务，防止误用开发库和测试库 |
| `frontend/Dockerfile`、`frontend/.dockerignore`、`frontend/nginx.conf` | Node.js 24 构建，Nginx 提供静态网页、前端路由回退和 API 代理 |
| `.github/workflows/ci.yml` | 后端测试、前端检查、从空卷启动全套服务 |
| `README.md`、`docs/tutorials/gate-08.md`、`docs/verification/gate-08.md` | 复现命令、教程和记录 |

未生成新迁移，未更改业务表或 API 契约。

## 2. 全容器启动

以下为项目根目录的命令与实际输出节选。现有数据卷继续使用，后端启用已审核版本。

```text
> docker compose config --services
db
redis
> docker compose --profile full config --services
db
redis
backend
frontend
> docker compose --profile full up -d --build --wait --wait-timeout 150
> docker compose --profile full ps --format "{{.Service}} {{.Health}} {{.Ports}}"
backend healthy
db healthy 127.0.0.1:5433->5432/tcp
frontend healthy 127.0.0.1:8080->80/tcp
redis healthy 127.0.0.1:6379->6379/tcp
> docker compose --profile full exec -T backend python --version
Python 3.13.18
> docker compose --profile full exec -T backend python -m alembic current
5dd02f7906ec (head)
> docker compose --profile full exec -T backend python -m scripts.seed --demo
exam_demo: added 0 classes, 0 users, 0 courses, 0 enrollments, 0 assignments, 0 submissions
```

另建临时 Compose 项目，复用刚构建的镜像，取消端口发布，使用空的内存卷隔离数据库、Redis 和附件。在该环境中首次启动、执行两次 `--demo`，再新建独立 `exam_test`，启用 vector，切换到测试配置，执行 `python -m alembic upgrade head` 和 `python -m pytest -q -p no:cacheprovider`。测试完成后已移除临时项目。

```text
exam_demo: vector 1.0.0
INFO  [alembic.runtime.migration] Running upgrade  -> 5dd02f7906ec, init schema
INFO:     Application startup complete.
exam_demo: added 2 classes, 23 users, 2 courses, 20 enrollments, 6 assignments, 40 submissions
exam_demo: added 0 classes, 0 users, 0 courses, 0 enrollments, 0 assignments, 0 submissions
CREATE EXTENSION
INFO  [alembic.runtime.migration] Running upgrade  -> 5dd02f7906ec, init schema
86 passed in 12.87s
```

## 3. 浏览器与持久化

在 `frontend/` 使用 Gate 7 脚本对接 Nginx。此次新增一门验收课和两项任务，作业打 0 分，测试打 10 分。包含两班选课、任务编辑、发布、重交、批改、公布、查分、三类分析及未授权、跨班、冲突和超时恢复。

```text
> $env:UI_URL = 'http://127.0.0.1:8080'
> npm run verify
H1 class means 71.25 / 55, distributions, rankings, questions and personal trends passed
验收1798617102828 enrolled
验收1798617102828作业 /tasks/19
download verified submission-53.bin
download verified submission-53.bin
验收1798617102828作业 passed
验收1798617102828测验 /tasks/20
blank warning, interrupted requests, receipt lookup, 409 and reload passed
验收1798617102828测验 passed
401 passed, no page errors
```

以下命令在项目根目录执行。重建两个应用容器后，下载并校验附件内容为 `gate7`。随后仅保留数据库和 Redis，宿主机原有 FastAPI、Vite 也能下载该文件。最后恢复 full 再查一次。

```text
> docker compose --profile full up -d --build --force-recreate --no-deps --wait --wait-timeout 120 backend frontend
> $env:UI_URL = 'http://127.0.0.1:8080'
> $env:CHECK_PATH = '/tasks/19'
> npm --prefix frontend run verify
download verified submission-53.bin
> docker compose --profile full stop frontend backend
> docker compose up -d --wait db redis
> docker compose --profile full ps --format "{{.Service}} {{.Health}}"
db healthy
redis healthy
> $env:UI_URL = 'http://127.0.0.1:5173'
> npm --prefix frontend run verify
download verified submission-53.bin
> docker compose --profile full up -d --wait --wait-timeout 120
> $env:UI_URL = 'http://127.0.0.1:8080'
> npm --prefix frontend run verify
download verified submission-53.bin
```

## 4. 本地质量检查与远端验收条件

后端在 `backend/` 虚拟环境中执行，前端在 `frontend/` 执行。ESLint 退出码 0。镜像构建时 npm 提示锁定的 ESLint 9.39.5 已停止支持，本阶段沿用 Gate 7 依赖。

```text
> ruff check .
All checks passed!
> python -m pytest -q
86 passed in 21.96s
> npm run lint
> eslint src verify.mjs vite.config.ts
> npm run build
✓ 2987 modules transformed.
✓ built in 4.51s
```

需在 [GitHub Actions](https://github.com/xihemeng/CourseAndExamManagementSystem/actions) 核对推送提交对应的 `backend`、`frontend`、`full` 三项结果，并记录运行链接。三项均成功后方可将 Gate 8 标记为通过。
