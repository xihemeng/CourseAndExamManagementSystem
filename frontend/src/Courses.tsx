import { useState } from "react";
import { Link } from "react-router-dom";
import { BookOpen, UserRound, Layers, ArrowRight } from "lucide-react";
import { api, cache, useAction, type S } from "./api/client";
import { Load, Select, Table, ErrorText, type Course } from "./ui";
function Editor({ course, done }: { course?: Course; done: () => void }) {
  const save = useAction(async (f: FormData) => {
    const data = {
      name: f.get("name"),
      class_ids: f.getAll("class").map(Number),
    };
    if (course) await api.patch("/courses/" + course.id, data);
    else await api.post("/courses", data);
    done();
  });
  return (
    <section>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(new FormData(e.currentTarget));
        }}
      >
        <label>
          课程名称
          <input name="name" required defaultValue={course?.name} />
        </label>
        <Load<S["ClassInfo"][]> url="/classes">
          {(classes) => (
            <div className="row">
              开课班级
              {classes.map((c) => {
                const bound = course?.classes.some((x) => x.id === c.id);
                return (
                  <label key={c.id}>
                    <input
                      type="checkbox"
                      name="class"
                      defaultChecked={bound}
                      disabled={bound}
                      value={c.id}
                    />
                    {c.name}
                  </label>
                );
              })}
            </div>
          )}
        </Load>
        <ErrorText error={save.error} />
        <div className="row">
          <button disabled={save.isPending}>保存课程</button>
          <button type="button" className="link" onClick={done}>
            取消
          </button>
        </div>
      </form>
    </section>
  );
}
function Students({ course: c }: { course: Course }) {
  const [group, set] = useState("");
  return (
    <section>
      <h2>{c.name} · 学生名单</h2>
      <Select
        label="班级"
        options={c.classes}
        value={group}
        change={set}
        all="全部班级"
      />
      <Load<S["EnrolledStudent"][]>
        url={
          "/courses/" + c.id + "/students" + (group ? "?class_id=" + group : "")
        }
      >
        {(rows) => (
          <Table
            headers="账号 姓名 班级"
            rows={rows.map((r) => [
              r.username,
              r.name,
              c.classes.find((x) => x.id === r.class_id)?.name,
            ])}
          />
        )}
      </Load>
    </section>
  );
}
export default function Courses({
  teacher,
  rag,
}: {
  teacher: boolean;
  rag: boolean;
}) {
  const [tab, set] = useState("已选课程"),
    [edit, open] = useState<Course | null>(),
    [students, show] = useState<Course>();
  const enroll = useAction(async (c: Course) => {
    if (confirm("确认选修 " + c.name + "？")) {
      await api.post("/courses/" + c.id + "/enroll");
      set("已选课程");
    }
  });
  return (
    <>
      <div className="row justify-between">
        <h1>{teacher ? "课程管理" : "我的课程"}</h1>
        {teacher && <button onClick={() => open(null)}>新建课程</button>}
      </div>
      {teacher ? (
        <>
          {edit !== undefined && (
            <Editor
              key={edit?.id}
              course={edit ?? undefined}
              done={() => open(undefined)}
            />
          )}
          {students && <Students key={students.id} course={students} />}
        </>
      ) : (
        <div className="tabs">
          {["已选课程", "可选课程"].map((t) => (
            <button
              className={t === tab ? "chosen" : ""}
              key={t}
              onClick={() => {
                set(t);
                void cache.invalidateQueries({ queryKey: ["/courses"] });
              }}
            >
              {t}
            </button>
          ))}
        </div>
      )}
      <ErrorText error={enroll.error} />
      <Load<Course[]> url="/courses">
        {(courses) => {
          const list = courses.filter(
            (c) => teacher || c.enrolled === (tab === "已选课程"),
          );
          return list.length ? (
            <div className="grid xl:grid-cols-2 gap-6">
              {list.map((c) => (
                <section key={c.id} className="course">
                  <div className="flex gap-5 items-center">
                    <BookOpen size={48} />
                    <div>
                      <h2>{c.name}</h2>
                      <small>
                        <UserRound />
                        {c.teacher_name}
                      </small>
                      <small>
                        <Layers />
                        {c.classes.map((x) => x.name).join("、")}
                      </small>
                    </div>
                  </div>
                  <footer className="row">
                    {teacher || c.enrolled ? (
                      <Link to={"/tasks?course=" + c.id}>
                        进入课程 <ArrowRight />
                      </Link>
                    ) : (
                      <button
                        disabled={enroll.isPending}
                        onClick={() => enroll.mutate(c)}
                      >
                        确认选课
                      </button>
                    )}
                    {rag && (teacher || c.enrolled) && (
                      <Link
                        to={
                          (teacher ? "/materials" : "/qa") + "?course=" + c.id
                        }
                      >
                        {teacher ? "课程知识库" : "课程答疑"}
                      </Link>
                    )}
                    {teacher && (
                      <>
                        <button
                          className="link"
                          onClick={() => {
                            open(c);
                            show(undefined);
                          }}
                        >
                          编辑课程
                        </button>
                        <button className="link" onClick={() => show(c)}>
                          学生名单
                        </button>
                      </>
                    )}
                  </footer>
                </section>
              ))}
            </div>
          ) : (
            <p>暂无数据</p>
          );
        }}
      </Load>
    </>
  );
}
