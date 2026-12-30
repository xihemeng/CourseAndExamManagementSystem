# Gate 3 · 同一个 /me 接口，为什么能认出不同的人？

学生甲和张老师在浏览器里都点了“个人信息”。两次请求的地址都是 `GET /api/v1/auth/me`，没有传学号、工号，也没把姓名放在网址里。后端怎么知道该把谁的资料发回来？

这节课先用 Swagger 做一遍实验，再沿着一条请求读懂路由、密码校验、JWT 和角色判断。最后用 pytest 验证一个容易混淆的场景。**一个人已经成功登录，为什么仍然不能访问某个接口？**

[上节课 · 数据库和事务](gate-02.md) · [环境与账号](../../README.md#gate-3-账号与登录) · [本阶段验收记录](../verification/gate-03.md)

## 1. 五分钟实验，先看 401 和 200

先记住一个来回。浏览器向后端发一条**请求**，后端处理后返回一条**响应**。项目里的 `GET` 用来读取资料，`POST` 用来提交注册或登录信息。Swagger 是能直接发送这些请求的接口文档页面。学生和教师的正式网页要到 Gate 7 才会接入。

如果刚拿到项目，先按 [README](../../README.md) 完成环境初始化、迁移和账号创建。已有 Gate 3 环境的同学，在项目根目录打开 PowerShell。

```powershell
docker compose up -d --wait db redis
Set-Location .\backend
.\.venv\Scripts\Activate.ps1
$env:APP_ENV = 'development'
python -m scripts.seed --base
uvicorn app.main:app --reload --port 8000
```

`--base` 是初始化基础账号的选项。看到 `exam: added 0 classes, 0 users` 表示这次没有新增记录。Uvicorn 会在当前终端持续运行，看到 `Application startup complete.` 就可以打开浏览器了。后面的命令请在第二个终端中执行，进入 `backend/` 并激活虚拟环境。

### 先不登录

打开 [Swagger 接口文档](http://127.0.0.1:8000/docs)。展开 **GET /api/v1/auth/me**，点 **Try it out**，再点 **Execute**。在 **Server response** 里找到状态码 `401` 和这段响应正文。

```json
{"detail": "请先登录"}
```

状态码告诉调用者请求的结果，正文可以提供更具体的信息。上面用的是 JSON，一种用文本表示结构化数据的格式。花括号里，`detail` 是字段名，`请先登录` 是它的值。这里网页能打开，服务器也有响应。缺少的是能证明请求身份的凭证。

### 换两个身份再试

1. 点页面上方的 **Authorize**。在 `username` 填 `student1`，在 `password` 填本机项目根目录 `.env` 中首次建号时的 `SEED_PASSWORD`。其余字段保留默认值，点 **Authorize → Close**。
2. 回到刚才的 `/me`，再点 **Execute**。这次应看到 `200`。下面是本机实际响应，其他环境的自增编号可能不同。
3. 点页面上方的授权按钮，选择 **Logout → Close**。再用 `teacher1` 授权，重新执行 `/me`。对照表格，找出哪几个字段变了。

```json
{
  "id": 1,
  "username": "student1",
  "name": "学生甲",
  "role": "student",
  "class_id": 1,
  "class_code": "C01",
  "class_name": "一班"
}
```

| 操作 | 状态码 | 应看到什么 |
| --- | --- | --- |
| 未登录 | 401 | `请先登录` |
| 用 `student1` 授权 | 200 | `student`、`C01`、一班 |
| 换成 `teacher1` | 200 | `teacher`，三个班级字段均为 `null` |
| 退出后再次执行 | 401 | 又需要登录 |

教师的班级字段为空符合 [Gate 2 的用户模型](../../backend/app/models/courses.py)。学生属于一个行政班，教师通过授课关系关联课程。当前还没有课程数据。

**面试题 1　HTTP 无状态，登录后怎么知道我是谁？**

看 Swagger 生成的 **Curl** 请求，在成功的那次请求中找 `Authorization`。下面只展示格式。请别把真正的令牌或完整的 Curl 命令发给别人。

```http
GET /api/v1/auth/me HTTP/1.1
Host: 127.0.0.1:8000
Authorization: Bearer <登录时获得的令牌>
```

请求头是一组随请求一起发送的附加信息。`Bearer` 表示持有这段令牌的客户端可以用它证明身份。Swagger 在登录时拿到令牌，之后替你把它放进受保护接口的请求头。服务端每次都重新校验凭证。两个用户请求的地址相同，携带的令牌不同。

## 2. 从启动命令找到处理请求的 Python 函数

把 `uvicorn app.main:app --reload --port 8000` 拆开读。

| 部分 | 在项目中的含义 |
| --- | --- |
| `uvicorn` | 接收 HTTP 请求，按 Python 的 ASGI 接口规范交给应用 |
| `app.main` | 在 `backend/` 下找到 [app/main.py](../../backend/app/main.py) |
| 冒号后的 `app` | 使用文件末尾 `app = create_app()` 创建的 FastAPI 对象 |
| `--reload` | 开发时检测代码变化，自动重启服务 |
| `--port 8000` | 浏览器访问后端用的端口，和 PostgreSQL 的端口分别配置 |

打开 [应用入口](../../backend/app/main.py)、[API 前缀](../../backend/app/api/__init__.py) 和 [认证路由](../../backend/app/api/auth.py)。把三段路径拼起来，就能解释 Swagger 中的完整地址。

```text
应用统一前缀       /api/v1
账号路由的前缀     /auth
函数对应的路径     /me
最终请求           GET /api/v1/auth/me
```

```python
@router.get("/me", summary="读取当前用户和所属班级", responses={401: {"model": ErrorResponse}})
def me(db: Database, user: CurrentUser) -> UserProfile:
    return auth.profile(db, user)
```

函数上方的 `@router.get` 是装饰器，它向框架登记哪个函数负责这个请求。参数里的 `db` 和 `user` 由 FastAPI 准备。箭头后的 `UserProfile` 描述要返回的字段。它列出了姓名、角色和班级，里面没有密码哈希。

**面试题 2　路由只有一行，其他逻辑去了哪里？**

| 先读这里 | 它负责回答的问题 |
| --- | --- |
| [api/auth.py](../../backend/app/api/auth.py) | 客户端发到哪个地址、使用什么方法？ |
| [schemas/auth.py](../../backend/app/schemas/auth.py) | 请求可以带哪些字段，响应允许返回哪些字段？ |
| [api/deps.py](../../backend/app/api/deps.py) | 这次请求使用哪个数据库会话，当前用户是谁？ |
| [services/auth.py](../../backend/app/services/auth.py) | 谁能注册、如何处理账号冲突、事务何时结束？ |
| [repositories/users.py](../../backend/app/repositories/users.py) | 如何根据班级代码或账号找到数据库记录？ |
| [core/security.py](../../backend/app/core/security.py) | 怎样核对密码、签发和校验令牌？ |

**自己验证一次接口契约。** 在第二个 PowerShell 终端执行这三行。它们只读取公开的接口描述，不需要密码。

```powershell
$spec = Invoke-RestMethod 'http://127.0.0.1:8000/openapi.json'
$spec.paths.PSObject.Properties.Name
$spec.components.securitySchemes.OAuth2PasswordBearer.flows.password.tokenUrl
```

前三个路径依次是 `/api/v1/auth/register`、`/api/v1/auth/login` 和 `/api/v1/auth/me`，最后一条命令再次输出登录地址。Swagger 就是根据这份 OpenAPI 描述生成可操作的页面。后续前端也可以用它确认字段名、类型和可空性。

## 3. 学生注册，谁来决定角色和班级

注册接口接收 JSON。下面用一个虚构的账号演示请求结构。想在开发库保留新学生，可以在 Swagger 中替换账号和示例密码后提交。只想做练习的同学直接运行本节最后的测试即可。

```json
{
  "username": "lin01",
  "name": "小林",
  "password": "请换成自己的本地练习密码",
  "class_code": "C01"
}
```

[StudentRegistration](../../backend/app/schemas/auth.py) 用 Pydantic 描述和验证请求。它声明了上面四个字段，并设置了 `model_config = ConfigDict(extra="forbid")`。多交一个 `role` 或 `class_id` 都会得到 422。账号、姓名和班级代码会去掉首尾空白，密码保留原始字符。

再看 [注册服务](../../backend/app/services/auth.py) 中的关键部分。

```python
with db.begin():
    group = users.find_class(db, data.class_code)
    if group is None:
        raise UnknownClass("班级代码不存在")
    user = users.insert_user(
        db,
        username=data.username,
        name=data.name,
        password_hash=hash_password(data.password.get_secret_value()),
        role="student",
        class_id=group.id,
    )
    if user is None:
        raise UsernameTaken("账号已被注册")
    return _profile(user, group)
```

读这一段时，先圈出两个值。`role="student"` 由后端指定，`class_id=group.id` 来自数据库查到的班级。`with db.begin()` 将这段操作放进事务，正常退出时提交，抛出异常时回滚。[应用入口](../../backend/app/main.py) 再把不同异常转换成 HTTP 响应。

**面试题 3　前端没有“选择教师”的按钮，后端还要校验吗？** 仍要校验。客户端可以自己构造请求，后端要明确规定可接受的字段和能够创建的角色。这里即使请求里多写了 `"role": "teacher"`，也不会产生教师账号。

**面试题 4　两个人同时注册同一个账号怎么办？** 上节课给 `users.username` 加了唯一约束。[数据访问层](../../backend/app/repositories/users.py) 使用 `.on_conflict_do_nothing(index_elements=[User.username]).returning(User)`。成功时返回刚创建的用户。账号冲突时不会覆盖原用户，服务读到 `None` 后返回 409。你可以用下面的测试验证原姓名仍然保留。

```powershell
pytest -q tests/test_auth.py -k 'register_login or registration_rejects_privileged or unknown_class'
```

| 修改请求 | 预期 | 在哪里决定 |
| --- | --- | --- |
| 四个字段合法且账号未用过 | 201 | 完成注册事务 |
| 班级代码填成不存在的值 | 400 | 服务找不到班级 |
| 额外指定教师、管理员或班级编号 | 422 | 请求模型拒绝多余字段 |
| 再用同一账号提交 | 409 | 数据库唯一约束及服务的冲突处理 |

## 4. 登录时，服务器怎么核对密码

从 [登录路由](../../backend/app/api/auth.py) 看请求格式。函数参数里的 `OAuth2PasswordRequestForm` 让 FastAPI 从表单读取账号和密码。下面两行来自接口测试，留意 `json=` 和 `data=` 的区别。

```python
response = client.post(REGISTER, json=STUDENT)
response = client.post(LOGIN, data={"username": username, "password": PASSWORD})
```

| 接口 | 请求正文的类型 | 原因 |
| --- | --- | --- |
| `POST /api/v1/auth/register` | `application/json` | 用注册模型校验四个字段 |
| `POST /api/v1/auth/login` | `application/x-www-form-urlencoded` | 与 Swagger 的 OAuth2 密码表单对接 |
| `GET /api/v1/auth/me` | 无需正文 | 令牌在请求头里 |

**面试题 5　账号和密码明明正确，为什么登录返回 422？** 先看响应状态码。若发送了 JSON，解析表单的步骤就可能失败，还没执行密码验证。发对表单后，如果账号或密码不匹配，本项目返回 `401` 和统一的 `账号或密码错误`。试试这两个用例。

```powershell
pytest -q tests/test_auth.py -k 'login_uses_form or bad_credentials'
```

**面试题 6　五个演示账号的初始密码相同，为什么库里有五份不同的哈希？**

[初始化脚本](../../backend/scripts/seed.py) 为每个新账号单独调用一次 [hash_password](../../backend/app/core/security.py)。Passlib 使用 bcrypt 将密码和一段随机数据一起计算，得到用于验证密码的哈希值。那段随机数据称为“盐”，每次生成哈希时都会重新产生。盐和计算参数会一起记录在哈希字符串中。登录时，`verify` 用这些信息核对输入的密码，整个过程无需从数据库还原明文密码。你可以用一段只在内存中运行的代码观察结果。

```powershell
@'
from app.core.security import hash_password, verify_password

sample = "only-a-local-example"
a = hash_password(sample)
b = hash_password(sample)
print(a == b)
print(verify_password(sample, a))
print(verify_password("different", a))
'@ | python -
```

预期依次是 `False`、`True`、`False`。直接拿两次生成的哈希做相等比较，会把正确密码也判断成错误。代码只输出布尔值，不输出密码哈希。

**字节和字符有什么区别？** 本项目按 UTF-8 编码后的字节数检查 bcrypt 的输入，最多 72 字节。一个“密”字占 3 字节，24 个刚好达到上限。注册和登录都会检查，避免更长的输入被悄悄截短。可以用 `python -c "print(len(('密' * 24).encode('utf-8')))"` 算一次。有关自动生成盐及输入上限的说明见 [Passlib 的 bcrypt 文档](https://passlib.readthedocs.io/en/stable/lib/passlib.hash.bcrypt.html)。

## 5. 登录成功后为什么还要发 JWT

登录成功，后端向客户端返回两个字段。下方省略了真实令牌。

```json
{
  "access_token": "<本次登录的令牌>",
  "token_type": "bearer"
}
```

JWT 是 JSON Web Token 的缩写。本项目将它作为有时限的登录凭证，这样查个人资料时就不用重新发送账号密码。在 [security.py](../../backend/app/core/security.py) 中，`create_access_token` 把几项信息放进 JWT 的数据部分，也叫载荷。每一项称为一个声明。你可以把它们读成四个问题。

```python
claims = {
    "sub": str(user_id),
    "aud": AUDIENCE,
    "iat": now,
    "exp": now + timedelta(minutes=auth.jwt_expire_minutes),
}
```

| 字段 | 问题 | 项目里的值 |
| --- | --- | --- |
| `sub` | 这是谁的凭证？ | 用户主键转成的字符串，例如 `"1"` |
| `aud` | 哪个环境的服务可以接收？ | 开发环境是 `course-exam-development`，测试环境是 `course-exam-test` |
| `iat` | 何时签发？ | 以 UTC 计算的当前时间 |
| `exp` | 何时失效？ | 签发时间加 `JWT_EXPIRE_MINUTES`，默认为 60 分钟 |

**面试题 7　JWT 既然带有签名，能把密码放进去吗？** 本项目使用的签名能帮助服务端验证令牌来源和内容是否被改动。拿到令牌的人仍然能读取载荷，所以这里不放密码、哈希或密钥。使用令牌时也要保护令牌本身。可对照 [FastAPI 的 JWT 教程](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/)。

`decode_access_token` 要求四个声明都存在，指定允许的算法和接收方，并让 PyJWT 检查签名和时效。通过后才把 `sub` 转回用户编号。缺失、过期、格式不合法的凭证都不能换取用户资料。关于必填声明和有效性校验的区别，可查看 [PyJWT 的解码选项](https://pyjwt.readthedocs.io/en/stable/api.html#jwt.decode)。

**追问　为什么退出后返回 401？** 在本次实验中，Swagger 点 Logout 后停止附加令牌。服务端还没有做令牌撤销。假如某个客户端保留了有效令牌的副本，它仍可能在过期前使用该副本。请使用本机练习账号，并避免分享带凭证的截图。

## 6. FastAPI 是怎么把当前用户传进来的

回忆第二节的 `me(db: Database, user: CurrentUser)`。打开 [deps.py](../../backend/app/api/deps.py)，把两个名字展开。

```python
Database = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
```

`Annotated` 的第一项描述 Python 类型，`Depends` 告诉框架从哪个函数取得这个值。这种由框架把函数需要的对象准备好再传入的做法叫**依赖注入**。

```text
GET /api/v1/auth/me
  ├─ get_db()                  打开这次请求的数据库会话
  └─ get_current_user()
       ├─ oauth2_scheme        从 Authorization 头取令牌
       ├─ decode_access_token  校验令牌并取得用户编号
       └─ users.get_user       按编号读取用户及当前角色
  → me() 调用 auth.profile() 查班级，返回 UserProfile
  → get_db() 完成收尾，释放会话
```

**面试题 8　为什么这里用 `yield`？**

```python
def get_db() -> Iterator[Session]:
    with SessionLocal() as db:
        yield db
```

请求执行期间会话保持可用。框架结束这次依赖的使用时，生成器继续收尾，退出 `with` 并关闭会话。同一请求中，路由和身份校验默认复用这次 `get_db` 的结果。注册事务由业务层管理，单独打开会话不会替你提交写入。

**面试题 9　已经有令牌，为什么还要查用户表？** 数据库中的角色可能已改变。这里每个请求都根据用户编号重新查数据库，后续的权限判断使用查到的角色。用户不存在时，旧令牌也无法继续取得资料。下一节的测试会亲手验证角色变化。

## 7. 登录成功，访问仍然可能被拒绝

身份认证回答“你是谁”，授权回答“你可以做什么”。打开 [require_role](../../backend/app/api/deps.py) 看它们的先后顺序。

```python
def require_role(*roles: str) -> Callable[[User], User]:
    def check(user: CurrentUser) -> User:
        if user.role not in roles:
            raise Forbidden("当前角色无权访问")
        return user

    return check
```

`require_role("teacher")` 先生成一个记住了 `"teacher"` 的函数 `check`。这种内部函数保留外部变量的写法叫**闭包**。请求到来时，FastAPI 先取得当前用户，再执行 `check`。这里按角色名单逐项匹配，管理员也不会自动获得教师权限。

**面试题 10　401、403、404 到底差在哪？**

| 试验 | 结果 | 含义 |
| --- | --- | --- |
| 没有令牌去查 `/me` | 401 | 请求没提供有效登录凭证 |
| 学生登录后访问测试应用的教师接口 | 403 | 用户身份有效，但角色不满足要求 |
| 教师访问同一测试接口 | 200 | 用户身份和角色都符合要求 |
| 在正式应用访问 `/test/teacher` | 404 | 正式应用没有注册这条路由 |

为什么你在 Swagger 找不到这个教师接口？[test_auth.py](../../backend/tests/test_auth.py) 用 `create_app()` 新建了独立的测试应用，并替换了它的数据库依赖。

```python
test_app = create_app()
test_app.dependency_overrides[get_db] = lambda: db_session

@test_app.get(TEACHER_ONLY)
def teacher_only(user: User = Depends(require_role("teacher"))):
    return {"username": user.username}
```

这样可以先验证权限代码，不必提前写建课功能。接口测试使用 [Gate 2 的事务夹具](../../backend/tests/conftest.py)，结束时会清掉写入测试库的班级和账号。运行下面的用例。

```powershell
pytest -q tests/test_auth.py::test_teacher_route_checks_database_role
```

它先验证学生被拒绝、教师可以访问，再把这位教师在测试库中的角色改为 `admin`，带着**同一枚令牌**重新访问。结果变为 403。请回到第 5 节检查令牌中有没有 `role` 字段，再解释这个结果。

**追问　允许跨域是不是就有权限？** 在 [main.py](../../backend/app/main.py) 中，CORS 允许来自 `http://localhost:5173` 的浏览器前端跨域调用后端。浏览器根据跨域响应头决定该页面能否读取响应。就算来源符合要求，缺少令牌时调用 `/me` 仍会得到 401。

## 8. 合上代码自测

| 现象 | 先检查哪里 |
| --- | --- |
| 注册填了班级名称“一班”，返回 400 | 看 `class_code`，开发库使用代码 `C01` |
| 登录成功，手动发请求查资料返回 401 | 看请求头是否带有 `Authorization: Bearer <令牌>`，以及令牌是否过期 |
| 改了 `.env` 的演示密码，再跑 `--base` 仍要用旧密码 | 查看 `seed_base` 遇到已有账号时的 `continue`，脚本保留原密码 |
| 学生角色不能使用教师接口，前端该怎么做？ | 提示无权限。即使网页隐藏了入口，后端仍必须校验 |
| 张老师能否修改李老师的课程？ | 角色校验只说明他是教师。下一阶段还要比较课程的 `teacher_id` 和当前用户编号 |

最后运行 `pytest -q`。如果你能不看代码，从 Swagger 的一次授权讲到数据库查角色，再解释为什么测试路由在正式应用上返回 404，就可以进入 Gate 4 了。
