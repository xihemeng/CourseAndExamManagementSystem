import { useQuery } from "@tanstack/react-query";
import axios from "axios";
import type { ReactNode } from "react";
import { api, message, type S } from "./api/client";
export type Course = S["CourseInfo"];
export type Task = S["AssignmentDetail"];
export const labels: Record<string, string> = {
  student: "学生",
  admin: "管理员",
  teacher: "教师",
  homework: "作业",
  test: "测试",
  scheduled: "未开始",
  closed: "已结束",
  active: "进行中",
  draft: "草稿",
  missing: "未交",
  submitted: "待批改",
  graded: "已批改",
  not_required: "无需提交",
};
export const date = (s: string) =>
  new Date(s).toLocaleString("zh-CN", { hour12: false });
export function ErrorText({ error }: { error: unknown }) {
  return error ? <p role="alert">{message(error)}</p> : null;
}
export function Load<T>({
  url,
  children,
  interval = false,
}: {
  url: string;
  children: (value: T) => ReactNode;
  interval?: number | false;
}) {
  const q = useQuery({
    queryKey: [url],
    queryFn: async () => (await api.get<T>(url)).data,
    refetchInterval: interval,
  });
  const failure = q.isError && (
    <section>
      <ErrorText error={q.error} />
      <button type="button" disabled={q.isFetching} onClick={() => q.refetch()}>
        重新加载
      </button>
    </section>
  );
  if (q.isPending) return <p>加载中…</p>;
  // Keep mounted forms intact on transient background refresh failures.
  const status = axios.isAxiosError(q.error)
    ? q.error.response?.status
    : undefined;
  if (q.data === undefined || (status && status < 500)) return failure;
  return (
    <>
      {failure}
      {children(q.data)}
    </>
  );
}
export function Table({
  headers,
  rows,
}: {
  headers: string;
  rows: ReactNode[][];
}) {
  return rows.length ? (
    <div className="overflow-auto">
      <table>
        <thead>
          <tr>
            {headers.split(" ").map((h) => (
              <th key={h}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((v, j) => (
                <td key={j}>{v ?? "暂无数据"}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  ) : (
    <p>暂无数据</p>
  );
}
export function Select({
  label,
  value,
  options,
  change,
  all,
}: {
  label: string;
  value: string | number;
  options: { id: number | string; name: string }[];
  change: (s: string) => void;
  all?: string;
}) {
  return (
    <select
      aria-label={label}
      value={value}
      onChange={(e) => change(e.target.value)}
    >
      {all && <option value="">{all}</option>}
      {options.map((o) => (
        <option key={o.id} value={o.id}>
          {o.name}
        </option>
      ))}
    </select>
  );
}
