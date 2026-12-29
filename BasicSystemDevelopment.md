# 基础系统开发流程文档（Development Guide）

> 本文供开发者和 coding agent 按 Gate 0～8 顺序执行。每次只实现一个阶段，通过验收后再进入下一阶段。
>
> 基础系统覆盖身份认证、班级与选课、作业与测试、批改与查分、试题分析、个人与班级分析，并为 RAG 答疑和错题推荐预留接口。
>
> **测试**指学生参加的课程测验或考试。文中的单元测试、接口测试和 `pytest` 用于验证软件行为。

---

## 0. 总体原则（所有阶段必须遵守）

1. **分层**　模型与迁移 → 数据访问 → service 业务逻辑 → 路由与 schema → 前端。路由处理 HTTP，service 处理业务规则和事务，前端通过 API 访问数据。
2. **契约先行**　用 `/docs` 验证接口，前端按 `/openapi.json` 中的字段和类型对接。下文业务接口统一省略 `/api/v1` 前缀。
3. **迁移可回滚**　所有表结构变更通过 Alembic 管理。自动生成迁移后，先人工检查 `upgrade` 和 `downgrade`，再执行迁移。
4. **小步提交**　Gate 0 只核对环境。Gate 1 建仓时一并记录环境结果并首次推送。Gate 2～7 各自通过验收后提交并推送。Gate 8 先推送候选提交，再以 CI 结果验收。
5. **开发与部署**　开发时容器只运行数据库和 Redis，前后端在宿主机运行。Gate 8 用 Compose 的 `full` 配置启动全套服务。
6. **扩展预留**　按第 10 节准备扩展 2、4 所需的字段、表和服务。基础阶段不接入模型服务。
7. **数据与配置**　密钥与连接串从环境变量读取。后端计算所有统计指标。自动化测试使用独立数据库，演示数据与测试数据分开。

### 各阶段的前置条件

| 阶段 | 本阶段准备的内容 | 验收时使用的材料 |
|---|---|---|
| Gate 0～1 | 核对本机环境，初始化仓库、开发库与测试库 | 本机命令输出、数据库连接与扩展检查 |
| Gate 2 | 配置数据库连接、模型基类和会话，再生成迁移 | 两个库的迁移结果，测试库的回滚与重建记录 |
| Gate 3 | 准备基础账号和班级，实现认证与角色校验 | 基础账号、仅在测试中挂载的教师路由 |
| Gate 4 | 实现作业与测试业务，编写 README 操作步骤 | 基础账号、Swagger、事务与权限测试 |
| Gate 5 | 先准备可手算的固定样例，再实现分析接口 | 独立测试库中的固定样例和预期结果 |
| Gate 6 | 生成完整演示数据，复现 README 流程 | Gate 4～5 已写好的操作步骤与分析结果 |
| Gate 7～8 | 按接口清单开发页面，再验证部署和 CI | 已验收的接口、演示数据和浏览器操作记录 |

---

## 1. 阶段 0　核对本机环境（Gate 0）

沿用本机现有工具，无需降级或重装。下表记录当前开发基线，允许同一版本范围内的补丁更新。

| 工具 | 本机版本 | 验收范围 |
|---|---|---|
| Python | `3.13.2` | `3.13.x` |
| Node.js | `v24.14.1` | `24.x` |
| Docker Compose | `v5.1.4` | `5.x`，使用 `docker compose` 命令 |
| Git | `2.51.0.windows.1` | `2.x` |

在 PowerShell 中执行并记录输出。先检查工具版本，再确认 Docker Desktop 的 Linux 容器引擎可用。

```powershell
python --version
node --version
docker compose version
git --version
docker info --format '{{.ServerVersion}}'
```

**Gate 0 通过标准**

- 四项版本均在表中范围内。
- `docker info` 成功返回服务端版本。若只查到 Compose 版本，先启动 Docker Desktop，待引擎就绪后复查。

---

## 2. 阶段 1　仓库骨架与依赖服务（Gate 1）

1. 以现有 `CourseAndExamManagementSystem/` 为项目根目录，初始化 Git 和 GitHub 仓库，保留本文档。准备 `.gitignore`、`.env.example` 和 README 环境说明。

   ```text
   CourseAndExamManagementSystem/
   ├── BasicSystemDevelopment.md
   ├── docker-compose.yml
   ├── .env.example
   ├── .gitignore
   ├── README.md
   ├── backend/{requirements.txt, scripts/, app/, tests/}
   └── frontend/
   ```

2. `docker-compose.yml` 仅定义 `db` 和 `redis`。数据库采用 `pgvector/pgvector:pg16`，映射 `5432:5432`，配置 `pgdata` 卷和健康检查。Redis 采用 `redis:7`，映射 `6379:6379`。
3. 在 `.env.example` 列出 `POSTGRES_USER`、`POSTGRES_PASSWORD`、`POSTGRES_DB`、`DATABASE_URL`、`TEST_DATABASE_URL`、`REDIS_URL`、`JWT_SECRET`、`JWT_EXPIRE_MINUTES` 和 `SEED_PASSWORD`。本地 `.env` 使用数据库用户 `exam`，开发库 `exam` 和测试库 `exam_test`。宿主机连接地址使用 `localhost`。
4. 在项目根目录启动服务。等 `db` 健康后，首次初始化时创建测试库，已有 `exam_test` 则跳过 `createdb`。分别启用并检查扩展。

   ```powershell
   docker compose up -d db redis
   docker compose ps
   docker compose exec db createdb -U exam exam_test
   docker compose exec db psql -U exam -d exam -c "CREATE EXTENSION IF NOT EXISTS vector;"
   docker compose exec db psql -U exam -d exam_test -c "CREATE EXTENSION IF NOT EXISTS vector;"
   docker compose exec db psql -U exam -d exam -c "\dx"
   docker compose exec db psql -U exam -d exam_test -c "\dx"
   ```

**Gate 1 通过标准**

- `docker compose ps` 中 `db` 为 healthy，`redis` 为 running。两个库均能连接，`\dx` 都包含 `vector`。
- README 已记录环境与首次初始化步骤。仓库完成首次提交和推送，未跟踪 `.env`。

**扩展预留**　后续扩展 2、4 在当前数据库中通过迁移添加向量列。

---

## 3. 阶段 2　数据库基础与业务模型（Gate 2）

先在 `backend/` 建立 Python 虚拟环境，安装并记录 SQLAlchemy、PostgreSQL 驱动、Alembic、pydantic-settings 和 pytest 依赖。下文 Python、Alembic 和 pytest 命令均在激活虚拟环境后的 `backend/` 中执行。

- `app/core/config.py` 从项目根目录 `.env` 和环境变量读取连接配置，环境变量优先。
- `app/db/base.py` 定义 `Base`，`app/db/session.py` 创建引擎和 `SessionLocal`。应用、Alembic 和测试共用连接选择逻辑。
- 默认连接开发库。`APP_ENV=test` 时只允许连接 `TEST_DATABASE_URL` 指定的独立测试库，缺失或与开发库相同则停止。pytest 在创建会话前切换到测试环境。

### 3.1 班级、课程与学生

基础版采用行政班和学生自主选课。**班级决定学生可以选哪些课，选课记录决定学生实际参加哪些课。**

| 模型 | 关系和约束 | 业务含义 |
|---|---|---|
| `Class` | `id`、唯一的 `code`、`name` | 一个班级可以有多名学生 |
| `User` | 记录唯一账号、姓名、密码哈希、`role` 和 `class_id`。仅 `student` 必须绑定班级，`teacher` 和 `admin` 的班级为空 | 每名学生属于一个行政班，教师通过授课关系关联课程 |
| `Course` | 记录课程名称，`teacher_id` 引用一名教师 | 一名教师可以负责多门课。一门课由一名教师负责 |
| `CourseClass` | `(course_id, class_id)` 为联合主键 | 课程与班级多对多，教师建课时选择一个或多个开课班级 |
| `Enrollment` | `(course_id, student_id)` 唯一，`(course_id, class_id)` 外键引用 `CourseClass`，`enrolled_at` 记录选课时间 | 学生与课程多对多。服务端从当前学生读取并保存选课时的班级，学生不能指定其他班级 |

例如，程序设计课面向一班和二班。一班学生选课后可参加该课，二班未选课学生只能看到选课入口，三班学生不能选这门课。教师按 `Enrollment.course_id` 和 `Enrollment.class_id` 联合筛选名单与成绩，避免把其他班级或其他课程的数据混入。基础版不办理转班。

### 3.2 作业与测试

`Assignment` 表示一次教学任务。`type=homework` 表示作业，`type=test` 表示课程测试，含测验和考试。两类任务共用题目、提交、批改与分析流程。

| 业务规则 | 作业 `homework` | 测试 `test` |
|---|---|---|
| 作答方式 | 逐题作答，可附文件 | 在线逐题作答，交卷前二次确认 |
| 开放时间 | 在统一起止时间内提交 | 在统一考试时段内交卷，按服务端时间判断 |
| 重复提交 | 截止前可更新同一份提交，以最后一次为准 | 每人只接受一次交卷，交卷后锁定 |
| 截止后 | 停止更新，教师可批改 | 停止交卷，未交卷者记为未提交 |

| 模型 | 主要字段与约束 |
|---|---|
| `Assignment` | `course_id`、`target_class_id`、`type`、`title`、`starts_at`、`ends_at`、`published_at`、`closed_at`、`grades_published_at`。要求 `starts_at < ends_at`。目标班级为空时面向整门课的已选课学生，否则必须是该课的开课班级 |
| `Question` | `assignment_id`、`position`、`content`、`knowledge_point`、`max_score`。同一任务内题号唯一，分值为正，知识点建索引。任务满分为各题满分之和 |
| `Submission` | `assignment_id`、`student_id`、`submitted_at`、`file_path`、`status`、`total_score`、`graded_at`。`(assignment_id, student_id)` 唯一。提交后为 `submitted`，完成批改后为 `graded`，未批改时总分为空 |
| `SubmissionAnswer` | `submission_id`、`question_id`、`answer_text`、`score`、`is_correct`。`(submission_id, question_id)` 唯一，题目必须属于同一任务。每题保留一行，未批改时分数与正误为空 |
| `CourseMaterial` | `course_id`、`title`、`content`、`chunk_index`、`source_file`。为扩展 2 建表，基础阶段不填数据 |

**任务状态**由后端统一计算，按“草稿 → 待开始 → 进行中 → 已截止”流转。发布时已到开始时间的任务直接进入“进行中”，已过截止时间的草稿不能发布。

1. 教师保存草稿，至少添加一道题后可发布。发布后锁定题目、分值和受众。未到开始时间，学生只能看到任务信息。
2. 教师可提前结束进行中的任务，实际截止时间取 `ends_at` 与非空 `closed_at` 中较早者。已发布任务仅在 `starts_at ≤ 服务端当前时间 < 实际截止时间` 接受提交。测试倒计时仅作提示，系统不代交未提交的答案。
3. 任务结束后教师逐题批改。全部已交答卷批改完成后，教师统一发布成绩。未提交者单独列出，不阻塞发布。
4. `grades_published_at` 为空时，学生无法通过成绩、提交详情或个人分析提前获得评分。发布后锁定成绩。任务是否结束、某份答卷是否批改、成绩是否可见分别判断。

### 3.3 建表与迁移验收

首次使用时在 `backend/` 执行 `alembic init alembic`，生成 `alembic.ini` 和 `alembic/`。通过 `app/models/__init__.py` 导入全部模型。`alembic/env.py` 加载模型并设置 `target_metadata = Base.metadata`，使用本阶段已配置的数据库连接。

```powershell
alembic revision --autogenerate -m "init schema"
```

**在此暂停并人工检查**生成脚本中的表、外键、唯一约束、检查约束、索引和回滚顺序。确认后再执行以下命令，回滚只在空的测试库验证。

```powershell
$previousEnv = $env:APP_ENV
try {
    $env:APP_ENV = 'development'
    alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw '开发库迁移失败' }
    $env:APP_ENV = 'test'
    alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw '测试库迁移失败' }
    alembic downgrade -1
    if ($LASTEXITCODE -ne 0) { throw '测试库回滚失败' }
    alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw '测试库重新升级失败' }
} finally {
    $env:APP_ENV = $previousEnv
}
```

**Gate 2 通过标准**

- 两个库都在迁移最新版，测试库的回滚和重新升级均成功。`\dt` 可见上述业务表与 `alembic_version`，`\dx` 仍包含 `vector`。
- 用 `\d` 检查开课、选课、提交、逐题答案的约束及 `questions.knowledge_point` 索引。重复选课、同一学生同一任务插入两份提交均受数据库约束。
- 本阶段只实现配置、会话、模型和迁移。上述业务规则在 Gate 4 实现，统计在 Gate 5 实现。

**扩展预留**　知识点用于错题推荐，课程资料用于 RAG。`embedding` 和 AI 批改字段在对应扩展阶段通过新迁移添加。

---

## 4. 阶段 3　后端骨架、认证与基础账号（Gate 3）

1. 复用 Gate 2 的配置与会话，补齐 FastAPI、Uvicorn、密码哈希、JWT、接口测试等依赖。`app/core/security.py` 负责 bcrypt 密码哈希与 JWT 签发校验，沿用 `bcrypt==4.0.1` 与 passlib 的组合。
2. 在 `scripts/seed.py` 实现 `--base`。执行 `python -m scripts.seed --base`，在开发库创建两个班级、各班一名学生、两名教师和一名管理员。演示密码从 `SEED_PASSWORD` 读取，README 记录使用方法。此时不创建课程或成绩。
3. `app/api/deps.py` 提供 `get_db`、`get_current_user`、`require_role(*roles)`。`app/main.py` 挂载路由、统一异常处理并允许 `http://localhost:5173` 跨域访问。
4. 实现 `POST /auth/register`、`POST /auth/login`、`GET /auth/me`。自助注册只创建学生，凭有效班级代码入班。教师和管理员由初始化脚本创建。个人信息返回角色及所属班级。
5. 用 `uvicorn app.main:app --reload --port 8000` 启动后端，在 `/docs` 中登录、授权并读取个人信息。在 `tests/` 中用 pytest fixture 创建测试库的班级与师生账号，仅给独立的测试应用挂载教师路由，验证权限。

**Gate 3 通过标准**

- 重复执行 `--base` 不产生重复数据。学生可注册，未知班级代码和自行指定教师或管理员角色的请求均被拒绝。
- Swagger 登录后 `/auth/me` 返回正确的用户、角色和班级，未登录返回 401。
- pytest 验证学生访问测试应用的教师路由返回 403、教师访问成功。该路由不出现在正式应用中。本阶段不依赖建课接口。

**扩展预留**　RAG 和错题推荐复用 `get_current_user` 及课程访问校验。

---

## 5. 阶段 4　选课、作业与测试、批改与查分（Gate 4）

### 5.1 业务 API

按下表顺序开发各项业务，每项均遵守第 0 节的分层约定。表中的 `{id}` 代表路径中相应资源的主键。

| 操作 | 接口 | 业务规则 |
|---|---|---|
| 建课与管理 | `GET /classes`、`POST /courses`、`PATCH /courses/{id}` | 教师选择开课班级。创建者为任课教师。可改课名、增加开课班级 |
| 选课与名单 | `GET /courses`、`POST /courses/{id}/enroll`、`GET /courses/{id}/students?class_id=…` | 学生看到可选和已选课程。选课校验所属班级。教师看到自己的课程并可按班查看名单 |
| 编题与发布 | `POST /assignments`、`PATCH /assignments/{id}`、`POST /assignments/{id}/publish` | 教师选择课程、全课或指定班级、任务类型和时段，编辑题目、知识点与分值，校验通过后发布 |
| 列表与详情 | `GET /assignments`、`GET /assignments/{id}` | 按课程、类型、状态筛选。教师可查看自己的草稿。学生只可见已选课且面向自己的已发布任务 |
| 作答与提交 | `POST /assignments/{id}/submissions`、`GET /assignments/{id}/submissions/me` | 提交逐题答案，返回提交时间与状态。作业允许更新，测试只接受首次交卷。学生只能查询本人提交 |
| 结束与阅卷 | `POST /assignments/{id}/close`、`GET /assignments/{id}/submissions?class_id=…`、`GET /submissions/{id}` | 任课教师可提前结束任务，按班核对未交、待批改和已批改名单，查看答卷与附件 |
| 批改与公布 | `POST /submissions/{id}/grade`、`POST /assignments/{id}/publish-grades` | 任务结束后逐题评分。至少有一份提交且所有提交均已批改时允许发布成绩 |
| 成绩查询 | `GET /students/me/grades`、`GET /assignments/{id}/grades?class_id=…` | 学生查询本人已发布的总分和各题得分。任课教师按班查看成绩、未交与待批改状态 |

### 5.2 权限与事务

- **资源范围**　教师只能管理自己的课程及下属任务。学生由登录身份确定，选课记录和任务目标班级必须同时符合要求。实际截止后才选课的学生不列入该任务的应交名单。详情、提交、附件下载、成绩和分析接口均在服务端校验，越权访问返回 403。
- **提交事务**　按第 3.2 节校验时段和任务类型，拒绝重复题号或其他任务的题目。提交与逐题答案一起写入。更新作业时以本次完整答案替换旧内容。测试重复交卷返回 409，并发请求也只保留第一份成功的答卷。
- **作业附件**　用 `python-multipart` 接收可选附件，存入 `uploads/`，数据库记录 `file_path`。通过 `GET /submissions/{id}/attachment` 校验提交人或任课教师身份后下载。
- **批改事务**　教师提交 `[{question_id, score}]`，覆盖该答卷全部题目。每题得分在 0 和该题满分之间，满分记为正确，部分得分保留分值。后端在同一事务中更新逐题评分和 `is_correct`、汇总 `total_score`、写入 `graded_at` 并将状态改为 `graded`。失败时回滚评分，保留学生原始答卷。

**Gate 4 通过标准**

1. **本阶段编写 README 演示步骤**。用 `--base` 账号在 Swagger 完成建课并绑定两班 → 学生选课 → 教师各发布一次作业和测试 → 学生提交 → 教师结束任务、批改并公布 → 学生查分。记录接口、操作身份及预期结果。
2. pytest 覆盖非开课班级选课、未选课学生提交、跨班访问定向测试、学生建课及其他教师批改。确认重复选课只保留一条记录。
3. 验证开始前、开始时、截止时和提前结束后的提交行为。作业重交只更新原记录，测试重复交卷不改变原答卷。成绩发布前无法查分，发布后逐题得分之和等于总分。
4. 模拟批改汇总失败，确认原始答案仍在、评分未写入且状态仍为 `submitted`。验证越界分数、缺题和跨任务题号不会产生部分更新。

**扩展预留**　`score` 表示教师终审分。扩展 1 的 AI 建议分单独保存。

---

## 6. 阶段 5　分析 API 与自动化测试（Gate 5）

### 6.1 先准备可核对的数据

在 `backend/tests/` 中创建独立的 pytest fixture，使用测试库，每个用例结束后回滚。建立同一门课、同一项已公布成绩的测试。第一题考查循环，满分 60 分。第二题考查函数，满分 40 分。

| 班级 | 学生 | 循环 | 函数 | 总分 |
|---|---|---:|---:|---:|
| 一班 | 甲 | 60 | 40 | 100 |
| 一班 | 乙 | 60 | 0 | 60 |
| 二班 | 丙 | 0 | 20 | 20 |

一班另有一名已选课但未交卷的学生。用这组数据编写断言，独立于 Gate 6 的演示脚本。

### 6.2 分析范围与计算规则

| 页面与接口 | 数据范围 | 后端返回 |
|---|---|---|
| 教师试题分析 `GET /assignments/{id}/analysis/questions?class_id=…` | 本人课程的指定任务，按指定班级筛选 | 各题的 `answer_count`、`avg_score`、`correct_rate`、区分度和知识点 |
| 学生个人分析 `GET /students/me/analysis?course_id=…` | 本人已选课程内已公布成绩的作业与测试 | 按知识点汇总的正确率，按任务时间排列的总分、满分和得分率趋势 |
| 教师班级分析 `GET /courses/{id}/analysis?class_id=…&assignment_id=…` | 同时指定课程、开课班级和任务，校验三者关系及教师归属 | 应交、未交、待批改、已批改人数，平均分、分数段人数和正确率最低的 5 个知识点 |

- **统计范围**　按课程、班级和 `enrolled_at < 实际截止时间` 确定应交名单，定向任务仅统计目标班级。分数与正确率只统计已批改答卷。未交和未批改不按零分处理。已交卷中的空题按零分计入，部分得分计入均分，只有满分计入正确数。
- **分母与展示**　每题正确率为满分人数除以该题已批改人数。知识点正确率按该知识点下全部逐题记录计算。得分率为总分除以任务满分。分布按未取整的百分比分为 `[0,60)`、`[60,70)`、`[70,80)`、`[80,90)`、`[90,100]`。无已批改样本时保留应交、未交及待批改人数，均分与比率返回 `null`。
- **区分度**　按总分从高到低排列已批改答卷，取两端各 `floor(人数 × 0.27)` 份，计算高分组与低分组的该题正确率之差。任一组为空或分组边界同分导致高低组无法区分时返回 `null`。
- **实现分工**　SQL 按课程、班级、任务和权限过滤并聚合，分析 service 处理分组、空值和返回格式。前端只负责展示。

**Gate 5 通过标准**

- 固定样例中，一班应交 3 人、未交 1 人、平均分 80 分，两题正确率分别为 100% 和 50%，薄弱知识点为函数。二班平均分 20 分，第二题有部分得分但正确率为 0%。
- pytest 另覆盖两班隔离、截止后选课、未公布成绩、无样本、不同满分、待批改以及区分度可计算和样本不足的情况。新增与已有用例全部通过。
- 将三个接口的参数、操作身份和核对方法补入 Gate 4 的 README 演示步骤。`/openapi.json` 中明确可空字段和比率单位。

**扩展预留**　知识点汇总与错题明细支持扩展 4，个人和班级统计支持扩展 3。

---

## 7. 阶段 6　演示数据与后端端到端验证（Gate 6）

1. 先将新建空白演示库 `exam_demo` 和临时切换 `DATABASE_URL` 的步骤补入 README。扩展 `scripts/seed.py`，使 `python -m scripts.seed --demo` 复用 `--base`，生成一套可重复演示的数据。使用固定随机种子和稳定的业务标识，重复执行不覆盖手工提交。
2. 准备 1 名管理员、2 名教师、2 个班级，每班共 10 名学生。主课程面向两班，另一名教师负责一门对照课程。使一名学生选修两门课，保留一名符合条件但尚未选课的学生。
3. 主课程准备 3 次作业和 2 次测试，每次 5～8 题，覆盖循环、函数、数组、字符串和文件操作。保留已公布成绩的作业与测试、进行中的作业与测试、已截止待批改任务各一份。至少一次测试只面向一班，另一次面向两班。
4. README 记录演示账号、班级代码、任务状态与可复算的预期值。先用完整演示数据核对图表所需的接口，再按 Gate 4～5 的步骤新建任务完成操作演示。

**Gate 6 通过标准**

- 使用独立的空白演示库，按 README 启用扩展、迁移、初始化并启动后端。第二次执行 `--demo` 不重复建班、选课或插入提交。保留原开发库及其数据卷。
- 在 Swagger 走通作业重交和测试交卷两条流程。切换班级、课程或登录身份后，名单、成绩和三类分析的范围与预期一致。
- 留有可供 Gate 7 浏览器操作的进行中任务和未交卷账号。

---

## 8. 阶段 7　前端页面与浏览器验收（Gate 7）

在 `frontend/` 中初始化 Vite、React、TypeScript、Tailwind、Recharts 与 axios。先核对 Gate 4～5 的 `/openapi.json`，再按下表开发页面。一个页面可以承载多项操作。

### 8.1 功能清单

| 角色 | 页面 | 用户可完成的操作 |
|---|---|---|
| 通用 | 登录、学生注册 | 用班级代码注册学生账号，登录后按角色进入首页，显示登录失败或班级无效的原因 |
| 通用 | 个人信息 | 查看姓名、账号、角色及所属班级，退出登录。基础版管理员使用此页，班级和教师账号通过初始化脚本维护 |
| 学生 | 课程列表与选课 | 区分可选和已选课程，确认选课，进入课程查看任务 |
| 学生 | 作业与测试列表 | 按课程、类型和状态筛选，查看开始时间、截止时间、满分、提交状态和成绩发布状态 |
| 学生 | 作业详情与提交 | 逐题作答、上传可选附件、查看已交内容与时间，截止前更新作业 |
| 学生 | 测试详情与交卷 | 开始前仅查看安排，开始后查看试题与剩余时间，逐题作答、提示空题、确认交卷，成功后显示只读回执 |
| 学生 | 成绩查询与详情 | 查看已公布的作业和测试成绩、各题得分及正误。未公布时只显示状态 |
| 学生 | 个人分析 | 选课后查看知识点正确率柱状图和历次得分率折线图，同时显示原始总分与满分 |
| 教师 | 课程管理与学生名单 | 建课、修改课名、选择或增加开课班级，按班查看已选课学生 |
| 教师 | 作业与测试管理 | 新建或编辑草稿、选类型和目标班级、设定时段、编题与设置知识点和分值，核对满分后发布，必要时提前结束 |
| 教师 | 提交列表与批改 | 按课程、任务、班级查看未交、待批改和已批改名单，查看答案、下载附件、逐题评分，提交后核对后端汇总分 |
| 教师 | 成绩管理 | 按任务和班级查看成绩，确认待批改数量，完成批改后统一公布成绩 |
| 教师 | 试题分析 | 选择任务和班级，查看每题统计人数、平均分、正确率、区分度及知识点 |
| 教师 | 班级分析 | 切换课程、班级和任务，查看提交情况、平均分、分数段饼图与薄弱知识点排行 |

### 8.2 前端交互与验收

- `src/api/client.ts` 统一配置 API 地址和登录凭据。未登录或收到 401 时跳转 `/login`，403 显示无权限，409 显示冲突原因并重新查询提交状态。前端路由按角色限制访问。
- 列表与图表区分加载中、无数据和加载失败。`null` 显示为“暂无数据”，有效零分正常显示。切换课程时清空不适用的班级和任务选项。所有统计值取自后端。
- 提交期间禁用重复点击。交卷请求超时先查询本人提交记录，确认服务端状态后再允许重试。刷新页面后恢复登录状态和已提交状态。

**Gate 7 通过标准**

1. 在浏览器使用教师与学生两个身份，从建课、绑定两班、选课开始，分别完成发布作业与测试、作答、提交、批改、公布、查分和查看分析。全程无需手动调用 Swagger。
2. 检查作业可重交、测试交卷后刷新仍锁定、截止后无法提交、成绩公布前不可见。二班学生无法从列表或直接链接访问一班专属测试。
3. 对照接口核验个人、试题和班级分析。切换班级时人数、均分、图表和排行同步更新，验证无数据、实际零分、401 与 403 的显示。
4. 在 `frontend/` 运行 `npm run build` 成功，并将浏览器复现步骤写入 README。

**扩展预留**　答疑面板和错题本将作为独立路由接入。保留可配置的 API 地址，供后续 SSE 请求使用。

---

## 9. 阶段 8　全容器化与 CI（Gate 8）

1. 编写前后端 Dockerfile，使用 Gate 0 的 Python、Node.js 版本。Compose 中给 `backend` 和 `frontend` 配置 `profiles: ["full"]`。容器内数据库和 Redis 地址使用服务名 `db`、`redis`。
2. 服务启动时等待数据库健康，确认 `vector` 扩展已启用，应用已审核的迁移，再启动后端。为 `uploads/` 配置持久化目录。在 README 中补充 `docker compose --profile full up -d --build` 及首次演示数据初始化步骤。
3. GitHub Actions 准备独立 PostgreSQL 测试库、向量扩展与测试配置，执行迁移后运行 `pytest`、`ruff`、`eslint` 和前端构建。推送候选提交以触发 CI，取得结果后完成验收。

**Gate 8 通过标准**

- 全容器化模式下可按 README 重现 Gate 7 的两条浏览器流程，重启后已提交的附件仍可读取。
- CI 通过，开发者仍可只启动 `db`、`redis` 并在宿主机运行后端和前端。

---

## 10. 扩展预留总表（基础阶段必须埋的点）

| 扩展 | 基础阶段必须完成 | 后续只需 |
|---|---|---|
| **扩展 2：RAG 答疑** | pgvector 扩展启用；`course_materials` 表已建；Redis 已起；`get_current_user` 可复用 | 迁移加 `embedding` 列 → 写切块与 embedding 脚本 → 加 `/qa/ask` SSE 接口 → 前端加答疑面板 |
| **扩展 4：错题相似推荐** | `questions.knowledge_point` 已建索引；pgvector 启用；分析接口返回知识点聚合 | 迁移加 `questions.embedding` 列 → 批量 embedding 脚本 → 相似度查询 → 错题本页面 |
| **扩展 1：AI 批改** | 批改事务已跑通；`submission_answers` 字段命名留空间 | 迁移加 `ai_score`、`ai_reasoning`、`teacher_confirmed` → 结构化 Prompt → 异步任务 |
| **扩展 3：诊断报告** | 个人/班级分析接口返回结构化数据 | 在分析 service 中加 LLM 调用与缓存 |

---

## 11. Coding Agent 工作约束

1. **一次只做一个阶段**，阶段开始前先读本文件对应章节，结束后输出 Gate 验收结果（命令 + 实际输出）。
2. **生成迁移脚本后必须停下来**，提示人工检查 `upgrade`/`downgrade`，确认后才执行 `alembic upgrade head`。
3. **遵守分层约定**。路由处理参数和 HTTP 响应，service 抛出领域异常并控制事务，数据访问层执行数据库查询。
4. **不修改已完成 Gate 的表结构**，如需变更走新迁移并在 commit message 说明原因。
5. **前端对接前先读后端 OpenAPI**（`/openapi.json`），字段名以 schema 为准。
6. **每个 Gate 结束输出三样**：改动文件列表、验收命令与实际输出、下一阶段前置条件是否满足。

---

## 12. 提交与目录规范

- commit 前缀：`feat/backend:`、`feat/frontend:`、`feat/db:`、`chore:`、`test:`、`docs:`。
- 迁移文件命名：`alembic revision --autogenerate -m "add xxx"`，不手改 revision id。
- 环境变量只进 `.env`，`.env` 不进 Git，`.env.example` 进 Git。
- `uploads/`、`node_modules/`、`.venv/` 进 `.gitignore`。

---

**基础系统验收目标**　教师可向指定课程或班级发布作业和测试，学生按规则提交，教师批改并公布成绩，学生可查分并查看个人分析，教师可独立核对每个班级的试题表现与成绩分布。
