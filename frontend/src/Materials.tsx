import { useState, useRef } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { BookOpenText, FilePlus2, Search } from "lucide-react";
import { api, type S } from "./api/client";
import { Select, ErrorText, Load, type Course } from "./ui";
import RagCourse from "./RagCourse";

type Version = S["VersionInfo"];
const stages: Record<string, string> = {
  queued: "等待解析",
  processing: "正在解析",
  chunked: "待审阅",
  indexing: "正在建索引",
  ready: "待发布",
  failed: "处理失败",
};
function state(v: Version) {
  if (v.visibility === "published") return "已发布";
  if (v.visibility === "retired") return "已撤回";
  if (v.review_status === "quarantined") return "已隔离";
  if (v.stage === "chunked" && v.review_status === "approved")
    return "等待索引";
  return stages[v.stage];
}

function Preview({ url, total }: { url: string; total: number }) {
  const [offset, page] = useState(0);
  const [chunk, show] = useState<S["ChunkInfo"]>();
  const mark = useRef<HTMLElement>(null);
  const original = useQuery({
    queryKey: [url, "text"],
    queryFn: async () =>
      Array.from((await api.get<string>(url + "/text")).data),
    gcTime: 0,
  });
  return (
    <div className="rag-preview">
      <div>
        <h3>规范化原文</h3>
        <ErrorText error={original.error} />
        {original.data && (
          <pre>
            {chunk ? (
              <>
                {original.data.slice(0, chunk.start_char).join("")}
                <mark ref={mark}>{chunk.content}</mark>
                {original.data.slice(chunk.end_char).join("")}
              </>
            ) : (
              original.data.join("")
            )}
          </pre>
        )}
      </div>
      <div>
        <h3>检索分块 · {total}</h3>
        <div className="rag-chunks">
          <Load<S["ChunkInfo"][]> url={url + "/chunks?offset=" + offset}>
            {(rows) =>
              rows.map((c) => (
                <button
                  key={c.chunk_index}
                  type="button"
                  aria-pressed={chunk?.chunk_index === c.chunk_index}
                  className="rag-choice"
                  onClick={() => {
                    show(c);
                    requestAnimationFrame(() =>
                      mark.current?.scrollIntoView({ block: "nearest" }),
                    );
                  }}
                >
                  <small>
                    {c.locator} · {c.token_count} tokens
                  </small>
                  {c.content}
                </button>
              ))
            }
          </Load>
        </div>
        {total > 50 && (
          <div className="row">
            <button
              className="link"
              disabled={!offset}
              onClick={() => page(offset - 50)}
            >
              上一页
            </button>
            <button
              className="link"
              disabled={offset + 50 >= total}
              onClick={() => page(offset + 50)}
            >
              下一页
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

function SearchPanel({
  course,
  base,
  version,
}: {
  course: Course;
  base: string;
  version?: Version;
}) {
  const [group, setGroup] = useState(String(version?.target_class_id ?? ""));
  const search = useMutation({
    mutationFn: async (f: FormData) =>
      (
        await api.post<S["SearchResult"]>(
          base + "/search",
          {
            question: f.get("question"),
            class_id: group ? Number(group) : null,
            version_id: version?.id,
          },
          { timeout: 150000 },
        )
      ).data,
  });
  return (
    <section>
      <h2 className="row">
        <Search size={21} />
        {version
          ? "草稿试问 · " + version.title + " v" + version.version_no
          : "已发布资料试问"}
      </h2>
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault();
          search.mutate(new FormData(e.currentTarget));
        }}
      >
        <Select
          label="模拟班级"
          options={course.classes}
          all="仅全课资料"
          value={group}
          change={(v) => {
            setGroup(v);
            search.reset();
          }}
        />
        <label className="grow">
          <input
            required
            maxLength={400}
            aria-label="试问内容"
            name="question"
            placeholder="输入一个学生可能提出的问题"
          />
        </label>
        <button disabled={search.isPending}>本地试问</button>
      </form>
      <ErrorText error={search.error} />
      {search.data && (
        <>
          <p>分词 · {search.data.terms.join(" / ") || "无有效词项"}</p>
          {search.data.warning && <p>{search.data.warning}</p>}
          {!search.data.hits.length && <p>当前范围暂无命中。</p>}
          {search.data.hits.map((h) => (
            <details key={h.chunk_id} open={h.selected}>
              <summary>
                {h.title} v{h.version} · {h.locator} · {h.reason}
              </summary>
              <small>
                语义 #{h.semantic_rank ?? "–"} (
                {h.similarity?.toFixed(3) ?? "–"})　关键词 #
                {h.keyword_rank ?? "–"} ({h.keyword_score?.toFixed(3) ?? "–"}
                )　RRF {h.rrf.toFixed(5)}　重排 {h.logit?.toFixed(3) ?? "–"}
              </small>
              <p>{h.content}</p>
            </details>
          ))}
        </>
      )}
    </section>
  );
}

function Library({ course }: { course: Course }) {
  const base = "/courses/" + course.id + "/materials";
  const list = useQuery({
    queryKey: [base],
    queryFn: async () => (await api.get<Version[]>(base)).data,
    gcTime: 0,
    refetchInterval: (q) =>
      q.state.data?.some(
        (v) =>
          ["queued", "processing", "indexing"].includes(v.stage) ||
          (v.stage === "chunked" && v.review_status === "approved"),
      )
        ? 1100
        : false,
  });
  const [chosen, pick] = useState<number>();
  const [upload, open] = useState<Version | null>();
  const [trial, tryDraft] = useState(false);
  const [group, setGroup] = useState("");
  const [uploadId, resetId] = useState(() => crypto.randomUUID());
  const v = list.data?.find((x) => x.id === chosen) ?? list.data?.[0];
  const url = base + "/versions/" + v?.id;
  const action = useMutation({
    mutationFn: async ({ op, data }: { op: string; data?: FormData }) => {
      if (op === "upload" && data) {
        data.set("upload_request_id", uploadId);
        const result = await api.post<S["Uploaded"]>(
          base + (upload ? "/" + upload.document_id + "/versions" : ""),
          data,
          { timeout: 90000 },
        );
        open(undefined);
        pick(result.data.version_id);
      } else if (op === "review") {
        await api.post(url + "/review", {
          confirmed: true,
          target_class_id: group ? Number(group) : null,
          allow_external: data?.has("external"),
        });
      } else if (op === "archive") {
        await api.delete(base + "/" + v?.document_id);
        pick(undefined);
      } else if (op === "external") await api.patch(url + "/external");
      else await api.post(url + "/" + op);
      tryDraft(false);
      setGroup("");
      await list.refetch();
    },
  });
  function choose(id: number) {
    pick(id);
    tryDraft(false);
    setGroup("");
    action.reset();
    open(undefined);
  }
  function start(row: Version | null) {
    resetId(crypto.randomUUID());
    open(row);
    action.reset();
  }
  return (
    <>
      <div className="row justify-between mb-4">
        <p>学生仅能检索已发布且面向自己班级的讲义。</p>
        <button className="row" onClick={() => start(null)}>
          <FilePlus2 size={18} />
          上传资料
        </button>
      </div>
      {upload !== undefined && (
        <section>
          <h2>{upload ? "上传新版 · " + upload.title : "上传教学资料"}</h2>
          <form
            key={upload?.id ?? "new"}
            onSubmit={(e) => {
              e.preventDefault();
              action.mutate({
                op: "upload",
                data: new FormData(e.currentTarget),
              });
            }}
            onChange={() => resetId(crypto.randomUUID())}
          >
            <label>
              资料标题
              <input
                name="title"
                defaultValue={upload?.title}
                required
                maxLength={200}
              />
            </label>
            <label>
              选择讲义
              <input
                name="file"
                type="file"
                required
                accept=".txt,.md,.pdf,.docx,.pptx"
              />
            </label>
            <small>
              支持 UTF-8 文本、Markdown、文字版 PDF、DOCX 和 PPTX，最大 20
              MiB。请勿上传试卷、答案或学生信息。
            </small>
            <div className="row">
              <button disabled={action.isPending}>确认上传</button>
              <button
                type="button"
                className="link"
                onClick={() => open(undefined)}
              >
                取消
              </button>
            </div>
          </form>
        </section>
      )}
      <ErrorText error={action.error ?? list.error} />
      {list.isPending ? (
        <p>正在读取资料…</p>
      ) : !v ? (
        <section>还没有资料。先上传一份讲义，核对分块后再发布。</section>
      ) : (
        <div className="rag-grid">
          <section>
            <h2>资料与版本</h2>
            {list.data?.map((row) => (
              <button
                className="rag-choice"
                aria-pressed={v.id === row.id}
                key={row.id}
                onClick={() => choose(row.id)}
              >
                {row.title} · v{row.version_no}
                <small>
                  {state(row)} · {row.indexed_count}/{row.chunk_count} 块
                </small>
              </button>
            ))}
          </section>
          <section key={v.id}>
            <h2 className="row">
              <BookOpenText size={22} />
              {v.title} · v{v.version_no}{" "}
              <span className="rag-label">{state(v)}</span>
            </h2>
            <small>
              {v.file_name} ·{" "}
              {v.review_status === "approved"
                ? (course.classes.find((g) => g.id === v.target_class_id)
                    ?.name ?? "全课")
                : "尚未审阅"}{" "}
              · {v.allow_external ? "许可在线生成" : "仅本地"}
            </small>
            {v.warning && <p>{v.warning}</p>}
            <ErrorText error={v.error_code ? new Error(v.error_code) : null} />
            {v.chunk_count > 0 && <Preview url={url} total={v.chunk_count} />}
            {v.stage === "chunked" && v.review_status === "pending" && (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  action.mutate({
                    op: "review",
                    data: new FormData(e.currentTarget),
                  });
                }}
              >
                <label>
                  可见范围　
                  <Select
                    label="可见范围"
                    options={course.classes}
                    value={group}
                    change={setGroup}
                    all="全课"
                  />
                </label>
                <label>
                  <input name="external" type="checkbox" />
                  允许将选中摘录用于在线生成
                </label>
                <label>
                  <input required type="checkbox" />
                  已核对原文与分块，仅含可向所选学生公开的教学资料
                </label>
                <button disabled={action.isPending}>审阅通过并建立索引</button>
              </form>
            )}
            <footer className="row">
              {v.stage === "failed" && v.review_status !== "quarantined" && (
                <button
                  disabled={action.isPending}
                  onClick={() => action.mutate({ op: "retry" })}
                >
                  重试
                </button>
              )}
              {v.stage === "ready" && v.visibility === "draft" && (
                <>
                  <button
                    disabled={action.isPending}
                    onClick={() =>
                      confirm(
                        "确认发布？同一讲义的旧版会撤回，本课历史回答会失效。",
                      ) && action.mutate({ op: "publish" })
                    }
                  >
                    发布
                  </button>
                  <button className="link" onClick={() => tryDraft(!trial)}>
                    {trial ? "返回已发布资料试问" : "试问草稿"}
                  </button>
                </>
              )}
              {v.visibility === "published" && (
                <button
                  className="link danger"
                  disabled={action.isPending}
                  onClick={() =>
                    confirm("确认撤回此版本？") &&
                    action.mutate({ op: "withdraw" })
                  }
                >
                  撤回发布
                </button>
              )}
              {v.allow_external && v.visibility !== "retired" && (
                <button
                  className="link"
                  onClick={() =>
                    confirm("确认收回在线生成许可？") &&
                    action.mutate({ op: "external" })
                  }
                >
                  收回外发许可
                </button>
              )}
              <button className="link" onClick={() => start(v)}>
                上传新版
              </button>
              <button
                className="link danger"
                onClick={() =>
                  confirm("归档此讲义的全部版本？") &&
                  action.mutate({ op: "archive" })
                }
              >
                归档
              </button>
            </footer>
          </section>
        </div>
      )}
      <SearchPanel
        key={
          (trial ? v?.id : "published") +
          ":" +
          (list.data ?? []).map((x) => x.id + x.visibility).join()
        }
        base={base}
        course={course}
        version={trial ? v : undefined}
      />
    </>
  );
}

export default function Materials() {
  return (
    <RagCourse teacher>{(course) => <Library course={course} />}</RagCourse>
  );
}
