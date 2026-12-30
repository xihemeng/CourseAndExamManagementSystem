import axios from "axios";
import { QueryClient, useMutation } from "@tanstack/react-query";
import type { components } from "./schema";
export type S = components["schemas"];
export const cache = new QueryClient({
  defaultOptions: { queries: { retry: false } },
});
export const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "/api/v1",
  timeout: 15000,
});
export function logout() {
  sessionStorage.removeItem("token");
  location.replace("/login");
}
api.interceptors.request.use((c) => {
  const token = sessionStorage.getItem("token");
  if (token) c.headers.Authorization = "Bearer " + token;
  return c;
});
api.interceptors.response.use(
  (r) => r,
  async (e) => {
    const code = e.response?.status;
    if (code === 401 && location.pathname != "/login") logout();
    // A revoked citation is a GET conflict. Do not await/refetch that same request.
    if (code === 409 && e.config?.method !== "get")
      await cache.invalidateQueries();
    throw e;
  },
);
export function message(e: unknown) {
  if (!axios.isAxiosError(e))
    return e instanceof Error ? e.message : "操作失败";
  const detail = e.response?.data?.detail;
  return (
    (e.response?.status === 403 ? "无权限 · " : "") +
    (typeof detail === "string"
      ? detail
      : Array.isArray(detail)
        ? detail.map((d) => d.msg).join("，")
        : "请求失败，请检查网络后重试")
  );
}
export function useAction<T>(fn: (arg: T) => Promise<unknown>) {
  return useMutation({
    mutationFn: fn,
    onSuccess: () => cache.invalidateQueries(),
  });
}
