import { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import axios from "axios";
import { api, cache, useAction, type S } from "./api/client";
import { ErrorText, Load, Table, date, labels, type Task } from "./ui";
import Scope from "./Scope";
type Paper = S["SubmissionInfo"];
function Download({ paper: p }: { paper: Paper }) {
  const download = useMutation({
    mutationFn: async () => {
      const r = await api.get("/submissions/" + p.id + "/attachment", {
        responseType: "blob",
      });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(r.data);
      a.download = p.file_name || "submission-" + p.id + ".bin";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 30000);
    },
  });
  return p.has_attachment ? (
    <>
      <button
        type="button"
        className="link"
        disabled={download.isPending}
        onClick={() => download.mutate()}
      >
        下载附件
      </button>
      {p.file_name && <small>{p.file_name}</small>}
      <ErrorText error={download.error} />
    </>
  ) : null;
}
function Answers({
  answers,
  mark = false,
}: {
  answers: Paper["answers"];
  mark?: boolean;
}) {
  return answers.map((a) => (
    <fieldset key={a.question_id}>
      <b>
        {a.position}. {a.content}（{a.max_score} 分）
      </b>
      <p>{a.answer_text.trim() ? a.answer_text : "未作答"}</p>
      {a.score != null && (
        <p>
          得分 {a.score} · {a.is_correct ? "正确" : "未全对"}
        </p>
      )}
      {mark && (
        <label>
          评分
          <input
            name={String(a.question_id)}
            type="number"
            min="0"
            step=".01"
            max={a.answer_text.trim() ? a.max_score : 0}
            required
            defaultValue={a.score ?? (a.answer_text.trim() ? "" : 0)}
          />
        </label>
      )}
    </fieldset>
  ));
}
export function Grades() {
  return (
    <>
      <h1>我的成绩</h1>
      <Load<S["StudentGrade"][]> url="/students/me/grades">
        {(gs) =>
          gs.length ? (
            gs.map((g) => (
              <section key={g.assignment_id}>
                <details>
                  <summary>
                    {g.title} · {labels[g.type]}　{g.total_score} /{" "}
                    {g.max_score}
                  </summary>
                  <Answers answers={g.answers} />
                </details>
              </section>
            ))
          ) : (
            <p>暂无数据，仅显示已公布成绩</p>
          )
        }
      </Load>
    </>
  );
}
export function Work({ task: t }: { task: Task }) {
  const url = "/assignments/" + t.id + "/submissions",
    test = t.type === "test";
  const [now, set] = useState(Date.now);
  useEffect(() => {
    if (t.status !== "active") return;
    const timer = setInterval(() => set(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [t.status]);
  const seconds = Math.ceil((Date.parse(t.effective_ends_at) - now) / 1000);
  const hasPaper =
    t.submission_status === "submitted" || t.submission_status === "graded";
  const key = [url + "/me", t.grades_published_at];
  const mine = useQuery({
    queryKey: key,
    enabled: hasPaper,
    queryFn: async () => {
      try {
        return (await api.get<Paper>(url + "/me")).data;
      } catch (e) {
        if (axios.isAxiosError(e) && e.response?.status === 404) return null;
        throw e;
      }
    },
  });
  const submit = useAction(async (f: FormData) => {
    const answers = t.questions.map((q) => ({
      question_id: q.id,
      answer_text: String(f.get(String(q.id)) ?? ""),
    }));
    const blanks = answers.filter((a) => !a.answer_text.trim()).length;
    if (
      !confirm(
        (blanks ? "还有 " + blanks + " 道空题。" : "") +
          (test ? "确认交卷？提交后不能修改。" : "确认提交作业？"),
      )
    )
      return;
    const data = new FormData();
    data.set("answers", JSON.stringify(answers));
    data.set("confirmed", String(test));
    const file = f.get("file");
    if (file instanceof File && file.name) data.set("file", file);
    try {
      const { data: receipt } = await api.post<Paper>(url, data);
      cache.setQueryData(key, receipt);
    } catch (e) {
      if (axios.isAxiosError(e) && (!e.response || e.response.status === 409)) {
        const check = await mine.refetch();
        if (e.response) throw e;
        if (check.isError) throw new Error("提交状态未知，请先重新查询");
        if (test && check.data) return;
        throw new Error("请求超时或中断，请核对回执后重试");
      }
      throw e;
    }
  });
  const retry = mine.isError && (
    <>
      <ErrorText error={mine.error} />
      <button
        disabled={mine.isFetching}
        onClick={() => {
          submit.reset();
          void mine.refetch();
        }}
      >
        重新查询提交状态
      </button>
    </>
  );
  if (hasPaper && mine.isPending) return <p>查询提交状态…</p>;
  const p = mine.data,
    open = t.status === "active" && seconds > 0 && !(test && (p || hasPaper));
  return (
    <>
      <ErrorText error={submit.error} />
      {retry}
      {p && (
        <section>
          <h2>{test ? "交卷成功，答卷已锁定" : "作业提交回执"}</h2>
          <p>
            提交时间 {date(p.submitted_at)}{" "}
            {p.total_score != null && " · 总分 " + p.total_score}
          </p>
          <Download paper={p} />
          <Answers answers={p.answers} />
        </section>
      )}
      {open ? (
        <section>
          <form
            key={p?.submitted_at}
            onSubmit={(e) => {
              e.preventDefault();
              submit.mutate(new FormData(e.currentTarget));
            }}
          >
            {test && (
              <b className="sticky top-0 bg-white py-3">
                剩余 {Math.floor(seconds / 60)} 分 {seconds % 60} 秒
              </b>
            )}
            {t.questions.map((q) => (
              <label key={q.id}>
                {q.position}. {q.content}（{q.max_score} 分）
                <textarea
                  name={String(q.id)}
                  defaultValue={
                    p?.answers.find((a) => a.question_id === q.id)?.answer_text
                  }
                />
              </label>
            ))}
            {!test && (
              <label>
                可选附件{p?.has_attachment && "（重交时不选文件将移除原附件）"}
                <input type="file" name="file" />
              </label>
            )}
            <button
              disabled={submit.isPending || mine.isFetching || mine.isError}
            >
              {test ? "确认交卷" : p ? "更新作业" : "提交作业"}
            </button>
          </form>
        </section>
      ) : (
        !p &&
        !hasPaper && (
          <section>
            已截止，无法提交
            {t.questions.map((q) => (
              <p key={q.id}>
                {q.position}. {q.content}
              </p>
            ))}
          </section>
        )
      )}
    </>
  );
}
function Mark({ paper: p, editable }: { paper: Paper; editable: boolean }) {
  const save = useAction(async (f: FormData) =>
    api.post(
      "/submissions/" + p.id + "/grade",
      p.answers.map((a) => ({
        question_id: a.question_id,
        score: Number(f.get(String(a.question_id))),
      })),
    ),
  );
  return (
    <section>
      <h2>答卷 · 总分 {p.total_score ?? "待批改"}</h2>
      <Download paper={p} />
      <form
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(new FormData(e.currentTarget));
        }}
      >
        <Answers answers={p.answers} mark={editable} />
        <ErrorText error={save.error} />
        {editable && <button disabled={save.isPending}>提交评分</button>}
      </form>
    </section>
  );
}
function Roster({
  task: t,
  group,
}: {
  task: S["AssignmentInfo"];
  group: number;
}) {
  const [paper, set] = useState<number>();
  const url = "/assignments/" + t.id;
  const publish = useAction(async () => {
    if (confirm("确认统一公布并锁定所有班级成绩？"))
      await api.post(url + "/publish-grades");
  });
  const editable = t.status === "closed" && !t.grades_published_at;
  return (
    <Load<S["GradeEntry"][]> url={url + "/grades"}>
      {(rows) => {
        const pending = rows.filter((r) => r.status === "submitted").length;
        return (
          <>
            <section>
              <div className="row">
                全任务待批改 {pending} 份
                {editable ? (
                  <button
                    disabled={
                      publish.isPending ||
                      !!pending ||
                      !rows.some((r) => r.status === "graded")
                    }
                    onClick={() => publish.mutate()}
                  >
                    公布成绩
                  </button>
                ) : t.grades_published_at ? (
                  "成绩已公布"
                ) : (
                  "结束后可批改"
                )}
              </div>
              <ErrorText error={publish.error} />
              <Table
                headers="账号 姓名 状态 总分 答卷"
                rows={rows
                  .filter((r) => !group || r.class_id === group)
                  .map((r) => [
                    r.username,
                    r.name,
                    labels[r.status],
                    r.total_score,
                    r.submission_id ? (
                      <button
                        className="link"
                        onClick={() => set(r.submission_id!)}
                      >
                        查看答卷
                      </button>
                    ) : (
                      "—"
                    ),
                  ])}
              />
            </section>
            {paper && (
              <Load<Paper> key={paper} url={"/submissions/" + paper}>
                {(p) => <Mark paper={p} editable={editable} />}
              </Load>
            )}
          </>
        );
      }}
    </Load>
  );
}
export function Review() {
  return (
    <>
      <h1>批改与成绩</h1>
      <Scope all>
        {(_, task, group) => <Roster task={task!} group={group} />}
      </Scope>
    </>
  );
}
