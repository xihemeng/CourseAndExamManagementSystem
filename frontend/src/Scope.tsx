import { useSearchParams } from "react-router-dom";
import type { ReactNode } from "react";
import type { S } from "./api/client";
import { Load, Select, type Course } from "./ui";
export default function Scope({
  children,
  personal = false,
  all = false,
}: {
  personal?: boolean;
  all?: boolean;
  children: (
    course: number,
    task: S["AssignmentInfo"] | undefined,
    group: number,
  ) => ReactNode;
}) {
  const [params, set] = useSearchParams();
  return (
    <Load<Course[]> url="/courses">
      {(data) => {
        const courses = data.filter((c) => !personal || c.enrolled);
        const c =
          courses.find((x) => x.id === Number(params.get("course"))) ??
          courses[0];
        if (!c) return <p>暂无数据</p>;
        const course = String(c.id);
        return (
          <div key={course}>
            <Select
              label="课程"
              options={courses}
              value={course}
              change={(course) => set({ course })}
            />
            {personal ? (
              children(c.id, undefined, 0)
            ) : (
              <Load<S["AssignmentInfo"][]>
                url={"/assignments?course_id=" + course}
              >
                {(rows) => {
                  const tasks = rows.filter((t) => t.status !== "draft");
                  const t =
                    tasks.find((x) => x.id === Number(params.get("task"))) ??
                    tasks[0];
                  if (!t) return <p>暂无数据</p>;
                  const groups = c.classes.filter(
                    (g) => !t.target_class_id || t.target_class_id === g.id,
                  );
                  const group =
                    groups.find((g) => g.id === Number(params.get("group")))
                      ?.id ?? (all ? 0 : groups[0]?.id);
                  return (
                    <>
                      <div className="row my-5">
                        <Select
                          label="任务"
                          options={tasks.map((x) => ({
                            id: x.id,
                            name: x.title,
                          }))}
                          value={t.id}
                          change={(task) => set({ course, task })}
                        />
                        <Select
                          label="班级"
                          options={groups}
                          value={group || ""}
                          all={all ? "全部班级" : undefined}
                          change={(group) =>
                            set({ course, task: String(t.id), group })
                          }
                        />
                      </div>
                      <div key={t.id + "-" + group}>
                        {children(c.id, t, group)}
                      </div>
                    </>
                  );
                }}
              </Load>
            )}
          </div>
        );
      }}
    </Load>
  );
}
