import { useEffect, useRef, useState } from "react";
import { UserRoundPlus } from "lucide-react";
import { api, useAction, type S } from "./api/client";
import { ErrorText, labels, Load, Select } from "./ui";
import { confirmedPassword, PasswordFields } from "./PasswordForm";

type Account = S["AccountInfo"];
type Edit =
  | { mode: "新建账号"; user?: undefined }
  | { mode: "修改姓名" | "重置密码" | "停用账号" | "启用账号"; user: Account };
const roles = ["student", "teacher", "admin"].map((id) => ({
  id,
  name: labels[id],
}));
const size = 10;

function Editor({
  edit: { mode, user },
  close,
}: {
  edit: Edit;
  close: (message?: string) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [role, setRole] = useState("student");
  useEffect(() => {
    const node = dialog.current!;
    node.showModal();
    return () => node.close();
  }, []);
  const save = useAction(async (form: FormData) => {
    const base = "/admin/accounts";
    const url = base + "/" + user?.id;
    if (!user) {
      if (role === "student" && !form.get("class_id"))
        throw new Error("请选择学生所属班级");
      await api.post(base, {
        username: String(form.get("username")).trim(),
        name: form.get("name"),
        role,
        class_id: role === "student" ? Number(form.get("class_id")) : null,
        new_password: confirmedPassword(form),
      });
    } else if (mode === "重置密码") {
      await api.post(url + "/password", {
        new_password: confirmedPassword(form),
      });
    } else if (mode === "修改姓名") {
      await api.patch(url, { name: form.get("name") });
    } else {
      await api.patch(url, { is_active: mode === "启用账号" });
    }
    close(mode + "成功 · " + (user?.username ?? form.get("username")));
  });
  return (
    <dialog
      ref={dialog}
      aria-labelledby="edit-title"
      onCancel={(e) => {
        e.preventDefault();
        if (!save.isPending) close();
      }}
    >
      <h2 id="edit-title">{mode}</h2>
      {user && (
        <p>
          {user.name} · {user.username} · {labels[user.role]}
        </p>
      )}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(new FormData(e.currentTarget));
        }}
      >
        {!user && (
          <>
            <label>
              账号
              <input
                name="username"
                required
                autoComplete="off"
                maxLength={64}
                pattern="\S+"
                title="账号不能包含空格"
              />
            </label>
            <label className="grid gap-1">
              角色
              <Select
                label="角色"
                options={roles.filter((r) => r.id !== "admin")}
                value={role}
                change={setRole}
              />
            </label>
            {role === "student" && (
              <Load<S["ClassInfo"][]> url="/admin/classes">
                {(groups) => (
                  <label className="grid gap-1">
                    所属班级
                    <select required name="class_id" defaultValue="">
                      <option value="" disabled>
                        {groups.length ? "请选择班级" : "暂无可选班级"}
                      </option>
                      {groups.map((g) => (
                        <option key={g.id} value={g.id}>
                          {g.name} · {g.code}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
              </Load>
            )}
          </>
        )}
        {(!user || mode === "修改姓名") && (
          <label>
            姓名
            <input
              name="name"
              required
              maxLength={100}
              defaultValue={user?.name}
            />
          </label>
        )}
        {(!user || mode === "重置密码") && (
          <>
            <PasswordFields label="临时密码" />
            <p>
              {user && "重置后将退出所有已登录设备。"}
              首次使用临时密码登录时须设置个人密码。
            </p>
          </>
        )}
        {mode === "停用账号" && (
          <p>停用后该用户将退出登录，无法继续使用系统。已有教学记录会保留。</p>
        )}
        {mode === "启用账号" && <p>启用后该用户可重新登录。</p>}
        <ErrorText error={save.error} />
        <div className="row justify-end">
          <button
            type="button"
            className="link"
            disabled={save.isPending}
            onClick={() => close()}
          >
            取消
          </button>
          <button disabled={save.isPending}>确认{mode}</button>
        </div>
      </form>
    </dialog>
  );
}

export default function Accounts() {
  const [edit, setEdit] = useState<Edit>();
  const [notice, setNotice] = useState("");
  const [search, setSearch] = useState("");
  const [role, setRole] = useState("");
  const [page, setPage] = useState(1);
  const params = new URLSearchParams({
    search,
    page: String(page),
    size: String(size),
  });
  if (role) params.set("role", role);
  return (
    <>
      <div className="row account-title justify-between mb-6">
        <h1>账号管理</h1>
        <button className="row" onClick={() => setEdit({ mode: "新建账号" })}>
          <UserRoundPlus size={18} />
          新建账号
        </button>
      </div>
      <section>
        <form
          className="account-search mb-4"
          onSubmit={(e) => {
            e.preventDefault();
            setSearch(
              String(new FormData(e.currentTarget).get("search")).trim(),
            );
            setPage(1);
            setNotice("");
          }}
        >
          <label className="grow basis-64">
            搜索账号
            <input
              name="search"
              type="search"
              placeholder="账号、姓名或班级"
              maxLength={100}
            />
          </label>
          <Select
            label="筛选角色"
            value={role}
            all="全部角色"
            options={roles}
            change={(r) => {
              setRole(r);
              setPage(1);
              setNotice("");
            }}
          />
          <button>查询</button>
        </form>
        {notice && <p role="status">{notice}</p>}
        <Load<S["AccountPage"]> url={"/admin/accounts?" + params}>
          {({ items, total }) => (
            <>
              <div className="accounts-heading">
                <span>姓名 / 账号</span>
                <span>角色</span>
                <span>班级</span>
                <span>状态</span>
                <span>操作</span>
              </div>
              {items.map((u) => (
                <div key={u.id} className="account">
                  <div>
                    <b>{u.name}</b>
                    <small>{u.username}</small>
                  </div>
                  <span>{labels[u.role]}</span>
                  <span>
                    {u.class_id ? u.class_name + " · " + u.class_code : "—"}
                  </span>
                  <span
                    className={
                      u.is_active
                        ? u.must_change_password
                          ? "text-amber-800"
                          : "text-emerald-700"
                        : "text-slate-500"
                    }
                  >
                    {!u.is_active
                      ? "已停用"
                      : u.must_change_password
                        ? "待改密"
                        : "正常"}
                  </span>
                  {u.role === "admin" ? (
                    <span>受保护</span>
                  ) : (
                    <div className="row">
                      <button
                        className="link"
                        onClick={() => setEdit({ mode: "修改姓名", user: u })}
                      >
                        改名
                      </button>
                      <button
                        className="link"
                        onClick={() => setEdit({ mode: "重置密码", user: u })}
                      >
                        重置密码
                      </button>
                      <button
                        className="link"
                        onClick={() =>
                          setEdit({
                            mode: u.is_active ? "停用账号" : "启用账号",
                            user: u,
                          })
                        }
                      >
                        {u.is_active ? "停用" : "启用"}
                      </button>
                    </div>
                  )}
                </div>
              ))}
              {!items.length && <p>没有符合条件的账号</p>}
              <div className="row justify-between mt-5">
                <span>共 {total} 个账号</span>
                <div className="row">
                  <button
                    className="link"
                    disabled={page === 1}
                    onClick={() => setPage(page - 1)}
                  >
                    上一页
                  </button>
                  <span>
                    {page} / {Math.max(1, Math.ceil(total / size))}
                  </span>
                  <button
                    className="link"
                    disabled={page * size >= total}
                    onClick={() => setPage(page + 1)}
                  >
                    下一页
                  </button>
                </div>
              </div>
            </>
          )}
        </Load>
      </section>
      {edit && (
        <Editor
          edit={edit}
          close={(message) => {
            setEdit(undefined);
            setNotice(message ?? "");
          }}
        />
      )}
    </>
  );
}
