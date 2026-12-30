import { lazy, Suspense, useState } from "react";
import { createRoot } from "react-dom/client";
import { QueryClientProvider, useQuery } from "@tanstack/react-query";
import {
  BrowserRouter,
  Routes,
  Route,
  NavLink,
  Navigate,
  Link,
} from "react-router-dom";
import {
  Layers,
  GraduationCap,
  ClipboardCheck,
  ChartColumn,
  TrendingUp,
  UserRound,
  UsersRound,
  School,
  ListChecks,
  ChevronDown,
  FileCheck,
  Library,
  MessagesSquare,
} from "lucide-react";
import { api, cache, logout, useAction, type S } from "./api/client";
import { ErrorText, Load, labels } from "./ui";
import Courses from "./Courses";
import { PasswordForm } from "./PasswordForm";
import { Tasks, Detail } from "./Tasks";
import { Grades, Review } from "./Papers";
import "./style.css";
const Analytics = lazy(() => import("./Analytics"));
const Accounts = lazy(() => import("./Accounts"));
const Classes = lazy(() => import("./Classes"));
const Enrollments = lazy(() => import("./Enrollments"));
const Materials = lazy(() => import("./Materials"));
const QA = lazy(() => import("./QA"));
const logo = (
  <strong>
    <Layers size={34} color="#5046dc" />
    课序
  </strong>
);
function Login() {
  const [register, set] = useState(false);
  const action = useAction(async (f: FormData) => {
    if (register) await api.post("/auth/register", Object.fromEntries(f));
    const data = new URLSearchParams({
      username: String(f.get("username")),
      password: String(f.get("password")),
    });
    sessionStorage.setItem(
      "token",
      (await api.post<S["TokenResponse"]>("/auth/login", data)).data
        .access_token,
    );
    location.replace("/");
  });
  return (
    <div className="grid place-items-center min-h-screen p-4">
      <section className="w-full max-w-sm">
        {logo}
        <h2>{register ? "学生注册" : "登录课程与考试系统"}</h2>
        {!register && location.search === "?changed" && (
          <p role="status">密码已修改，请使用新密码登录。</p>
        )}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            action.mutate(new FormData(e.currentTarget));
          }}
        >
          {(register
            ? ["账号", "姓名", "班级代码", "密码"]
            : ["账号", "密码"]
          ).map((l, i) => (
            <label key={l}>
              {l}
              <input
                required
                name={
                  (register
                    ? ["username", "name", "class_code", "password"]
                    : ["username", "password"])[i]
                }
                type={l === "密码" ? "password" : "text"}
                autoComplete={
                  l === "密码"
                    ? register
                      ? "new-password"
                      : "current-password"
                    : l === "账号"
                      ? "username"
                      : "off"
                }
              />
            </label>
          ))}
          <ErrorText error={action.error} />
          <button disabled={action.isPending}>
            {register ? "注册并登录" : "登录"}
          </button>
        </form>
        <button
          className="link mt-4"
          disabled={action.isPending}
          onClick={() => {
            action.reset();
            set(!register);
          }}
        >
          {register ? "返回登录" : "学生注册"}
        </button>
      </section>
    </div>
  );
}
function Home({ user: u }: { user: S["UserProfile"] }) {
  const capability = useQuery({
    queryKey: ["qa-capabilities", u.id],
    enabled: !u.must_change_password && u.role !== "admin",
    queryFn: async () =>
      (await api.get<S["Capabilities"]>("/qa/capabilities")).data,
  });
  const rag = capability.data?.enabled === true;
  if (u.must_change_password)
    return (
      <div className="grid min-h-screen place-items-center p-4">
        <section className="w-full max-w-md">
          {logo}
          <h2>修改初始密码</h2>
          <p>
            {u.name}（{u.username}），请先设置个人密码，再继续使用系统。
          </p>
          <PasswordForm username={u.username} />
          <button className="link mt-4" onClick={logout}>
            退出登录
          </button>
        </section>
      </div>
    );
  const teacher = u.role === "teacher",
    admin = u.role === "admin";
  const menu = admin
    ? ([
        ["accounts", "账号管理", UsersRound],
        ["classes", "班级管理", School],
        ["enrollments", "选课管理", ListChecks],
      ] as const)
    : ([
        ["courses", teacher ? "课程管理" : "我的课程", GraduationCap],
        ["tasks", "作业与测试", ClipboardCheck],
        ...(teacher
          ? [
              ["review", "批改与成绩", FileCheck],
              ["questions", "试题分析", ChartColumn],
            ]
          : [["grades", "我的成绩", ChartColumn]]),
        ["analysis", teacher ? "班级分析" : "个人分析", TrendingUp],
      ] as const);
  return (
    <>
      <aside>
        {logo}
        <nav>
          {menu.map(([path, name, Icon]) => (
            <NavLink key={String(path)} to={"/" + path}>
              <Icon />
              {String(name)}
            </NavLink>
          ))}
          {rag && (
            <NavLink to={teacher ? "/materials" : "/qa"}>
              {teacher ? <Library /> : <MessagesSquare />}
              {teacher ? "课程知识库" : "课程答疑"}
            </NavLink>
          )}
        </nav>
        <Link className="profile" to="/profile" aria-label="个人信息">
          <UserRound />
          <span>
            {u.name}
            <small>
              {labels[u.role]} · {u.username}
            </small>
          </span>
          <ChevronDown />
        </Link>
      </aside>
      <main>
        <Suspense fallback="加载中…">
          <Routes>
            <Route
              path="/profile"
              element={
                <>
                  <h1>个人信息</h1>
                  <section>
                    <h2>{u.name}</h2>
                    <p>
                      {u.username} · {labels[u.role]}
                      {u.class_name &&
                        " · " + u.class_name + " " + u.class_code}
                    </p>
                    <button onClick={logout}>退出登录</button>
                  </section>
                  <section>
                    <h2>修改密码</h2>
                    <PasswordForm username={u.username} />
                  </section>
                </>
              }
            />
            {admin ? (
              <>
                <Route path="/accounts" element={<Accounts />} />
                <Route path="/classes" element={<Classes />} />
                <Route path="/enrollments" element={<Enrollments />} />
              </>
            ) : (
              <>
                <Route
                  path="/courses"
                  element={<Courses teacher={teacher} rag={rag} />}
                />
                <Route
                  path={teacher ? "/materials" : "/qa"}
                  element={
                    capability.isPending ? (
                      <p>加载中…</p>
                    ) : !rag ? (
                      <p>课程答疑未启用</p>
                    ) : teacher ? (
                      <Materials />
                    ) : (
                      <QA user={u.id} mode={capability.data?.mode ?? "off"} />
                    )
                  }
                />
                <Route path="/tasks" element={<Tasks teacher={teacher} />} />
                <Route
                  path="/tasks/:id"
                  element={<Detail teacher={teacher} />}
                />
                <Route
                  path="/analysis"
                  element={<Analytics teacher={teacher} />}
                />
                {teacher ? (
                  <>
                    <Route path="/review" element={<Review />} />
                    <Route
                      path="/questions"
                      element={<Analytics teacher questions />}
                    />
                  </>
                ) : (
                  <Route path="/grades" element={<Grades />} />
                )}
              </>
            )}
            <Route
              path="/"
              element={
                <Navigate replace to={admin ? "/accounts" : "/courses"} />
              }
            />
            <Route path="*" element={<p>无权限或页面不存在</p>} />
          </Routes>
        </Suspense>
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(
  <QueryClientProvider client={cache}>
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route
          path="*"
          element={
            sessionStorage.getItem("token") ? (
              <Load<S["UserProfile"]> url="/auth/me">
                {(user) => <Home user={user} />}
              </Load>
            ) : (
              <Navigate replace to="/login" />
            )
          }
        />
      </Routes>
    </BrowserRouter>
  </QueryClientProvider>,
);
