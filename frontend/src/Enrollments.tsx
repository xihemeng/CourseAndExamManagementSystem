import { useState } from "react";
import { api, useAction, type S } from "./api/client";
import { ErrorText, Load, Select, type Course } from "./ui";

type Student = S["RosterStudent"];
const actions = {
  enrolled: { name: "已选课", label: "退课", action: "withdraw" },
  available: { name: "未选课", label: "补选", action: "add" },
  withdrawn: { name: "已退课", label: "恢复选课", action: "restore" },
} as const;
const states = Object.entries(actions).map(([id, a]) => ({ id, name: a.name }));
const size = 15;

function Roster({ course, students }: { course: Course; students: Student[] }) {
  const [group, setGroup] = useState("");
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const groups = course.classes.map((g) => ({
    id: g.id,
    name: g.name + " · " + g.code,
  }));
  const key = search.toLowerCase().trim();
  const rows = students.filter(
    (s) =>
      (!group || String(s.class_id) === group) &&
      (!status || s.status === status) &&
      [s.name, s.username].some((v) => v.toLowerCase().includes(key)),
  );
  const pages = Math.max(1, Math.ceil(rows.length / size)),
    current = Math.min(page, pages);
  const update = useAction(async (s: Student) => {
    await api.post(
      "/admin/courses/" + course.id + "/students/" + s.student_id,
      { action: actions[s.status].action },
    );
    return s.name + "（" + s.username + "）已" + actions[s.status].label;
  });
  function adjust(s: Student) {
    const note =
      s.status === "enrolled"
        ? "退课后将无法继续访问课程或自行重新选课，已提交的答卷和成绩会保留。"
        : "";
    if (
      confirm(
        "确认为 " +
          s.name +
          "（" +
          s.username +
          "）" +
          actions[s.status].label +
          "《" +
          course.name +
          "》？" +
          note,
      )
    )
      update.mutate(s);
  }
  return (
    <>
      <div className="account-search mt-4">
        <label className="grow">
          搜索学生
          <input
            type="search"
            value={search}
            placeholder="姓名或账号"
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
          />
        </label>
        <Select
          label="班级"
          options={groups}
          value={group}
          all="全部班级"
          change={(v) => {
            setGroup(v);
            setPage(1);
          }}
        />
        <Select
          label="选课状态"
          options={states}
          value={status}
          all="全部状态"
          change={(v) => {
            setStatus(v);
            setPage(1);
          }}
        />
      </div>
      <p>
        开课班级共 {students.length} 人 · 已选课{" "}
        {students.filter((s) => s.status === "enrolled").length} 人
        {(search || status || group) && " · 筛选结果 " + rows.length + " 人"}
      </p>
      <ErrorText error={update.error} />
      {update.isSuccess && <p role="status">{String(update.data)}</p>}
      <div className="roster-row roster-header">
        <span>姓名 / 账号</span>
        <span>班级</span>
        <span>选课状态</span>
        <span>操作</span>
      </div>
      {rows.slice((current - 1) * size, current * size).map((s) => (
        <div key={s.student_id} className="roster-row">
          <div>
            <b>{s.name}</b>
            <small>{s.username}</small>
          </div>
          <span>{groups.find((g) => g.id === s.class_id)?.name}</span>
          <span>
            {actions[s.status].name}
            {!s.is_active && " · 账号已停用"}
          </span>
          {s.is_active || s.status === "enrolled" ? (
            <button
              className={s.status === "enrolled" ? "link danger" : "link"}
              disabled={update.isPending}
              onClick={() => adjust(s)}
            >
              {actions[s.status].label}
            </button>
          ) : (
            <span>需启用账号</span>
          )}
        </div>
      ))}
      {!rows.length && <p>没有符合条件的学生</p>}
      {pages > 1 && (
        <div className="row justify-end mt-5">
          <button
            className="link"
            disabled={current === 1}
            onClick={() => setPage(current - 1)}
          >
            上一页
          </button>
          <span>
            {current} / {pages}
          </span>
          <button
            className="link"
            disabled={current === pages}
            onClick={() => setPage(current + 1)}
          >
            下一页
          </button>
        </div>
      )}
    </>
  );
}

export default function Enrollments() {
  const [id, select] = useState("");
  return (
    <>
      <h1>选课管理</h1>
      <section>
        <Load<Course[]> url="/admin/courses">
          {(courses) => {
            const course =
              courses.find((c) => String(c.id) === id) ?? courses[0];
            if (!course)
              return <p>暂无课程，请先由教师创建课程并指定开课班级。</p>;
            return (
              <>
                <label className="grid gap-2">
                  课程
                  <Select
                    label="课程"
                    options={courses.map((c) => ({
                      id: c.id,
                      name: c.name + " · " + c.teacher_name + " · #" + c.id,
                    }))}
                    value={course.id}
                    change={select}
                  />
                </label>
                <Load<Student[]>
                  key={course.id}
                  url={"/admin/courses/" + course.id + "/students"}
                >
                  {(students) => <Roster course={course} students={students} />}
                </Load>
              </>
            );
          }}
        </Load>
      </section>
    </>
  );
}
