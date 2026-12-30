# Gate 4 · 同一名学生连点两次交卷，会留下几份答卷？

一份测试只接受一次交卷。学生按下提交后，浏览器没有立即显示结果，他又按了一次。两次请求都带着正确的登录凭证，也都在考试时段内。要保证最后只留下一份答卷，服务器需要做哪些检查？

[上节课 · 登录与权限](gate-03.md) · [Swagger 操作步骤](../../README.md#gate-4-从建课到查分) · [本阶段验收记录](../verification/gate-04.md)

## 1. 先做一个不用等到考试结束的实验

启动 Docker Desktop，在项目根目录打开 PowerShell。沿用 Gate 3 的虚拟环境和已经迁移的 `exam_test`。

```powershell
docker compose up -d --wait db redis
Set-Location .\backend
.\.venv\Scripts\Activate.ps1
pytest -q tests/test_concurrent_submission.py
pytest -q tests/test_coursework.py -k 'half_open_time_window or grading_rollback'
```

第一条 pytest 命令运行一个并发实验。第二条运行作业、测试各一次的时段实验，再运行一次批改回滚实验。可以在 [test_coursework.py](../../backend/tests/test_coursework.py) 里搜索 `s.time = END`。测试替换了 [common.now](../../backend/app/services/common.py)，只改变测试应用读到的时间，电脑时钟保持原样。

## 2. 认清四个 ID

假设老师在课程 10 下发布测试 18，里面的第一题 ID 是 37，学生交卷后答卷 ID 是 52。这些数字来自不同的表，可能刚好相等，也可能相差很远。

| 要做的事 | 应填的值 | 在哪里找到 |
| --- | --- | --- |
| 选课 | `POST /courses/10/enroll` | `GET /courses` 中那门课的 `id` |
| 看题、交卷 | `GET /assignments/18`、`POST /assignments/18/submissions` | 任务列表的 `id` |
| 写第一题的答案 | `{"question_id":37,"answer_text":"3"}` | 任务详情中 `position=1` 的题目的 `id` |
| 教师批改 | `POST /submissions/52/grade` | 提交回执的 `id` 或教师名单的 `submission_id` |

这些路径都省略了 `/api/v1`。学生身份由令牌确定。选课时，[课程服务](../../backend/app/services/courses.py) 从登录用户取出 `class_id`，核对这门课是否向该班开放，再写入选课表。教师给一班发布任务后，二班学生即使知道任务 ID，也会在 [check_student](../../backend/app/services/assignments.py) 被拒绝。

**练习**。用 student2 选课后打开一班专属测试，再用 teacher2 查看这门课的学生名单。两次都应得到 403。前者不在任务目标班级，后者没有任教这门课。

## 3. 什么时候能交卷？

打开 [任务服务](../../backend/app/services/assignments.py)，先读 `deadline`，再读 `status_at`。例如考试安排为上午 9 点到 10 点，老师在 9 点 40 分提前结束。假设老师 8 点 50 分发布。

| 服务器看到的时刻 | 任务状态 | 已选课且在目标班级的学生能做什么 |
| --- | --- | --- |
| 8 点 49 分 | `draft` | 学生看不到草稿 |
| 8 点 50 分 | `scheduled` | 能看到安排和满分，题目列表为空 |
| 9 点整 | `active` | 能看题、交卷 |
| 9 点 40 分整 | `closed` | 无法再提交。教师可以批改 |

任务结束时刻取原定截止时间与提前结束时间中的较早者。负责生成教师名单的 [roster 查询](../../backend/app/repositories/submissions.py) 从选课表出发，用左连接查找该任务的答卷，所以没交卷的人也在名单里。再用 `enrolled_at < 实际截止时间` 限定范围。9 点 40 分才选课的人不会被算作缺交。

## 4. 两个请求都以为自己是第一次，怎么办？

先看一次正常提交的调用顺序。

1. [路由](../../backend/app/api/submissions.py) 读取 `answers` 表单字段，按 [AnswerInput](../../backend/app/schemas/submissions.py) 验证逐题 JSON 数组。附件通过独立的 `file` 字段接收。测试需要学生明确设置 `confirmed=true`。
2. [提交服务](../../backend/app/services/submissions.py) 取得任务的共享锁，防止教师在提交过程中同时结束任务。不同学生可以并行提交。
3. 服务在该学生的选课行上加更新锁。即使还没交卷，选课行也已经存在。这个学生对同一门课的另一次提交会等前一个事务结束，再按当前时刻和最新答卷决定能否提交。
4. 逐题核对 ID。比如本卷只有第 37、38 两题，传两次 37 仍会被拒绝。空题也要传一条记录，答案填空字符串。
5. [数据访问层](../../backend/app/repositories/submissions.py) 将答卷和逐题答案写入同一事务。数据库还对 `(assignment_id, student_id)` 设置了唯一约束。

现在回到开头的问题。先取得锁并成功提交的请求返回 200，后一个请求看到已有测试答卷，返回 409。若第一次写入失败并回滚，后一个请求在时段内仍有机会成功。只在网页上禁用按钮无法处理两个标签页同时交卷。

打开 [并发测试](../../backend/tests/test_concurrent_submission.py)，搜索 `Barrier(2`。两个请求分别使用一条数据库连接，到达同一点后才一起继续。断言除检查状态码外，还会读出数据库中的答案，核对它与成功请求的文本一致。为让两条连接能看到相同的准备数据，该用例在 `exam_test` 内使用带随机名称的独立 schema，结束时移除该 schema。

### 换成作业再试

同一学生重交作业时，答卷 ID 保留，提交时间、全部答案和附件按本次内容更新。用下列命令检查更新失败时的行为。

```powershell
pytest -q tests/test_coursework.py -k 'homework_replaces'
```

数据库回滚不能自动恢复磁盘文件。[附件服务](../../backend/app/services/attachments.py) 给每次上传生成独立的存储名。写入失败时丢弃新文件，数据库提交成功后才清理旧文件。因此实验中即使第二次写入出错，老师仍能下载第一版附件。

## 5. 已截止、已批改、已公布分别说明什么？

| 谁的状态 | 看哪个字段 | 回答的问题 |
| --- | --- | --- |
| 教学任务 | 计算得到的 `status` | 现在还能交卷吗？ |
| 一份答卷 | `Submission.status` | 老师已经批完这张卷子了吗？ |
| 整个任务的成绩 | `grades_published_at` | 学生可以看到分数了吗？ |

老师给两题分别打 6 分、3 分，题目满分分别为 6 分、4 分。第一题 `is_correct=true`，第二题 `is_correct=false`，总分保留部分得分，为 9 分。批改时，后端检查题目是否齐全、分数是否合法，先把逐题得分写到数据库，再在同一事务中求和、记录批改时间、更新状态。

**动手理解 flush 和 commit**。在 [批改回滚测试](../../backend/tests/test_coursework.py) 中找到 `fail_summary`。它先执行 `db.flush()`，在当前事务里读到 6.50 和 2.25，再主动抛出异常。此时数据已经发送给数据库，但事务尚未提交。[事务处理函数](../../backend/app/services/common.py) 执行回滚后，再次读取这份答卷会看到原答案、`submitted` 和空的评分字段。这样老师可以重新批改，学生也不用再次交卷。

所有已交答卷都批改完，教师才能统一公布成绩。未公布时，学生查自己的答卷可以看到状态和原答案，分数、正误、批改时间都为空。公布后不能改分。未交学生没有答卷，成绩不会被填成 0。

## 6. 合上代码自测

1. 为什么学生明明属于开课班级，打开测试详情仍可能收到 403？
2. 若两次交卷请求同时到达，为何要先锁住已经存在的选课行？
3. 为什么教师名单要从选课表出发？只查询答卷表会漏掉谁？
4. 如果批改一题就执行一次 `commit()`，第二题出错后会留下什么数据？

答题时可以沿着“身份、任务范围、提交时段、事务”逐项说明。下一阶段计算班级平均分时，还要区分 `missing`、`submitted` 和已批改的真实 0 分。
