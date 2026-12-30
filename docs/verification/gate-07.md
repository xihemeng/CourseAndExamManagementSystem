# Gate 7 前端页面与浏览器验收记录

2026-12-30，Windows PowerShell、Node.js v24.14.1、Playwright 和本机 Microsoft Edge。**Gate 7 通过，Gate 8 前置条件满足。** 使用既有的 `exam_demo`，前端 `http://127.0.0.1:5173` 通过 Vite 代理连接后端 `http://127.0.0.1:8000`。未更改后端、表结构、迁移、开发库或本地配置。

[开发计划](../../BasicSystemDevelopment.md) · [启动与复现](../../README.md#gate-7-浏览器验收) · [代码阅读教程](../tutorials/gate-07.md)

## 1. 改动文件

| 文件 | 用途 |
| --- | --- |
| `frontend/package.json`、`package-lock.json`、`index.html`、`vite.config.ts`、`tsconfig.json`、`eslint.config.js` | 开发代理、构建、类型检查和验收命令 |
| `frontend/src/api/client.ts`、`schema.d.ts`、`frontend/.gitattributes` | 统一地址、令牌、异常处理、OpenAPI 类型。生成文件固定 LF，避免 Windows 检出时自动换行导致类型检查误报 |
| `frontend/src/main.tsx`、`ui.tsx`、`style.css` | 登录与注册、个人资料、角色路由、加载和失败状态、响应式布局 |
| `frontend/src/Courses.tsx`、`Tasks.tsx`、`Papers.tsx` | 建课选课、任务编辑发布、交卷、附件、评分和公布 |
| `frontend/src/Scope.tsx`、`Analytics.tsx` | 联动选择课程、任务和班级，展示三类分析 |
| `frontend/verify.mjs` | Edge 浏览器验收、超时与重复交卷回归、已上传附件复查 |
| `README.md`、`docs/tutorials/gate-07.md`、`docs/verification/gate-07.md` | 操作、讲解与验收证据 |

## 2. 接口与构建

读取运行中的 `/openapi.json`，核对 23 条路径及请求响应字段。以下命令在 `frontend/` 执行，输出节选，退出码均为 0。检查类型时需保持后端运行。

```text
> node --version
v24.14.1
> npm run check:api
> openapi-typescript http://127.0.0.1:8000/openapi.json -o src/api/schema.d.ts --check
✨ openapi-typescript 7.13.0
> npm run lint
> eslint src verify.mjs vite.config.ts
> npm run build
> tsc --noEmit && vite build
vite v7.3.8 building client environment for production...
✓ 2987 modules transformed.
dist/index.html                      0.69 kB │ gzip:   0.48 kB
dist/assets/index-CH60p6B8.css       8.44 kB │ gzip:   2.90 kB
dist/assets/index-EWmDXl-n.js      393.17 kB │ gzip: 127.86 kB
dist/assets/Analytics-CZyx4_Op.js  485.51 kB │ gzip: 138.21 kB
✓ built in 4.32s
```

## 3. 师生浏览器流程

从建课开始，所有业务写入均由网页操作触发。脚本运行时保留先前演练数据。最后一次运行的实际输出如下，课程名和 ID 随运行变化。

```text
> npm run verify
> node verify.mjs
H1 class means 71.25 / 55, distributions, rankings, questions and personal trends passed
验收1798615196462 enrolled
验收1798615196462作业 /tasks/17
download verified submission-51.bin
download verified submission-51.bin
验收1798615196462作业 passed
验收1798615196462测验 /tasks/18
blank warning, interrupted requests, receipt lookup, 409 and reload passed
验收1798615196462测验 passed
401 passed, no page errors
```

| 检查 | 实际结果 |
| --- | --- |
| 建课、编辑与名单 | teacher1 先绑定一班，再改名并追加二班。两名学生确认选课，按班只看到对应的 student1 或 student2 |
| 草稿与发布 | 作业和测试分别保存草稿，编辑分值从 5 改为 10，详情显示后端满分 10 后发布 |
| 全课作业 | 先交 2，再改为 3 并附加文件，师生两端均下载到内容 `gate7`。提前结束后刷新没有作答框 |
| 一班测试 | 二班列表无此任务，详情链接显示无权限。一班看到倒计时，空题可取消，交卷后刷新仍为只读 |
| 超时与冲突 | Playwright 模拟请求中断和回执查询 503，交卷按钮保持禁用。手工重查确认未提交后答案仍为 2。第二次让后端真实写入后丢弃响应，回查恢复锁定。另一窗口提交不同答案，收到真实 409 并显示原答案 2 |
| 评分与查分 | 待批改时禁止公布。批改后、公布前，个人答卷无分数且成绩列表没有该任务。公布后作业 0/10、测试 10/10，个人趋势分别为 0% 和 100% |
| 无数据与零分 | 新作业一班均分 0，正确率 0%，区分度暂无数据。二班应交 1、未交 1，均分暂无数据，图表和排行不残留一班结果 |
| 认证失效 | 移除一次个人信息请求的认证头，真实 401 后回到 `/login` |

另一次用已公布的作业单独检查下载。该命令不会新建课程。这里没有重启容器，持久化验证留给 Gate 8。

```text
> $env:CHECK_PATH = '/tasks/13'
> npm run verify
download verified submission-47.bin
```

## 4. 图表和补充检查

- 对照 Gate 6 的 H1 固定样本，班级分析一班应交 10、未交 2、已批 8、均分 71.25，五段人数 `[2,1,2,1,2]`，最弱为文件操作 37.5%。切二班后为 9、1、8、55，五段人数 `[4,2,1,1,0]`，最弱为字符串 12.5%。试题分析两班第一题均分 17.5 和 15，正确率 75% 和 62.5%，区分度 0 和 1。
- student1 主课 H1、T1 得分率为 50% 和 80%，切对照课只剩 D1 的 70%。主课个人分析接口返回函数、字符串、循环、数组、文件操作的正确率依次为 0.5、0、1、1、0.5。浏览器柱状图显示 50%、0%、100%、100%、50%。
- 补充用 Edge 验证了错误密码、无效班级、C02 注册自动登录、个人信息、退出登录、学生访问教师路由和管理员访问任务路由。演示库保留一名未选课的注册学生。
- 按课程、作业、进行中筛选 H3，输入文字后模拟后台轮询 503。失败时和点击“重新加载”后输入都保留，未提交 H3。未消耗预置 T2 交卷机会。
- 在 1366×900 和 390×844 视口复核班级分析，均分完整显示，分数段人数随班级更新。页面标题为“课序 · 课程与考试管理”，无空白页、Vite 错误遮罩或未捕获的页面异常。失败用例按预期产生 HTTP 错误和网络中断。未进行跨浏览器兼容性测试。

## 5. 下一阶段

Gate 8 可以沿用同一套师生流程，使用 `UI_URL` 指向容器前端，用 `CHECK_PATH` 复查重启前上传的附件。Dockerfile、Compose 的 `full` 配置、附件卷和 GitHub Actions 均属于下一阶段。
