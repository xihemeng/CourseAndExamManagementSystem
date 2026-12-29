# Gate 2 数据库验收记录

2026-12-30 在 Windows PowerShell、Python 3.13.2 和 Docker Desktop 上完成。**Gate 2 通过，Gate 3 的数据库前置条件已满足。** 本文记录本次操作和实际输出节选。新环境按 [README](../../README.md#gate-2-安装与迁移) 复现，日常启动无需执行回滚。

## 改动文件

| 路径 | 用途 |
| --- | --- |
| `backend/requirements.txt` | 固定本阶段五项直接依赖的版本 |
| `backend/app/__init__.py`、`backend/app/core/{__init__.py,config.py}` | 应用包、根目录配置和测试库保护 |
| `backend/app/db/{__init__.py,base.py,session.py}` | 模型基类、约束命名、引擎与会话工厂 |
| `backend/app/models/{__init__.py,courses.py,assignments.py}` | 集中导入 10 个模型，定义关系和约束 |
| `backend/alembic.ini`、`backend/alembic/{README,env.py,script.py.mako}` | 复用应用引擎，加载模型元数据 |
| [5dd02f7906ec_init_schema.py](../../backend/alembic/versions/5dd02f7906ec_init_schema.py) | 首次迁移及其逆向操作 |
| `backend/pytest.ini`、`backend/tests/{conftest.py,test_config.py,test_schema.py}` | 自动使用独立测试库、事务清理、配置和约束测试 |
| `backend/app/.gitkeep`、`backend/tests/.gitkeep` | 两个目录已有代码，移除占位文件 |
| [README](../../README.md)、[Gate 2 教程](../tutorials/gate-02.md)、`docs/verification/gate-02.md` | 安装与复现、初学者练习、本记录 |

## 1. 依赖与连接保护

在 `backend/` 创建虚拟环境，激活后安装依赖。用固定版本清单复核通过。

```text
> python --version
Python 3.13.2
> python -m pip install --no-index -r requirements.txt --disable-pip-version-check --quiet
> python -m pip check
No broken requirements found.
> python -m pip list --disable-pip-version-check | Select-String 'SQLAlchemy|psycopg|alembic|pydantic-settings|pytest'
alembic           1.20.1
psycopg           3.3.11
psycopg-binary    3.3.11
pydantic-settings 2.16.4
pytest            9.2.0
SQLAlchemy        2.0.59
```

首次连接时，分别在 `development` 和 `test` 下通过 `SessionLocal` 查询 `SELECT current_database()` 和现有表。两库的 `\dt` 也都返回 `Did not find any relations.`。

```text
connected: exam tables: []
connected: exam_test tables: []
```

另开一个临时 PowerShell 进程，故意设置不安全的测试配置。下列两次失败符合预期，均在建连前停止。进程退出后保留原有配置，未改动 `.env`。

```text
> $env:APP_ENV='test'
> $env:TEST_DATABASE_URL='postgresql+psycopg://other@127.0.0.1:5432/exam'
> alembic current
ValueError: TEST_DATABASE_URL must use a different database name
exit = 1
> $env:TEST_DATABASE_URL=''
> python -c "from app.db.session import engine"
ValueError: TEST_DATABASE_URL is required
exit = 1
```

## 2. 生成、检查和应用迁移

```text
> alembic init alembic
> alembic revision --autogenerate -m "init schema"
INFO  [alembic.autogenerate.compare.tables] Detected added table 'classes'
INFO  [alembic.autogenerate.compare.tables] Detected added table 'enrollments'
INFO  [alembic.autogenerate.compare.constraints] Detected added index 'ix_questions_knowledge_point' on '('knowledge_point',)'
INFO  [alembic.autogenerate.compare.tables] Detected added table 'submission_answers'
> alembic heads
5dd02f7906ec (head)
```

自动生成后已暂停，请用户检查并收到确认。迁移包含 10 张业务表和 5 个显式索引。已检查外键、联合主键、唯一与检查约束、知识点索引以及反向删表顺序。保留生成的版本号。应用前核对脚本未变化，开发库仅有自动生成时创建的 `alembic_version`，测试库还没有表。

```text
> $env:APP_ENV='development'
> alembic upgrade head
INFO  [alembic.runtime.migration] Running upgrade  -> 5dd02f7906ec, init schema
> alembic current
5dd02f7906ec (head)
> $env:APP_ENV='test'
> alembic upgrade head
INFO  [alembic.runtime.migration] Running upgrade  -> 5dd02f7906ec, init schema
> alembic current
5dd02f7906ec (head)
```

## 3. 仅在无业务数据的测试库回滚并重建

以下是历史记录。回滚会删除表。执行前核对目标为 `exam_test`，逐表执行 `COUNT(*)`，确认 10 张表均为零行才继续。回滚后检查表名和版本记录，再重新升级。开发库始终保留在新版。

```text
exam_test 5dd02f7906ec
{'classes': 0, 'users': 0, 'courses': 0, 'course_classes': 0, 'course_materials': 0, 'assignments': 0, 'enrollments': 0, 'questions': 0, 'submissions': 0, 'submission_answers': 0}
> $env:APP_ENV='test'
> alembic downgrade -1
INFO  [alembic.runtime.migration] Running downgrade 5dd02f7906ec -> , init schema
exam_test ['alembic_version'] versions: []
> alembic upgrade head
INFO  [alembic.runtime.migration] Running upgrade  -> 5dd02f7906ec, init schema
> alembic current
5dd02f7906ec (head)
```

## 4. 核对真实表结构

在项目根目录运行以下只读命令。

```powershell
foreach ($database in 'exam','exam_test') {
    docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U exam -d $database -c 'select current_database(),version_num from alembic_version;' -c '\dt' -c '\dx' -c '\d course_classes' -c '\d enrollments' -c '\d submissions' -c '\d submission_answers' -c '\d questions'
    if ($LASTEXITCODE -ne 0) { throw "Inspection failed on $database" }
}
```

两个库的版本与表清单一致。以下列出两个库的版本行，以及共同的表和扩展输出节选。

```text
 exam             | 5dd02f7906ec
 exam_test        | 5dd02f7906ec

 public | alembic_version    | table | exam
 public | assignments        | table | exam
 public | classes            | table | exam
 public | course_classes     | table | exam
 public | course_materials   | table | exam
 public | courses            | table | exam
 public | enrollments        | table | exam
 public | questions          | table | exam
 public | submission_answers | table | exam
 public | submissions        | table | exam
 public | users              | table | exam
(11 rows)

 vector  | 1.0.0   | public     | vector data type and ivfflat and hnsw access methods
```

两次 `\d` 检查得到相同的关键约束和索引。以下按开课、选课、答卷、逐题答案和题目列出。

```text
"pk_course_classes" PRIMARY KEY, btree (course_id, class_id)

"uq_enrollments_course_id_student_id" UNIQUE CONSTRAINT, btree (course_id, student_id)
"fk_enrollments_course_id_class_id" FOREIGN KEY (course_id, class_id) REFERENCES course_classes(course_id, class_id)
"fk_enrollments_student_id_class_id" FOREIGN KEY (student_id, class_id) REFERENCES users(id, class_id)

"uq_submissions_assignment_id_student_id" UNIQUE CONSTRAINT, btree (assignment_id, student_id)

"uq_submission_answers_submission_id_question_id" UNIQUE CONSTRAINT, btree (submission_id, question_id)
"fk_submission_answers_question_id_assignment_id" FOREIGN KEY (question_id, assignment_id) REFERENCES questions(id, assignment_id)
"fk_submission_answers_submission_id_assignment_id" FOREIGN KEY (submission_id, assignment_id) REFERENCES submissions(id, assignment_id)

"ix_questions_knowledge_point" btree (knowledge_point)
"uq_questions_assignment_id_position" UNIQUE CONSTRAINT, btree (assignment_id, "position")
"ck_questions_positive_max_score" CHECK (max_score > 0::numeric)
```

## 5. 自动化测试与最终状态

在已激活虚拟环境的 `backend/` 运行。全量测试启动前特意把父进程设成 `development`，pytest 仍自动选择测试库，每个数据库用例在写入前都核对实际库名。

```text
> pytest -q tests/test_config.py
11 passed in 0.27s
> pytest -q tests/test_schema.py::test_duplicate_submission
1 passed in 2.40s
> pytest -q tests/test_schema.py -k 'enrollment or mix_assignments'
3 passed, 9 deselected in 2.44s
> $env:APP_ENV='development'
> pytest -q
.......................                                                  [100%]
23 passed in 2.60s
> alembic current
5dd02f7906ec (head)
> alembic check
No new upgrade operations detected.
> $env:APP_ENV='test'
> alembic current
5dd02f7906ec (head)
> alembic check
No new upgrade operations detected.
```

[数据库测试](../../backend/tests/test_schema.py) 对重复选课、重复交卷分别断言冲突的约束名，并回查只保留首条记录。还验证了角色与班级、选课归属、任务受众和时段、题号和分值、跨任务答案、重复答案、未批改与零分的差别。教程实验后再次执行 `pytest -q -v tests/test_schema.py`，得到 `12 passed in 3.06s`。随后两库各 10 张业务表仍为零行。

Gate 3 可复用配置、会话和用户班级模型。下一阶段再添加 FastAPI、认证依赖、基础账号初始化和角色校验。本阶段没有写入演示数据或实现业务接口。
