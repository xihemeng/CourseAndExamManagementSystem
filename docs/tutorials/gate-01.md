# Gate 1 · 从一条命令看懂 Web 项目的数据库

假设你准备写一个自动化测试。测试要创建学生、模拟交卷，最后清理自己写入的数据。你平时演示用的学生和成绩，也在这台电脑上。**在运行测试前，你能说清它将连接哪个数据库吗？**

这节课从这个问题出发。你会用 PowerShell 查出两个库的名字，跟着 Python 代码看它们怎样被创建，再亲手验证数据库能否做一次向量计算。所有练习都在项目根目录执行，无需编写网页、安装数据库客户端或创建业务表。

[回到 README](../../README.md) · [打开 Compose 配置](../../docker-compose.yml) · [打开初始化脚本](../../backend/scripts/init_dev.py)

## 1. 先拿到一个看得懂的结果

打开 Docker Desktop。在能看到 `docker-compose.yml` 的文件夹打开 PowerShell。脚本会自动生成本机 `.env` 和随机密码，无需手动复制模板。已有配置会保留。如果电脑还装了 PostgreSQL，请先按 [README 的端口切换说明](../../README.md#日常启停与端口切换)确认 `5432` 可用。

```powershell
python backend/scripts/init_dev.py
docker compose ps
```

第一次需要下载镜像。再次运行时，第一条命令会打印类似下面的几行，第二条命令会另列一张容器状态表。

```text
db: running (healthy) 127.0.0.1:5432->5432/tcp
redis: running (healthy) 127.0.0.1:6379->6379/tcp
exam_test already exists, skipping createdb
exam: vector 1.0.0
exam_test: vector 1.0.0
Redis: PONG
```

`db` 和 `redis` 是两个服务。`exam` 和 `exam_test` 是同一个 PostgreSQL 服务管理的两个数据库。版本号会随镜像更新。现在先看两个库是否分别有一行 `vector`，以及最后有没有 `PONG`。

接着复制这条只读命令。

```powershell
docker compose exec -T db psql -U exam -d exam_test -c "SELECT current_database(), current_user;"
```

```text
 current_database | current_user
------------------+--------------
 exam_test        | exam
```

从左到右读这条命令。

| 片段 | 实际做了什么 |
| --- | --- |
| `docker compose exec -T db` | 在正在运行的 `db` 容器里执行程序。`-T` 关闭交互终端，方便脚本读取输出 |
| `psql` | 启动 PostgreSQL 自带的命令行客户端 |
| `-U exam` | 以数据库用户 `exam` 的身份连接 |
| `-d exam_test` | 选择数据库 `exam_test` |
| `-c "SELECT …"` | 执行一次查询，打印结果并退出 |

**先猜再试。** 把 `-d exam_test` 换成 `-d exam`，哪一列会变？运行后左列变成 `exam`，右列仍是 `exam`。`-U` 管身份，`-d` 管目标库。即使两个名字恰好相同，它们也各有用途。

## 2. 网页、后端和数据库分别在哪儿

想象学生在网页上点击“交卷”。后续阶段的程序会沿着这条路径工作。

```text
学生浏览器 → 发出 HTTP 请求 → Windows 上的 Python 后端
                                 │  核对学生身份、选课记录、截止时间
                                 ├─ localhost:5432 → db 容器 → exam
                                 └─ localhost:6379 → redis 容器（后续可作缓存）

自动化测试 → 使用测试配置的 Python 后端 → localhost:5432 → exam_test
```

Gate 1 已经跑起来的是图右侧的两个服务。浏览器、交卷接口、自动选择测试库的保护逻辑都留到后面。此时在浏览器打开 `localhost:5432` 看不到网页，PostgreSQL 在这个端口接收的是数据库协议消息。

**面试题 1　浏览器为什么不直接操作数据库？**

学生可以改动浏览器发出的请求。后端要根据已登录身份核对权限，再决定能否写入答卷。如果把数据库密码发给网页，能拿到它的人就可能跳过这些检查。这个项目把数据库连接信息放在后端可读取的配置中。

**面试题 2　PostgreSQL 和 Redis 怎么分工？**

答卷、分数、选课关系需要长期保存，还要保证一份答卷的多行记录一起成功或一起失败。这类工作交给支持事务和约束的 PostgreSQL。Redis 可以暂存能重新计算的热点结果，例如后续的分析摘要。缓存过期时，仍能用数据库里的原始记录计算。当前仅验证 Redis 能响应，还没有业务读写缓存。

## 3. 读懂端口和数据卷

打开 [docker-compose.yml](../../docker-compose.yml)，先看 `db` 下的这几行。

```yaml
image: pgvector/pgvector:pg16
environment:
  POSTGRES_USER: ${POSTGRES_USER:?Set POSTGRES_USER in .env}
  POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD in .env}
  POSTGRES_DB: ${POSTGRES_DB:?Set POSTGRES_DB in .env}
ports:
  - "127.0.0.1:5432:5432"
volumes:
  - pgdata:/var/lib/postgresql/data
```

| 概念 | 对应代码 | 如何理解 |
| --- | --- | --- |
| 镜像 | `pgvector/pgvector:pg16` | 打包好的 PostgreSQL 16 和扩展文件，可用来启动容器 |
| 环境变量 | `environment` | Compose 读取配置，把这三项传入容器。`${变量名:?提示}` 表示变量缺失或为空时停止并显示提示 |
| 容器 | `db` 服务启动出来的实例 | 运行数据库进程，有自己的网络空间和文件系统 |
| 端口映射 | `127.0.0.1:5432:5432` | 依次是宿主机监听地址、宿主机端口、容器端口 |
| 具名卷 | `pgdata` | Docker 管理的存储空间，挂到 PostgreSQL 写入数据的目录 |

**实操。** 用下面的命令查看 Windows 端的监听地址。

```powershell
docker compose port db 5432
docker compose port redis 6379
```

本机分别返回 `127.0.0.1:5432` 和 `127.0.0.1:6379`。`127.0.0.1` 是 IPv4 回环地址，所以本项目仅允许从本机端口访问。Windows 上的 Python 可以用 `localhost` 连接。

这次搭建时，电脑上原有的 PostgreSQL 17 已经监听了 `5432`。Docker 也想用它，于是启动失败。暂停 Windows 服务后，Docker 中的 PostgreSQL 16 才能接管这个端口。**端口数字相同，也可能连到不同的数据库进程。** 遇到类似问题，先按 [README](../../README.md#日常启停与端口切换) 检查谁在监听。

**面试题 3　把后端也装进容器后，连接地址还写 `localhost` 吗？**

`localhost` 指向发起连接的那台主机或那个容器自身。在同一 Compose 网络里，另一个后端容器可以通过服务名找到数据库，地址写成 `db:5432`。当前 Python 在 Windows 上运行，保留 `localhost:5432`。

**面试题 4　删掉容器，数据会怎样？**

看数据库把文件写到了哪里。本项目把数据目录挂载到 `pgdata`。这次验收时，重建 `db` 容器并挂回同一个卷，两个库和扩展都还在。平时停止服务用 `docker compose stop` 即可。卷能跨容器保留数据，但误删、误写后仍需要备份才能恢复。

## 4. 为什么要等到 healthy

容器进程启动后，PostgreSQL 第一次运行还需要初始化数据目录。这段时间里，立刻执行建库命令有可能失败。看看服务如何报告自己已经就绪。

```yaml
healthcheck:
  test: ["CMD-SHELL", 'pg_isready -h 127.0.0.1 -U "$${POSTGRES_USER}" -d "$${POSTGRES_DB}"']
  interval: 5s
  timeout: 3s
  retries: 12
  start_period: 10s
```

`pg_isready` 检查服务器是否接受连接。双美元符号让 Compose 把一个 `$` 留给容器内的 shell，由它读取容器的环境变量。这里的 `127.0.0.1` 指向 `db` 容器自己。

[初始化脚本](../../backend/scripts/init_dev.py) 里有这样一行。

```python
compose("up", "-d", "--wait", "--wait-timeout", "120", "db", "redis")
```

`compose()` 是项目写的小函数，把这些参数交给 `docker compose`。`-d` 让服务在后台运行，`--wait` 等待健康检查通过，`--wait-timeout` 限制等待时间。脚本还用 `subprocess.run(..., check=True)` 让失败的命令中断后续步骤。

**面试题 5　`healthy` 能证明应用可以登录数据库吗？**

只能证明健康检查所测的条件成立。试着把下面三条命令各自能证明的事情说出来。

```powershell
docker compose exec -T db pg_isready -h 127.0.0.1 -U exam -d exam
docker compose exec -T db psql -U exam -d exam -c "SELECT current_database();"
docker compose exec -T redis redis-cli ping
```

第一条报告 `accepting connections`。第二条证明容器内可以执行查询，返回 `exam`。第三条收到 Redis 的 `PONG`。三条命令都在容器里运行。要确认 Windows 应用的地址和密码也正确，还得从 Windows 按对应配置登录。[验收记录](../verification/gate-00-01.md)里有这一步的结果。

## 5. 两个库怎样创建，为什么能反复运行

初始化空数据卷时，PostgreSQL 镜像会根据 `POSTGRES_DB=exam` 创建开发库。脚本接着处理测试库。

```python
exists = sql("exam", "SELECT 1 FROM pg_database WHERE datname = 'exam_test';")
if exists == "1":
    print("exam_test already exists, skipping createdb")
else:
    compose("exec", "-T", "db", "createdb", "-U", "exam", "exam_test")
    print("Created exam_test")
```

`pg_database` 是 PostgreSQL 自带的数据库目录。`WHERE` 只保留名字匹配的行，`SELECT 1` 表示找到了就返回数字 1。`psql` 把查询结果写成文本，脚本用 `-At` 去掉表头和排版，再用 `strip()` 清理换行，因此 Python 比较的是字符串 `"1"`。

**动手观察。** 现在运行一次目录查询，再运行一次初始化。

```powershell
docker compose exec -T db psql -U exam -d exam -c "SELECT datname, oid FROM pg_database WHERE datname IN ('exam', 'exam_test') ORDER BY datname;"
python backend/scripts/init_dev.py
```

你会看到两条库记录。`oid` 是当前数据库集群里对象的内部编号，各人的编号可以不同。脚本会提示已跳过 `createdb`。再次执行第一条查询，检查两行编号是否保持不变。

**面试题 6　什么叫幂等？**

对同一环境重复执行操作，执行一次和多次得到的目标状态相同。这里的目标是保留一份配置、两个指定数据库，每个库都启用 `vector`。已有 `.env` 就保留，已有库就跳过，已有扩展用 `IF NOT EXISTS` 处理。两次运行可以打印不同的提示。

**追问　幂等就能防止并发冲突吗？** 两个脚本如果同时查询，都可能发现库还不存在，再同时尝试创建。这个脚本适合本机按顺序重复执行。后续多人同时交卷时，还需要数据库唯一约束和事务处理竞争。

## 6. 亲手算一次向量距离

镜像包含扩展文件，PostgreSQL 还需要在每个使用它的数据库里登记扩展。因此脚本会循环两次。

```python
for database in ("exam", "exam_test"):
    sql(database, "CREATE EXTENSION IF NOT EXISTS vector;")
```

分别查看扩展清单。`\dx` 是 `psql` 的快捷命令。

```powershell
docker compose exec -T db psql -U exam -d exam -c "\dx"
docker compose exec -T db psql -U exam -d exam_test -c "\dx"
```

找到 `vector` 那一行，再试一个可以心算的例子。把两个向量想成平面上的两点 `(1,2)` 和 `(4,6)`。横向相差 3，纵向相差 4。两点直线距离为 `√(3² + 4²) = 5`。

```powershell
docker compose exec -T db psql -U exam -d exam_test -c "SELECT '[1,2]'::vector <-> '[4,6]'::vector AS distance;"
```

`::vector` 将文本转成向量，`<->` 计算欧氏距离，`AS distance` 给结果列起名。若返回 `5`，就证明测试库实际能执行这个运算。将 `-d exam_test` 换为 `-d exam` 再试一次，开发库也应该返回 `5`。这个实验只计算两个常量，不会写入任何记录。后续才会考虑把课程资料转成向量并检索相近内容。

## 7. 回到开头，怎样防止测试写错库

打开 [.env.example](../../.env.example) 看两个地址。这里展示的是占位符。

```dotenv
DATABASE_URL=postgresql+psycopg://exam:REPLACE_DB_PASSWORD@localhost:5432/exam
TEST_DATABASE_URL=postgresql+psycopg://exam:REPLACE_DB_PASSWORD@localhost:5432/exam_test
```

从左到右依次是数据库与驱动、用户名和密码、主机与端口、目标库名。`psycopg` 是后面 Python 用来和 PostgreSQL 通信的驱动。两条地址的区别在最后一个斜杠后。`postgresql+psycopg://` 供 Python 的 SQLAlchemy 使用，不能直接把整条地址传给 `psql`。本课的 `psql` 命令分别指定了用户和库名。

**关键判断。** 有两个库，只说明有两个可选目标。现在同一个 `exam` 用户能连到两个库。如果测试代码误读 `DATABASE_URL`，它仍能写入开发库。Gate 2 将在建立数据库会话前切换环境，让测试程序只从 `TEST_DATABASE_URL` 读取连接地址。配置缺失或目标与开发库相同时，程序必须立即停止。

最后检查一遍 Git 实际保存了什么。

```powershell
git check-ignore -v .env
git ls-files -- .env
git ls-files -- .env.example
```

依次应看到 `.gitignore` 匹配规则、空输出、`.env.example`。第一条查忽略规则，后两条查 Git 跟踪的文件。`.gitignore` 对已经被跟踪的文件不会自动取消跟踪，所以两种检查都值得做。不要把本机 `.env` 或包含完整密码的连接串贴到截图里。

## 课后自测

先遮住右栏，试着用自己的话回答。能把答案和上面的某条命令对应起来，就可以继续学习 Gate 2。

| 现象 | 下一步和理由 |
| --- | --- |
| `docker compose ps` 只有两个服务，测试库丢了吗？ | 在 `db` 中查 `pg_database`。一个 PostgreSQL 实例能管理多个数据库 |
| 数据库用户是 `exam`，能判断连的是开发库吗？ | 执行 `SELECT current_database();`。用户名只表示身份 |
| 开发库的向量查询成功，测试库提示类型不存在 | 在 `exam_test` 中运行 `\dx`，缺少扩展时重新执行初始化脚本 |
| 重启电脑后容器无法使用 `5432` | 先查监听进程。Windows 的 PostgreSQL 服务可能已自动启动 |
| 脚本第二次显示 `already exists`，是否要删库重来？ | 保留原库，检查两个版本号和 `PONG`。跳过已有资源正是预期行为 |
