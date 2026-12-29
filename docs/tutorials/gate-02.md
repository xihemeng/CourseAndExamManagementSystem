# Gate 2 · 连点两次「交卷」，数据库会留下几份答卷？

假设小林在期中测试里连点两次「交卷」。两个请求都查到“还没交”，于是都尝试写入。即使前端把按钮变灰，网络重试也可能带来第二次请求。

**本课要亲手验证，同一名学生在同一项任务里最多有一份答卷。** 你会顺着一个 pytest 用例，找到 Python 模型中的一行约束，再到 PostgreSQL 中查看它。最后做一次能看见写入和回滚的实验。

[上节课](gate-01.md) · [安装与迁移](../../README.md#gate-2-安装与迁移) · [本阶段验收记录](../verification/gate-02.md)

先把数据库的表想成一张有固定列名的表格。一行放一份答卷，一列放一个属性，例如学生编号。**约束**是数据库每次写入都要检查的规则。**事务**把一组读写操作放在一起，成功时提交更改，出错时可以撤销。先记住这两个词，后面会看到它们各自解决什么问题。

## 1. 先让程序交两次卷

如果这台电脑还没建表，先按 [README](../../README.md) 初始化容器、安装依赖并迁移两个库。已经完成 Gate 2 的同学，在项目根目录新开 PowerShell，运行以下命令。本课剩余命令都在 `backend/` 执行。

```powershell
docker compose up -d --wait db redis
Set-Location .\backend
.\.venv\Scripts\Activate.ps1
pytest -q tests/test_schema.py::test_duplicate_submission
```

`pytest` 是运行自动化测试的工具，`-q` 让它少打印一些信息，`::` 后面指定要运行的测试函数。这里的测试函数模拟两次写入，省去了手动建班、建课和交卷的步骤。

看到 `1 passed`，说明第一次写入成功，第二次触发了预期的约束，在本次测试中仍然只能查到原来那份。用例结束时连第一份也会清理。页面、HTTP 请求和并发交卷的处理将在后续阶段实现。

打开 [test_schema.py](../../backend/tests/test_schema.py)，搜索 `test_duplicate_submission`。先看其中四行。

```python
fields = dict(assignment_id=exam.id, student_id=student.id)
first = save(db_session, Submission(**fields))
assert_rejected(db_session, Submission(**fields), "uq_submissions_assignment_id_student_id")
assert db_session.scalars(select(Submission).filter_by(**fields)).all() == [first]
```

1. 假设任务编号为 8，学生编号为 23，`fields` 就保存这两个值。`**fields` 把字典展开成 `assignment_id=8, student_id=23` 这两个参数。
2. `Submission(...)` 在 Python 内存中生成答卷对象。`save` 调用 `add` 和 `flush`，让数据库实际执行插入。
3. 第二次构造了一个新对象。即使两份答卷的主键 `id` 不同，它们的任务和学生也完全相同。`assert_rejected` 核实是哪条约束拒绝了写入。
4. 最后一行按这两个字段重新查库，要求结果列表中恰好有一项，并且是第一次保存的对象。

**面试题 1　为什么已经有主键，还要加唯一约束？**

在 [Submission 模型](../../backend/app/models/assignments.py) 里可以找到这两处定义。

```python
id: Mapped[int] = mapped_column(primary_key=True)
# 在同一个类的 __table_args__ 里
UniqueConstraint("assignment_id", "student_id")
```

主键回答“这是哪一行”，联合唯一约束回答“哪一组值只能出现一次”。试着预测下表的结果。假定所有学生和任务都存在，按从上到下的顺序写入。

| 答卷 id | 任务 assignment_id | 学生 student_id | 写入结果 |
| --- | --- | --- | --- |
| 101 | 8 | 23 | 成功 |
| 102 | 8 | 23 | 拒绝，组合 `(8, 23)` 重复 |
| 103 | 8 | 24 | 成功，另一名学生 |
| 104 | 9 | 23 | 成功，同一名学生参加另一项任务 |

**追问　先查再插能避免重复吗？** 两个请求都可能在对方提交事务前完成查询。数据库的唯一约束能保证最终至多一条成功写入。若第一个事务尚未结束，另一个写入可能先等待。第一个提交后，重复插入会失败。若第一个回滚，另一个仍可能成功。

**再追问　作业允许重交，为什么同样加这个约束？** 作业重交时可以更新已有的一行，保持同一个 `id`。测试交卷后要锁定原答卷。两类任务共用“最多一份”的约束，允许谁在什么时间更新由 Gate 4 的业务代码判断。

## 2. Python 代码在哪一步变成了数据库里的表

打开 [courses.py](../../backend/app/models/courses.py)。先认识最小的一张表。

```python
class Class(Base):
    __tablename__ = "classes"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(100))
```

左边的 `class` 是 Python 定义类的关键字，大写的 `Class` 是项目给行政班起的类名。SQLAlchemy 的 ORM（对象关系映射）把类对应到表，把对象对应到行，把属性对应到列。保存对象时，SQLAlchemy 生成 SQL 语句，驱动 psycopg 把语句和参数送给 PostgreSQL 执行。

| Python 写法 | 数据库中如何理解 |
| --- | --- |
| `__tablename__ = "classes"` | 这张表叫 `classes` |
| `Mapped[int]` | 映射一个整数属性。这里由类型注解推断出非空整数列 |
| `primary_key=True` | 每行有一个唯一、非空的标识 |
| `String(32), unique=True` | 班级代码最长 32 个字符，全表不能重复 |
| `Mapped[int \| None]` | 像 `User.class_id` 这样的列允许空值，具体哪些行能空还要看检查约束 |

**面试题 2　改完模型，数据库会跟着变吗？** 数据库要等到执行迁移才会改变。迁移是记录表结构变更步骤的脚本，本项目用 Alembic 管理它们。导入模型只会让 SQLAlchemy 将表的描述登记在 [Base.metadata](../../backend/app/db/base.py) 中。可以先看内存中的清单。

```powershell
python -c "import app.models; from app.db.base import Base; print(sorted(Base.metadata.tables))"
```

```text
['assignments', 'classes', 'course_classes', 'course_materials', 'courses', 'enrollments', 'questions', 'submission_answers', 'submissions', 'users']
```

[models/__init__.py](../../backend/app/models/__init__.py) 集中导入模型。[alembic/env.py](../../backend/alembic/env.py) 先导入这个包，再把 `Base.metadata` 交给 Alembic。如果漏导入某个类，生成迁移时工具可能误以为你想删除对应的表。

| 开发时的动作 | 实际效果 |
| --- | --- |
| 修改模型 | 描述希望数据库具有的结构 |
| `alembic revision --autogenerate` | 对比模型与目标库，生成候选 Python 脚本。仓库已有初始脚本，练习时跳过 |
| 人工检查 [upgrade 和 downgrade](../../backend/alembic/versions/5dd02f7906ec_init_schema.py) | 先建被引用的表，再建引用它的表。删表按相反顺序，还要检查约束、索引和数据损失风险 |
| `alembic upgrade head` | 执行尚未应用的升级步骤，用 `alembic_version` 记录当前版本 |

在同一个终端做一次只读核对。

```powershell
alembic heads
alembic current
alembic check
docker compose exec -T db psql -U exam -d exam_test -c "\dt" -c "\d submissions"
```

`heads` 看仓库里最新的迁移版本，`current` 看所选数据库走到了哪一步。Gate 2 两者都应显示 `5dd02f7906ec (head)`。`check` 检查是否还有可自动检测到的变更。最后一条明确查看测试库。你会数到 11 张表，多出来的是 `alembic_version`。在 `submissions` 下面找到这行，就把测试、Python 模型和真实数据库对应起来了。

```text
"uq_submissions_assignment_id_student_id" UNIQUE CONSTRAINT, btree (assignment_id, student_id)
```

**容易混淆的两种回滚。** `alembic downgrade -1` 调用当前迁移里的 `downgrade()`，将结构退回前一版。本项目的初始迁移回滚时会删掉全部业务表。下面的实验只调用 `db.rollback()` 撤销当前事务的写入，表结构会保留。

## 3. 选课为什么要保存班级编号

假设程序设计课的编号是 7，面向一班和二班。小林的用户编号是 23，他属于一班。下面是用来推理的样例，没有向库里导入演示账号。

```text
users            (id, class_id)         (23, 1)
course_classes   (course_id, class_id)  (7, 1)  (7, 2)
enrollments      (course_id, student_id, class_id)  选课后才有 (7, 23, 1)
```

`course_classes` 记录一门课**向哪些班开放**。`enrollments` 记录**谁实际选了课**。同一门课能面向多个班，一个班也能参加多门课。把每个有效组合存成一行，就能表达多对多关系。开课表用 `(course_id, class_id)` 两列一起当主键。

**面试题 3　两个单列外键等价于一个联合外键吗？**

外键要求一行里填写的编号能在被引用的表中找到。假设三班也存在。分别检查“有课程 7”和“有三班”都会通过，但开课表里没有 `(7, 3)` 这一行。联合外键要求两个值**一起匹配同一行**。看看 [Enrollment](../../backend/app/models/courses.py) 里的定义。

```python
UniqueConstraint("course_id", "student_id"),
ForeignKeyConstraint(
    ["course_id", "class_id"], ["course_classes.course_id", "course_classes.class_id"]
),
ForeignKeyConstraint(["student_id", "class_id"], ["users.id", "users.class_id"]),
```

| 尝试写入的选课记录 | 数据库的判断 |
| --- | --- |
| `(7, 23, 1)` | 一班开课，小林属于一班，首次写入成功 |
| 再写一次 `(7, 23, 1)` | 课程与学生组合重复，唯一约束拒绝 |
| 小林想以二班身份首次选课 | 课程对二班开放，但用户表里没有 `(23, 2)`，第二条外键拒绝 |
| 三班学生用自己的班号选课 | 班级归属正确，但开课表里没有 `(7, 3)`，第一条外键拒绝 |

基础版不办理转班。将来接入接口时，后端从登录学生的记录取得班号。这样学生无需自己填写，教师也能按课程和选课时的班级筛选名单。

**追问　全课作业的目标班级为空，还会检查课程是否存在吗？** 看 [Assignment](../../backend/app/models/assignments.py)。`(course_id, target_class_id)` 联合外键负责检查指定班级。按这里使用的默认规则，任一列为空时会跳过这组匹配。所以 `course_id` 另有一个单列外键指向 `courses.id`，即使面向全课，课程也必须存在。

## 4. 为什么逐题答案还要写一次任务编号

一次测试里，老师只出一道“第 1 题”，每位学生却都有自己的答案。把题目和作答分开，就不用在每份答卷里重复存题干、知识点和满分。

| 表 | 一行记录什么 | 本例 |
| --- | --- | --- |
| `assignments` | 一项作业或测试，有开始和结束时间 | 期中测试 8 |
| `questions` | 某项任务的一道题 | 问题 51 属于任务 8，问题 72 属于任务 9 |
| `submissions` | 一名学生的一份答卷 | 小林的答卷 101 属于任务 8 |
| `submission_answers` | 一份答卷对一道题的答案 | 答卷 101 回答问题 51 |

**面试题 4　答卷 101 和问题 72 都存在，能把它们写到一起吗？** 两者属于不同任务。看 [SubmissionAnswer](../../backend/app/models/assignments.py) 中共享同一个 `assignment_id` 的两条联合外键。

```python
ForeignKeyConstraint(
    ["submission_id", "assignment_id"], ["submissions.id", "submissions.assignment_id"]
),
ForeignKeyConstraint(
    ["question_id", "assignment_id"], ["questions.id", "questions.assignment_id"]
),
```

把任务编号填成 8，答卷能对上，问题对不上。填成 9，问题能对上，答卷对不上。一个字段必须同时满足两次匹配，所以无法把期末题塞入期中答卷。父表中的 `UniqueConstraint("id", "assignment_id")` 为这一对被引用的列提供唯一性保证。

**动手验证。** 这条命令会选中两个选课用例和一个跨任务答案用例。最后一个用例会把两种错误的任务编号都试一遍。

```powershell
pytest -q tests/test_schema.py -k 'enrollment or mix_assignments'
```

本次结果为 `3 passed, 9 deselected`。`deselected` 表示被筛选条件排除的用例数。

**面试题 5　空值和零分为什么要区分？** 未批改时，`score` 和 `is_correct` 都为 `NULL`。批改完的空白答案可以是 `0` 和 `False`。如果一人得 80 分，另一人还没批改，当前已批改均分是 80。把未批改误填成零，就会算成 40。项目用 `CHECK` 约束限制同一行内几个字段的组合。每题得分是否超过对应题目的满分、是否批改了所有题，则要在 Gate 4 结合多行数据校验。

分数使用 `Numeric(10, 2)` 对应 Python 的 `Decimal`，一共可存 10 位十进制数字，其中小数占两位。可以用 `Decimal("2.50")` 表示两分半。时间字段使用带时区的时间戳，起止时间满足 `starts_at < ends_at`。任务是否进行中还取决于此刻的时间和提前结束时间，后续由后端统一判断。

**面试题 6　有了索引，查询就一定更快吗？** `questions.knowledge_point` 上的普通索引方便按知识点查题，同一知识点可以出现多次。索引占空间，增删改时也要维护。表很小或一次要读出大部分行时，数据库可能选择直接扫描整张表。用下面的命令找 `ix_questions_knowledge_point`，再对比同表中限制题号重复的 `UNIQUE CONSTRAINT`。

```powershell
docker compose exec -T db psql -U exam -d exam_test -c "\d questions"
```

另一张表 `course_materials` 给未来的课程资料检索预留了正文、分块编号和来源。现在它保持为空，向量列要等扩展阶段再添加。

## 5. 实验前确认目标库

打开 [config.py](../../backend/app/core/config.py) 和 [session.py](../../backend/app/db/session.py)。先看这两行。

```python
engine = create_engine(Settings().sqlalchemy_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine)
```

- `Settings` 从项目根目录的 `.env` 读取配置。同名系统环境变量优先。默认选 `DATABASE_URL`，`APP_ENV=test` 时必须有独立的 `TEST_DATABASE_URL`。项目要求两个库的库名不同，防止把 `localhost` 换成 `127.0.0.1` 就误以为已经换了库。
- `engine` 保存数据库连接方式并管理连接池。`pool_pre_ping=True` 让连接池在取出已有连接时先检查它能否继续用。创建引擎时还没有证明服务器能登录。
- `SessionLocal` 是会话工厂。调用 `SessionLocal()` 才得到一个会话，可以在其中查询、跟踪对象变化和管理事务。`with` 结束后会关闭会话并释放它占用的连接。

先用一条命令检查选择逻辑。它只输出库名，没有密码。

```powershell
python -c "from app.core.config import Settings; print(Settings(app_env='test').sqlalchemy_url.database)"
pytest -q tests/test_config.py
```

第一条应显示 `exam_test`，第二条在本阶段有 11 个用例，覆盖环境变量优先级、测试库地址缺失、库名相同和环境名拼写错误等情况。配置测试不需要连接数据库。

**面试题 7　为什么要在导入会话模块之前设置环境？** Python 第一次导入 `app.db.session` 时就执行了创建引擎的代码。此后只改环境变量，已有引擎仍然绑定原来的地址。[conftest.py](../../backend/tests/conftest.py) 在 pytest 收集测试用例前就将 `APP_ENV` 设为 `test`，创建测试会话前还会检查连接地址和服务器实际返回的库名。

## 6. 亲手做一次写入和回滚

把下面的 PowerShell 代码整段复制到 `backend/` 的终端。第一行和最后一行把中间的 Python 代码交给解释器。它只在当前 Python 进程设置测试环境，随机生成一个班级代码，并在结束前撤销本次写入。

```powershell
@'
import os
from uuid import uuid4

os.environ["APP_ENV"] = "test"

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from app.db.session import SessionLocal
from app.models import Class

code = uuid4().hex
count = select(func.count()).select_from(Class).where(Class.code == code)

with SessionLocal() as db:
    print("database =", db.scalar(select(func.current_database())))
    db.add(Class(code=code, name="A"))
    db.flush()
    print("after flush =", db.scalar(count))

    db.add(Class(code=code, name="B"))
    try:
        db.flush()
    except IntegrityError as error:
        print(error.orig.sqlstate, error.orig.diag.constraint_name)
    finally:
        db.rollback()
    print("after rollback =", db.scalar(count))
'@ | python -
```

本机实际输出如下。

```text
database = exam_test
after flush = 1
23505 uq_classes_code
after rollback = 0
```

**面试题 8　`flush()`、`commit()`、`rollback()` 有什么区别？**

| 观察到的现象 | 发生了什么 |
| --- | --- |
| 第一次 `flush()` 后查到 1 | `add` 把对象交给会话，`flush` 把变更发送给数据库，在当前事务中已经能读到 |
| 第二次出现 `23505` | 两次用了同一个班级代码。PostgreSQL 返回唯一性冲突，`uq_classes_code` 指出违反了哪一条约束 |
| `rollback()` 后查到 0 | 两次写入都放在同一外层事务里。撤销事务后，第一次成功写入的行也消失了 |
| 如果在第一次写入后就 `commit()` | 在普通应用会话里，第一个事务已经提交。之后回滚第二个事务，第一行仍会保留。这一步只做推理 |

**回到第一节，为什么测试还能查到第一次提交的答卷？** 测试助手在第二次插入前用 `session.begin_nested()` 创建保存点。可以在一个大事务里只撤销保存点之后的一小段操作。实验中没有这个保存点，因此直接撤销了全部写入。

```python
with pytest.raises(IntegrityError) as error:
    with session.begin_nested():
        save(session, row)
assert error.value.orig.diag.constraint_name == constraint
```

`pytest.raises` 的意思是“这一段必须抛出指定异常”。若 PostgreSQL 意外放过重复行，用例就失败。若因为外键错误而失败，最后一行检查约束名时也会发现。

测试结束还要清理第一次成功的写入。pytest 里负责为用例准备资源和收尾的函数叫作 fixture（测试夹具）。[db_session](../../backend/tests/conftest.py) 在连接上先开一个外层事务，再让会话用保存点加入它。`yield session` 将会话交给用例，用例结束后函数继续运行，在 `finally` 中回滚外层事务。即使用例内部调用了 `db_session.commit()`，外层事务依然能撤销这些写入。

这解释了为什么重复跑用例能使用同样的班级代码。自增编号可能跳号，不能靠编号是否连续来判断数据有没有清干净。

## 7. 合上代码自测

先运行全部用例，再试着回答三个问题。Gate 2 本机运行 `pytest -q` 得到 `23 passed`。

| 题目 | 核对答案 |
| --- | --- |
| 学生能看到某门课可选，就一定在这门课的名单里吗？ | 看 `course_classes` 判断班级是否开课，再查 `enrollments` 判断学生是否已经选了 |
| 两份答卷的 `id` 不同，哪条约束仍能阻止重复交卷？ | `UNIQUE (assignment_id, student_id)`。可在 `\d submissions` 中找到 |
| 一道题得零分和还没批改，怎样从数据库里区分？ | 看 `score`、`is_correct` 的值，再看答卷的 `status`。成绩能否让学生看到还要看任务的 `grades_published_at` |

下一节会用同一个 `SessionLocal` 在一次 HTTP 请求中读取用户。届时再区分“用户是谁”“他有什么角色”和“他能访问哪一门课”。
