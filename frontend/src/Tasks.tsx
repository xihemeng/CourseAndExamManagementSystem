import { useState } from "react";
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import { api, useAction, type S } from "./api/client";
import {
  Load,
  Select,
  ErrorText,
  date,
  labels,
  type Course,
  type Task,
} from "./ui";
import { Work } from "./Papers";
const options = (keys: string) =>
  keys.split(" ").map((id) => ({ id, name: labels[id] }));
const types = options("homework test");
export function Tasks({ teacher }: { teacher: boolean }) {
  const [params, set] = useSearchParams(),
    course = params.get("course") || "";
  const [type, kind] = useState(""),
    [status, state] = useState("");
  const query = new URLSearchParams();
  if (course) query.set("course_id", course);
  if (type) query.set("type", type);
  if (status) query.set("status", status);
  return (
    <>
      <h1>作业与测试</h1>
      <Load<Course[]> url="/courses">
        {(courses) => (
          <>
            <div className="row mb-5">
              <Select
                label="课程"
                options={courses.filter((c) => teacher || c.enrolled)}
                value={course}
                change={(course) => set({ course })}
                all="全部课程"
              />
              <Select
                label="类型"
                options={types}
                change={kind}
                value={type}
                all="全部类型"
              />
              <Select
                label="状态"
                options={options(
                  (teacher ? "draft " : "") + "scheduled active closed",
                )}
                change={state}
                value={status}
                all="全部状态"
              />
              {teacher && (
                <Link className="btn" to={"/tasks/new?course=" + course}>
                  新建任务
                </Link>
              )}
            </div>
            <Load<S["AssignmentInfo"][]>
              interval={30000}
              url={"/assignments?" + query}
            >
              {(tasks) =>
                tasks.length ? (
                  tasks.map((t) => (
                    <section key={t.id}>
                      <div className="row justify-between">
                        <Link to={"/tasks/" + t.id}>{t.title}</Link>
                        <b>
                          {labels[t.type]} · {labels[t.status]}
                        </b>
                      </div>
                      <p>
                        {courses.find((c) => c.id === t.course_id)?.name} · 满分{" "}
                        {t.max_score} ·{" "}
                        {t.submission_status &&
                          labels[t.submission_status] + " · "}
                        {t.grades_published_at ? "成绩已公布" : "成绩未公布"}
                      </p>
                      <small>
                        开始 {date(t.starts_at)}　截止{" "}
                        {date(t.effective_ends_at)}
                      </small>
                    </section>
                  ))
                ) : (
                  <p>暂无数据</p>
                )
              }
            </Load>
          </>
        )}
      </Load>
    </>
  );
}
function localTime(time: number) {
  return new Date(time - new Date(time).getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16);
}
function Editor({
  courses,
  task: t,
  done,
}: {
  courses: Course[];
  task?: Task;
  done?: () => void;
}) {
  const [params] = useSearchParams(),
    go = useNavigate();
  const [id, set] = useState(
    t?.course_id || Number(params.get("course")) || courses[0]?.id,
  );
  const [kind, type] = useState(t?.type || "homework");
  const [questions, update] = useState<Array<Partial<S["QuestionInfo"]>>>(
    t?.questions ?? [{}],
  );
  const save = useAction(async (f: FormData) => {
    const data: S["AssignmentCreate"] = {
      course_id: id,
      title: String(f.get("title")),
      type: kind,
      target_class_id: Number(f.get("group")) || null,
      starts_at: new Date(String(f.get("start"))).toISOString(),
      ends_at: new Date(String(f.get("end"))).toISOString(),
      questions: questions.map((_, i) => ({
        position: i + 1,
        content: String(f.get("text" + i)),
        knowledge_point: String(f.get("point" + i)),
        max_score: Number(f.get("score" + i)),
      })),
    };
    const r = t
      ? await api.patch<Task>("/assignments/" + t.id, data)
      : await api.post<Task>("/assignments", data);
    done?.();
    go("/tasks/" + r.data.id, { replace: true });
  });
  if (!courses.length) return <Link to="/courses">请先新建课程</Link>;
  return (
    <section>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(new FormData(e.currentTarget));
        }}
      >
        <div className="row">
          <Select
            label="课程"
            options={courses}
            value={id}
            change={(s) => set(Number(s))}
          />
          <Select
            label="类型"
            options={types}
            value={kind}
            change={(s) => type(s as Task["type"])}
          />
          <select
            name="group"
            aria-label="目标班级"
            key={id}
            defaultValue={id === t?.course_id ? (t.target_class_id ?? "") : ""}
          >
            <option value="">全课</option>
            {courses
              .find((c) => c.id === id)
              ?.classes.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
          </select>
        </div>
        <label>
          任务标题
          <input name="title" required defaultValue={t?.title} />
        </label>
        <div className="row">
          <label>
            开始时间
            <input
              name="start"
              required
              type="datetime-local"
              defaultValue={localTime(
                t ? Date.parse(t.starts_at) : Date.now() - 60000,
              )}
            />
          </label>
          <label>
            截止时间
            <input
              name="end"
              required
              type="datetime-local"
              defaultValue={localTime(
                t ? Date.parse(t.ends_at) : Date.now() + 86400000,
              )}
            />
          </label>
        </div>
        {questions.map((q, i) => (
          <fieldset key={q.id ?? -i}>
            <label>
              第 {i + 1} 题
              <textarea name={"text" + i} required defaultValue={q.content} />
            </label>
            <div className="row">
              <label>
                知识点
                <input
                  name={"point" + i}
                  required
                  defaultValue={q.knowledge_point}
                />
              </label>
              <label>
                分值
                <input
                  name={"score" + i}
                  required
                  type="number"
                  min=".01"
                  step=".01"
                  defaultValue={q.max_score}
                />
              </label>
            </div>
          </fieldset>
        ))}
        <div className="row">
          <button
            className="link"
            type="button"
            onClick={() => update([...questions, {}])}
          >
            添加题目
          </button>
          {!!questions.length && (
            <button
              className="link"
              type="button"
              onClick={() => update(questions.slice(0, -1))}
            >
              移除末题
            </button>
          )}
          <button disabled={save.isPending}>保存草稿</button>
        </div>
        <ErrorText error={save.error} />
      </form>
    </section>
  );
}
function Manage({ task: t }: { task: Task }) {
  const [edit, set] = useState(false);
  const action = useAction(async (op: string) => {
    if (
      confirm(
        op === "publish"
          ? "满分 " + t.max_score + "，确认发布并锁定题目和班级？"
          : "确认提前结束？",
      )
    )
      await api.post("/assignments/" + t.id + "/" + op);
  });
  if (edit && t.status === "draft")
    return (
      <Load<Course[]> url="/courses">
        {(cs) => <Editor done={() => set(false)} task={t} courses={cs} />}
      </Load>
    );
  return (
    <>
      <Load<Course[]> url="/courses">
        {(cs) => {
          const c = cs.find((c) => c.id === t.course_id);
          return (
            <p>
              {c?.name} ·{" "}
              {c?.classes.find((g) => g.id === t.target_class_id)?.name ??
                "全课"}
            </p>
          );
        }}
      </Load>
      <div className="row mb-5">
        {t.status === "draft" ? (
          <>
            <button onClick={() => set(true)}>编辑草稿</button>
            <button
              disabled={action.isPending}
              onClick={() => action.mutate("publish")}
            >
              发布任务
            </button>
          </>
        ) : (
          <>
            {t.status === "active" && (
              <button
                disabled={action.isPending}
                onClick={() => action.mutate("close")}
              >
                提前结束
              </button>
            )}
            <Link to={"/review?course=" + t.course_id + "&task=" + t.id}>
              批改与成绩
            </Link>
          </>
        )}
      </div>
      <ErrorText error={action.error} />
      {t.questions.map((q) => (
        <section key={q.id}>
          <b>
            {q.position}. {q.knowledge_point} · {q.max_score} 分
          </b>
          <p>{q.content}</p>
        </section>
      ))}
    </>
  );
}
export function Detail({ teacher }: { teacher: boolean }) {
  const { id } = useParams();
  if (id === "new")
    return teacher ? (
      <Load<Course[]> url="/courses">{(cs) => <Editor courses={cs} />}</Load>
    ) : (
      <p>无权限</p>
    );
  return (
    <Load<Task> url={"/assignments/" + id} interval={10000}>
      {(t) => (
        <>
          <h1>{t.title}</h1>
          <p>
            {labels[t.type]} · {labels[t.status]} · 满分 {t.max_score} ·{" "}
            {t.grades_published_at ? "成绩已公布" : "成绩未公布"}
          </p>
          <p>
            开始 {date(t.starts_at)}　截止 {date(t.effective_ends_at)}
          </p>
          {teacher ? (
            <Manage key={id} task={t} />
          ) : (
            t.status !== "scheduled" && <Work key={id} task={t} />
          )}
        </>
      )}
    </Load>
  );
}
