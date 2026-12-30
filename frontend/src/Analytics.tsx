import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  Rectangle,
  PieChart,
  Pie,
  Tooltip,
  XAxis,
  YAxis,
  Legend,
} from "recharts";
import type { S } from "./api/client";
import { Load, Table } from "./ui";
import Scope from "./Scope";
const rate = (v: number | null) =>
  v == null ? "暂无数据" : Number((100 * v).toFixed(2)) + "%";
const colors = ["#5146db", "#20a486", "#689deb", "#eab44e", "#e77d79"];
function Personal({ course }: { course: number }) {
  return (
    <Load<S["StudentAnalysis"]>
      url={"/students/me/analysis?course_id=" + course}
    >
      {(a) => (
        <div className="mt-6">
          <section>
            <h2>知识点正确率</h2>
            {a.knowledge_points.length ? (
              <ResponsiveContainer width="100%" height={260}>
                <BarChart
                  data={a.knowledge_points}
                  margin={{ top: 24, right: 8 }}
                >
                  <XAxis dataKey="knowledge_point" tick={{ fontSize: 13 }} />
                  <YAxis domain={[0, 1]} tickFormatter={rate} />
                  <Tooltip formatter={(v) => rate(Number(v))} />
                  <Bar
                    isAnimationActive={false}
                    // Keep zero-height entries in Recharts' label data.
                    shape={<Rectangle radius={[3, 3, 0, 0]} />}
                    label={
                      a.knowledge_points.length <= 6
                        ? {
                            position: "top",
                            formatter: (v) => rate(Number(v)),
                            fill: "#4139c5",
                            fontSize: 13,
                          }
                        : false
                    }
                    dataKey="correct_rate"
                    name="正确率"
                    fill={colors[0]}
                    maxBarSize={56}
                  />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <p>暂无数据</p>
            )}
          </section>
          <section>
            <h2>历次得分率</h2>
            {!!a.trend.length && (
              <ResponsiveContainer width="100%" height={260}>
                <LineChart data={a.trend}>
                  <XAxis
                    dataKey="title"
                    tickMargin={10}
                    height={40}
                    interval="preserveStartEnd"
                    tick={{ fontSize: 13 }}
                  />
                  <YAxis domain={[0, 1]} tickFormatter={rate} />
                  <Tooltip formatter={(v) => rate(Number(v))} />
                  <Line
                    isAnimationActive={false}
                    dataKey="score_rate"
                    name="得分率"
                    strokeWidth={3}
                    stroke={colors[1]}
                  />
                </LineChart>
              </ResponsiveContainer>
            )}
            <Table
              headers="任务 总分 满分 得分率"
              rows={a.trend.map((r) => [
                r.title,
                r.total_score,
                r.max_score,
                rate(r.score_rate),
              ])}
            />
          </section>
        </div>
      )}
    </Load>
  );
}
export default function Analytics({
  teacher,
  questions,
}: {
  teacher: boolean;
  questions?: boolean;
}) {
  return (
    <>
      <h1>{questions ? "试题分析" : teacher ? "班级分析" : "个人分析"}</h1>
      <Scope personal={!teacher}>
        {(course, t, group) =>
          !teacher ? (
            <Personal course={course} />
          ) : questions ? (
            <Load<S["QuestionAnalysis"][]>
              url={
                "/assignments/" +
                t!.id +
                "/analysis/questions?class_id=" +
                group
              }
            >
              {(rows) => (
                <section>
                  <Table
                    headers="题号 知识点 人数 满分 平均分 正确率 区分度"
                    rows={rows.map((q) => [
                      q.position,
                      q.knowledge_point,
                      q.answer_count,
                      q.max_score,
                      q.avg_score,
                      rate(q.correct_rate),
                      q.discrimination,
                    ])}
                  />
                </section>
              )}
            </Load>
          ) : (
            <Load<S["ClassAnalysis"]>
              url={
                "/courses/" +
                course +
                "/analysis?class_id=" +
                group +
                "&assignment_id=" +
                t!.id
              }
            >
              {(a) => (
                <>
                  <section>
                    <Table
                      headers="应交 未交 待批改 已批改 平均分"
                      rows={[
                        [
                          a.required_count,
                          a.missing_count,
                          a.pending_count,
                          a.graded_count,
                          a.avg_score,
                        ],
                      ]}
                    />
                  </section>
                  <div className="grid lg:grid-cols-2 gap-5">
                    <section>
                      <h2>分数段分布</h2>
                      {a.graded_count ? (
                        <ResponsiveContainer width="100%" height={300}>
                          <PieChart>
                            <Pie
                              isAnimationActive={false}
                              data={a.score_distribution.map((r, i) => ({
                                ...r,
                                label: r.range + " · " + r.count + " 人",
                                fill: colors[i],
                              }))}
                              nameKey="label"
                              dataKey="count"
                              innerRadius="48%"
                            />
                            <Legend
                              iconType="circle"
                              formatter={(value) => (
                                <span className="text-slate-700">{value}</span>
                              )}
                              wrapperStyle={{ fontSize: 14 }}
                            />
                          </PieChart>
                        </ResponsiveContainer>
                      ) : (
                        <p>暂无数据</p>
                      )}
                    </section>
                    <section>
                      <h2>薄弱知识点排行</h2>
                      <Table
                        headers="排名 知识点 正确率"
                        rows={a.weak_knowledge_points.map((k, i) => [
                          i + 1,
                          k.knowledge_point,
                          rate(k.correct_rate),
                        ])}
                      />
                    </section>
                  </div>
                </>
              )}
            </Load>
          )
        }
      </Scope>
    </>
  );
}
