# 课程知识库和学生答疑

## 无密钥演示

先按 [README](../../README.md#账号管理与首次登录) 备份已有数据库和 `backend/uploads/`。确认本机 `.env` 保存着正确的原始密码，核对 [cf2b67220a8f](../../backend/alembic/versions/cf2b67220a8f_course_rag.py) 和所有待执行的基础迁移。全容器启动会把 **exam_demo** 升级到最新版本。已有演示数据需要保留时，建议先在独立副本演示。

打开 Docker Desktop，在仓库根目录的新 PowerShell 窗口运行以下命令。

```powershell
python backend/scripts/init_dev.py
$env:RAG_RETRIEVER='mock'
$env:RAG_LLM_MODE='mock'
$env:RAG_ALLOW_EXTERNAL='false'
$env:LLM_API_KEY=''
$stack=@('-f','docker-compose.yml','-f','docker-compose.rag.yml','--profile','full')
docker compose @stack up -d --build --wait
docker compose @stack exec -T backend python -m scripts.seed --demo
docker compose @stack exec -T backend python -m scripts.seed_rag --demo
```

打开 [课序](http://127.0.0.1:8080)，按 README 用各账号初始密码登录并完成首次改密。已改密的账号继续用现有密码。若修改了 `WEB_PORT`，请使用相应端口。

1. 用 `teacher1` 打开「Python 程序设计 → 课程知识库」。选择「循环控制」并点击分块核对原文。试问 `continue` 后查看关键词、语义排名和重排结果。
2. 用 `student1` 在该课程中问「为什么提前退出循环后没有打印未找到？」，展开 [S1]，核对 `PY-A`。同一会话再问「换成 continue 呢？」，核对 `PY-B`。问「量子引力的实验进展」应提示证据不足。
3. 用 `student2` 查询 `C01-LOOP`，二班不能读一班讲义。学生考试时也可使用已授权讲义。教师看不到学生的聊天记录。
4. 教师上传自己的 UTF-8 TXT、Markdown、文字版 PDF、DOCX 或 PPTX，文件上限 20 MiB。逐块审阅后，选择全课或班级，确认教学用途，等待索引就绪，点击「发布」。新版本完成发布前旧版继续可见。收回外发许可、归档、撤回或发布会使本课旧回答失效。

`mock` 用固定词项向量、模拟重排和本地摘录演示流程，页面显示「本地演示」。资料默认仅本地。即使启用生成，单块覆盖全文、疑似试题、隐私信息或无外发许可时也只能查看授权摘录。若想体验多段模拟回答，请使用预置的「循环控制」，或上传分章节的教学文本，审阅时明确许可将摘录用于在线生成。演示模式始终不访问供应商。

## 宿主机与真实 BGE

在 `backend/` 激活项目 Python 3.13 虚拟环境。按 README 设置目标数据库并启用 vector，核对迁移后执行下列命令。

```powershell
python -m pip install -r requirements.txt
python -m alembic upgrade head
python -m pip install -r requirements-rag.txt
python -m scripts.prepare_rag_models
```

最后两条只在使用 BGE 时需要。模型下载目录默认是仓库同级的 `rag-models/`。`RAG_MODEL_DIR` 可用绝对路径或相对仓库根目录的路径，目录下应有 `bge-base-zh-v1.5/` 与 `bge-reranker-base/`。只使用可信权重。模型仅从本地加载，首次加载较慢。CUDA 需安装适配设备且与依赖文件匹配的 PyTorch 版本。`RAG_DEVICE=auto` 在没有 CUDA 时选用 CPU。

在根目录 `.env` 设置 `RAG_ENABLED=true`、`RAG_RETRIEVER=bge`、`RAG_LLM_MODE=mock`、`RAG_ALLOW_EXTERNAL=false`。在 `backend/` 执行 `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`，另一个终端在 `frontend/` 执行 `npm ci` 和 `npm run dev`。只需模拟检索时用 `RAG_RETRIEVER=mock`，不装推理依赖。切换检索模型后旧索引不会混用，重新上传新版并发布，合成讲义可按新模型再运行一次种子脚本。宿主机演示脚本也要求开发环境的 `DATABASE_URL` 指向 `exam_demo`。

容器使用 BGE 时先在宿主机准备模型，改用 `RAG_RETRIEVER=bge`，重新构建覆盖配置。镜像安装 CPU 推理依赖，模型以只读方式挂载到 `/models`。只启动一个后端进程，防止重复占用显存。

## 可选在线生成

- `RAG_LLM_MODE=off` 仅检索。启用在线生成需使用真实 BGE，在服务端设置 `RAG_LLM_MODE=online`、`RAG_ALLOW_EXTERNAL=true` 和 `LLM_API_KEY`，重启后端。不要使用 `VITE_` 前缀。默认请求 `https://api.deepseek.com/chat/completions`，模型名 `deepseek-flash` 可通过 `LLM_MODEL` 更改。使用前核对供应商账号能调用的模型和价格。
- 限制每人每课每分钟 `RAG_PER_MINUTE` 次，默认 12。每天按 UTC 分桶，默认 `RAG_DAILY_BUDGET_FEN=100`。按计划中的 3000 输入和 500 输出上限，每次外发前预扣 1 分，失败也计数。这是按预估单价限制尝试次数，实际费用以供应商账单为准，需另设供应商侧额度。Redis 断开时保留本地检索。删除会话立即停止访问，默认 30 天后清理，可用 `RAG_RETENTION_DAYS` 调整。
- 模型无法加载时检查目录、文件版本和推理依赖。重排失效时只给出线索。扫描件、外链、宏和无法安全识别的内容请先转为审阅过的文字版 PDF。不要上传试卷、答卷、成绩或个人信息，自动筛查无法替代人工检查。

## 复验和停用

已完成首次改密的演示环境中，设置 `TEACHER1_PASSWORD`、`STUDENT1_PASSWORD`、`STUDENT2_PASSWORD` 为各自当前密码和 `UI_URL` 为本机站点地址，在 `frontend/` 执行 `npm run verify:rag`。此脚本只对检索和生成均为 mock、关闭外发的本机演示服务操作，会添加并归档一份自建讲义，创建测试会话。另可按 [验证记录](../verification/rag-gate-08.md) 复验后端与基础流程。

停用时将宿主机 `RAG_ENABLED=false` 并重启，或仅用基础配置 `docker compose --profile full up -d --build --force-recreate --no-deps --wait backend frontend`。保留迁移、数据卷和原件。仅在隔离空库验证 `alembic downgrade b2d687c14f61`，存在资料或会话时会拒绝回滚。
