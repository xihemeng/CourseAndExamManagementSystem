import { useState, useRef, useEffect } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import {
  BookOpenText,
  MessagesSquare,
  Plus,
  Send,
  Square,
  Trash2,
} from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { api, cache, message, type S } from "./api/client";
import { ask } from "./api/qa";
import { date, ErrorText } from "./ui";
import RagCourse from "./RagCourse";

type Turn = S["Answer"];
const statuses: Record<string, string> = {
  expired: "资料已更新",
  sources_only: "资料摘录",
  answered: "课程讲解",
  insufficient_evidence: "证据不足",
  pending: "等待回答",
  streaming: "生成中",
  cancelled: "已停止",
  failed: "回答未完成",
};

function Source({ turn, source }: { turn: number; source: S["Citation"] }) {
  const [open, toggle] = useState(false);
  const excerpt = useRef<HTMLParagraphElement>(null);
  const query = useQuery({
    queryKey: ["qa-source", turn, source.slot],
    gcTime: 0,
    enabled: open,
    queryFn: async ({ signal }) =>
      (
        await api.get<S["Citation"]>(
          "/qa/turns/" + turn + "/sources/" + source.slot,
          { signal },
        )
      ).data,
  });
  useEffect(() => {
    if (open && !query.isFetching)
      excerpt.current?.scrollIntoView({ block: "nearest" });
  }, [open, query.isFetching]);
  useEffect(() => {
    if (query.isError) void cache.invalidateQueries({ queryKey: ["turns"] });
  }, [query.isError]);
  return (
    <div className="rag-source">
      <button
        className="link row"
        aria-expanded={open}
        onClick={() => toggle(!open)}
      >
        <BookOpenText size={17} />[{source.slot}] {source.title} · v
        {source.version} · {source.locator}
      </button>
      {open &&
        (query.isFetching ? (
          <small>核对来源中…</small>
        ) : query.error ? (
          <ErrorText error={query.error} />
        ) : (
          <p ref={excerpt}>{query.data?.excerpt}</p>
        ))}
    </div>
  );
}

function Discussion({
  course,
  chat,
  user,
  complete,
  mode,
}: {
  course: number;
  chat?: number;
  user: number;
  complete: (id?: number) => void;
  mode: string;
}) {
  const key = ["turns", user, course, chat];
  const turns = useQuery({
    queryKey: key,
    enabled: !!chat,
    gcTime: 0,
    queryFn: async ({ signal }) =>
      (
        await api.get<Turn[]>("/qa/conversations/" + chat + "/turns", {
          signal,
        })
      ).data,
    refetchInterval: (q) =>
      q.state.data?.some((t) => ["pending", "streaming"].includes(t.status))
        ? 1800
        : 30000,
  });
  const [input, write] = useState("");
  const [question, setQuestion] = useState("");
  const [partial, append] = useState("");
  const [notice, notify] = useState("");
  const [busy, setBusy] = useState(false);
  const controller = useRef<AbortController | null>(null);
  const end = useRef<HTMLDivElement>(null);
  useEffect(
    () => () => {
      controller.current?.abort();
      controller.current = null;
    },
    [],
  );
  useEffect(() => {
    if (question || partial || turns.data?.length)
      end.current?.scrollIntoView({ block: "nearest" });
  }, [question, partial, turns.data?.length]);
  async function send() {
    const text = input.trim();
    if (!text || controller.current) return;
    const request = new AbortController();
    controller.current = request;
    setBusy(true);
    setQuestion(text);
    append("");
    write("");
    notify("");
    const requestId = crypto.randomUUID();
    try {
      const answer = await ask(
        {
          course_id: course,
          conversation_id: chat,
          question: text,
          client_request_id: requestId,
          stream: true,
        },
        request.signal,
        (delta) => {
          if (!request.signal.aborted) append((s) => s + delta);
        },
      );
      if (request.signal.aborted) return;
      if (chat)
        cache.setQueryData<Turn[]>(key, (old) => [
          ...(old ?? []).filter((t) => t.request_id !== requestId),
          answer,
        ]);
      complete(answer.conversation_id);
    } catch (error) {
      if (!controller.current) return;
      notify(
        request.signal.aborted
          ? "已停止生成，本轮不会用于追问。"
          : message(error),
      );
      write(text);
      if (chat) void turns.refetch();
      complete();
    } finally {
      controller.current = null;
      setQuestion("");
      append("");
      setBusy(false);
    }
  }
  return (
    <section className="rag-chat">
      <div className="row justify-between">
        <h2 className="row">
          <MessagesSquare size={21} />
          课程助教
        </h2>
        <span className="rag-label">
          {mode === "mock"
            ? "本地演示"
            : mode === "off"
              ? "仅查资料"
              : "依据讲义作答"}
        </span>
      </div>
      <div className="rag-messages">
        <ErrorText error={turns.error} />
        {chat && turns.isPending ? (
          <p>正在核对会话权限…</p>
        ) : (
          !turns.data?.length &&
          !question &&
          !turns.error && (
            <div className="rag-welcome">
              <BookOpenText size={36} />
              <h2>这节课哪里没听懂？</h2>
              <p>
                说说你正在学的概念，或描述遇到的现象。
                <br />
                回答会附上课程讲义中的相关段落，方便你核对。
              </p>
            </div>
          )
        )}
        {!turns.error &&
          turns.data?.map((t) => (
            <article key={t.turn_id}>
              {t.question && <p className="rag-bubble">{t.question}</p>}
              <small>{statuses[t.status] ?? t.status}</small>
              <p>{t.answer}</p>
              {t.citations.map((c) => (
                <Source key={c.slot} source={c} turn={t.turn_id} />
              ))}
              {["failed", "cancelled"].includes(t.status) && (
                <button className="link" onClick={() => write(t.question)}>
                  重新编辑
                </button>
              )}
            </article>
          ))}
        {question && (
          <article>
            <p className="rag-bubble">{question}</p>
            <p aria-live="polite">{partial || "正在查阅本课讲义…"}</p>
          </article>
        )}
        <div ref={end} />
      </div>
      {notice && <p role="status">{notice}</p>}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void send();
        }}
      >
        <textarea
          placeholder="输入课程问题，也可以接着追问…"
          aria-label="课程问题"
          value={input}
          onChange={(e) => write(e.target.value)}
          maxLength={400}
          disabled={busy}
          onKeyDown={(e) => {
            if (e.key === "Enter" && e.ctrlKey) void send();
          }}
        />
        <div className="row justify-between">
          <small>请勿粘贴试卷或个人信息 · {input.length}/400</small>
          {busy ? (
            <button
              key="stop"
              type="button"
              className="row"
              onClick={() => controller.current?.abort()}
            >
              <Square size={16} />
              停止生成
            </button>
          ) : (
            <button
              key="send"
              className="row"
              disabled={
                !input.trim() || !!turns.error || (!!chat && turns.isPending)
              }
            >
              <Send size={16} />
              发送问题
            </button>
          )}
        </div>
      </form>
    </section>
  );
}

function Conversations({
  course,
  user,
  mode,
}: {
  course: number;
  user: number;
  mode: string;
}) {
  const [params, setParams] = useSearchParams();
  const url = "/courses/" + course + "/qa/conversations";
  const key = ["chats", user, course];
  const chats = useQuery({
    queryKey: key,
    queryFn: async ({ signal }) =>
      (await api.get<S["ConversationInfo"][]>(url, { signal })).data,
    gcTime: 0,
  });
  const list = chats.data ?? [];
  const selected =
    list.find((c) => String(c.id) === params.get("chat")) ?? list[0];
  function choose(id: number) {
    setParams({ course: String(course), chat: String(id) }, { replace: true });
  }
  const action = useMutation({
    mutationFn: async (id?: number) => {
      if (id) {
        await api.delete("/qa/conversations/" + id);
        cache.setQueryData(
          key,
          list.filter((c) => c.id !== id),
        );
      } else {
        const chat = (await api.post<S["ConversationInfo"]>(url)).data;
        cache.setQueryData(key, [chat, ...list]);
        choose(chat.id);
      }
    },
  });
  if (chats.isPending) return <p>加载会话中…</p>;
  if (chats.error) return <ErrorText error={chats.error} />;
  return (
    <div className="rag-grid">
      <section className="rag-chats">
        <button
          className="row w-full justify-center"
          disabled={action.isPending}
          onClick={() => action.mutate(undefined)}
        >
          <Plus size={18} />
          新建会话
        </button>
        <ErrorText error={action.error} />
        <h3>历史会话</h3>
        {!list.length && <p>提问后会自动保存。</p>}
        <div className="rag-chat-list">
          {list.map((c, i) => (
            <div className="flex items-center gap-2" key={c.id}>
              <button
                className="rag-choice grow"
                aria-pressed={selected?.id === c.id}
                onClick={() => choose(c.id)}
              >
                会话 {list.length - i}
                <small>{date(c.created_at)}</small>
              </button>
              <button
                className="link danger"
                aria-label={"删除会话 " + (list.length - i)}
                onClick={() =>
                  confirm("删除这次会话和回答？") && action.mutate(c.id)
                }
              >
                <Trash2 size={17} />
              </button>
            </div>
          ))}
        </div>
      </section>
      <Discussion
        key={selected?.id ?? "new"}
        course={course}
        chat={selected?.id}
        user={user}
        mode={mode}
        complete={(id) => {
          if (!selected) {
            void chats.refetch().then(() => {
              if (id) choose(id);
            });
          }
        }}
      />
    </div>
  );
}

export default function QA({ user, mode }: { user: number; mode: string }) {
  return (
    <RagCourse>
      {(course) => <Conversations course={course.id} user={user} mode={mode} />}
    </RagCourse>
  );
}
