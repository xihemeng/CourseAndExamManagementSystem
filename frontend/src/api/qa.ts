import { api, logout, type S } from "./client";

export async function ask(
  input: S["Ask"],
  signal: AbortSignal,
  append: (delta: string) => void,
): Promise<S["Answer"]> {
  const response = await fetch(api.getUri({ url: "/qa/ask" }), {
    method: "POST",
    signal: AbortSignal.any([signal, AbortSignal.timeout(180000)]),
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      Authorization: "Bearer " + sessionStorage.getItem("token"),
    },
    body: JSON.stringify({ ...input, stream: true }),
  });
  if (response.status === 401) logout();
  if (!response.ok)
    throw new Error((await response.json()).detail || "提问失败");
  if (!response.body) throw new Error("没有收到回答");
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "",
    next = 1;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) throw new Error("连接已中断，请从历史会话核对回答。");
      buffer = (buffer + value).replaceAll("\r\n", "\n");
      let end;
      while ((end = buffer.indexOf("\n\n")) >= 0) {
        const lines = buffer.slice(0, end).split("\n");
        buffer = buffer.slice(end + 2);
        const event = lines
          .find((line) => line.startsWith("event:"))
          ?.slice(6)
          .trim();
        const data = lines
          .filter((line) => line.startsWith("data:"))
          .map((line) => line.slice(5))
          .join("\n");
        if (!data) continue;
        const entry = JSON.parse(data);
        if (event === "error") throw new Error(entry.message);
        if (event === "delta") {
          if (entry.seq !== next++)
            throw new Error("回答不完整，请核对历史记录。");
          append(entry.text);
        }
        if (event === "done") {
          if (entry.request_id !== input.client_request_id)
            throw new Error("回答与请求不匹配");
          return entry;
        }
      }
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
}
