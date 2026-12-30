import { useEffect, useState, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { Load, Select, type Course } from "./ui";
import "./rag.css";

export default function RagCourse({
  teacher = false,
  children,
}: {
  teacher?: boolean;
  children: (course: Course) => ReactNode;
}) {
  const [params, change] = useSearchParams();
  const [active, setActive] = useState(true);
  useEffect(() => {
    function hide() {
      setActive(false);
    }
    function resume() {
      setActive(!document.hidden);
    }
    window.addEventListener("pagehide", hide);
    window.addEventListener("pageshow", resume);
    if (!teacher) document.addEventListener("visibilitychange", resume);
    return () => {
      window.removeEventListener("pagehide", hide);
      window.removeEventListener("pageshow", resume);
      document.removeEventListener("visibilitychange", resume);
    };
  }, [teacher]);
  if (!active) return null;
  return (
    <Load<Course[]> url="/courses">
      {(rows) => {
        const courses = rows.filter((c) => teacher || c.enrolled);
        const cid = params.get("course");
        const course = cid
          ? courses.find((c) => String(c.id) === cid)
          : courses[0];
        return (
          <>
            <div className="row justify-between mb-6 rag-heading">
              <h1>{teacher ? "课程知识库" : "课程答疑"}</h1>
              <Select
                label="选择课程"
                value={course?.id ?? ""}
                change={(id) => change({ course: id })}
                options={courses}
                all={!course ? "选择课程" : undefined}
              />
            </div>
            {course ? (
              <div key={course.id} className="rag">
                {children(course)}
              </div>
            ) : (
              <section>
                当前课程不可用，请选择{teacher ? "任教" : "已选"}课程。
              </section>
            )}
          </>
        );
      }}
    </Load>
  );
}
