# Gate 8 · 从浏览器请求追到容器和数据库

[上节课 · 交卷与回执](gate-07.md) · [启动命令](../../README.md#gate-8-全容器模式) · [验收记录](../verification/gate-08.md)

## 1. 为什么切换运行模式时不用改前端代码？

在开发模式和全容器模式分别打开一门课，在浏览器网络面板找到 `GET /api/v1/courses`。浏览器始终向当前网页所在的地址请求数据，两种模式由不同的服务转发。

| 浏览器入口 | 转发者 | 后端地址 | 数据库地址 |
| --- | --- | --- | --- |
| `127.0.0.1:5173` | [Vite](../../frontend/vite.config.ts) | 宿主机 `127.0.0.1:8000` | `.env` 中的宿主机端口 |
| `127.0.0.1:8080` | [Nginx](../../frontend/nginx.conf) | Compose 网络中的 `backend:8000` | `db:5432/exam_demo` |

前端的生产构建由 Node.js 24 生成。打开 [frontend/Dockerfile](../../frontend/Dockerfile)，第二个 `FROM` 开始使用 Nginx，只复制构建产物和站点配置。直接刷新 `/tasks/19` 一类地址时，Nginx 返回 `index.html`，React Router 接管页面，再通过 API 读取任务数据。实际任务 ID 以自己的演示库为准。

## 2. 怎样判断服务可以接收请求？

在项目根目录执行以下命令，观察 [Compose](../../docker-compose.yml) 的两套服务清单和 [启动脚本](../../backend/scripts/start.py) 的日志。

```powershell
docker compose config --services
docker compose --profile full config --services
docker compose --profile full ps
docker compose --profile full logs --tail 30 backend
```

默认清单只有 db、redis。启用 full 后增加 backend、frontend。PostgreSQL 与 Redis 的健康检查通过后，后端才开始准备演示库。它先连接维护库查询目标库是否存在，在事务外按需建库，切到演示库启用并查询 vector 版本，再让 Alembic 升级到已审核的最新版本。任何一步失败都会阻止 Web 服务启动。最后，后端能返回 OpenAPI 文档，前端才开始启动。

**练习**　比较首次启动和重启日志。已有库达到 head 时不会重复执行建表迁移。演示账号需要手动运行 `python -m scripts.seed --demo` 初始化，命令必须在使用演示库的环境中执行。

## 3. 为什么重建容器后能下载原附件？

[附件服务](../../backend/app/services/attachments.py) 把随机文件标识保存到数据库，文件内容写进 `backend/uploads`。Compose 将宿主机目录挂载到后端容器的同一路径。重建容器后，PostgreSQL 仍能查到原答卷，后端仍能按标识找到文件。Nginx 不公开这个目录，下载时必须经过后端的身份校验。

按 README 上传后重建两个应用容器，再下载同一附件。若能看到答卷却下载失败，先核对数据库与附件目录是否配套，再查挂载路径和写权限。只恢复数据库备份无法恢复丢失的文件内容。

## 4. CI 的三个任务各能发现哪些问题？

- **backend** 在独立的 `exam_test` 上验证扩展、迁移、pytest 和 Ruff，可以发现新环境缺依赖或数据库约束与模型不一致。
- **frontend** 按锁文件安装，运行 ESLint 和生产构建，可以发现类型错误、无效导入和构建配置问题。
- **full** 从空卷启动四个容器，创建演示数据，检查上传目录、页面刷新和 API 路由。未登录访问个人信息应收到 401，若反而收到 200 的 HTML，先检查 API 是否被前端页面回退规则截获。

**常见面试问题**　CI 通过后还需要什么验证？三项任务没有操作完整的师生页面，也没有检查重建后的附件内容。发布前仍应按 README 指定 `UI_URL` 运行浏览器验收，重建应用容器后再用 `CHECK_PATH` 核对文件。
