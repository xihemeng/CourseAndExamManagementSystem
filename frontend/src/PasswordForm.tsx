import { useMutation } from "@tanstack/react-query";
import { api } from "./api/client";
import { ErrorText } from "./ui";

export function PasswordFields({ label }: { label: string }) {
  return (
    <>
      <label>
        {label}
        <input
          type="password"
          name="new_password"
          autoComplete="new-password"
          required
          minLength={8}
        />
        <small>
          至少 8 个字符，最多 72 个 UTF-8 字节，不能与账号或当前密码相同。
        </small>
      </label>
      <label>
        确认{label}
        <input
          type="password"
          name="confirmation"
          autoComplete="new-password"
          required
          minLength={8}
        />
      </label>
    </>
  );
}

export function confirmedPassword(form: FormData) {
  const value = String(form.get("new_password"));
  if (value !== form.get("confirmation"))
    throw new Error("两次输入的密码不一致");
  return value;
}

export function PasswordForm({ username }: { username: string }) {
  const save = useMutation({
    gcTime: 0,
    mutationFn: async (form: FormData) => {
      await api.post("/auth/password", {
        current_password: form.get("current_password"),
        new_password: confirmedPassword(form),
      });
      sessionStorage.removeItem("token");
      location.replace("/login?changed");
    },
  });
  return (
    <form
      className="max-w-md"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate(new FormData(event.currentTarget));
      }}
    >
      <input hidden readOnly autoComplete="username" value={username} />
      <label>
        当前密码
        <input
          type="password"
          required
          name="current_password"
          autoComplete="current-password"
        />
      </label>
      <PasswordFields label="新密码" />
      <ErrorText error={save.error} />
      <button disabled={save.isPending}>保存密码并重新登录</button>
    </form>
  );
}
