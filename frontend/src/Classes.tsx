import { useState } from "react";
import { Plus } from "lucide-react";
import { api, useAction, type S } from "./api/client";
import { ErrorText, Load } from "./ui";

type Group = S["ClassOverview"];
const url = "/admin/classes";

function ClassForm({
  group,
  close,
}: {
  group: Group | null;
  close: (notice?: string) => void;
}) {
  const save = useAction(async (data: FormData) => {
    const name = String(data.get("name")).trim();
    if (group) await api.patch(url + "/" + group.id, { name });
    else await api.post(url, { name, code: String(data.get("code")).trim() });
    close(group ? "班级名称已更新" : "已创建班级 · " + name);
  });
  return (
    <section>
      <h2>{group ? "修改班级名称" : "新建班级"}</h2>
      <form
        className="account-search"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(new FormData(e.currentTarget));
        }}
      >
        <label>
          班级代码
          <input
            name="code"
            required
            disabled={!!group}
            defaultValue={group?.code}
            maxLength={32}
            pattern="\S+"
            title="班级代码不能包含空格"
          />
        </label>
        <label className="grow">
          班级名称
          <input
            name="name"
            required
            maxLength={100}
            defaultValue={group?.name}
          />
        </label>
        <button disabled={save.isPending}>保存班级</button>
        <button
          type="button"
          disabled={save.isPending}
          className="link"
          onClick={() => close()}
        >
          取消
        </button>
      </form>
      <ErrorText error={save.error} />
    </section>
  );
}

export default function Classes() {
  const [edit, setEdit] = useState<Group | null>();
  const [search, setSearch] = useState("");
  const [notice, setNotice] = useState("");
  const remove = useAction(async (group: Group) => {
    await api.delete(url + "/" + group.id);
    setNotice("已删除班级 · " + group.name);
  });
  function open(group: Group | null) {
    setNotice("");
    remove.reset();
    setEdit(group);
    window.scrollTo(0, 0);
  }
  return (
    <>
      <div className="row account-title justify-between mb-6">
        <h1>班级管理</h1>
        <button
          className="row"
          onClick={() => open(null)}
          disabled={edit !== undefined || remove.isPending}
        >
          <Plus size={18} />
          新建班级
        </button>
      </div>
      {edit !== undefined && (
        <ClassForm
          group={edit}
          close={(message) => {
            setEdit(undefined);
            if (message) {
              setSearch("");
              setNotice(message);
            }
          }}
        />
      )}
      <section>
        <label>
          搜索班级
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="班级名称或代码"
          />
        </label>
        {notice && <p role="status">{notice}</p>}
        <ErrorText error={remove.error} />
        <Load<Group[]> url={url}>
          {(groups) => {
            const key = search.trim().toLowerCase();
            const visible = groups.filter((g) =>
              [g.name, g.code].some((v) => v.toLowerCase().includes(key)),
            );
            return (
              <>
                <p>
                  共 {visible.length} 个班级 ·
                  仅可删除没有学生且未关联课程的班级
                </p>
                <div className="roster-row roster-header">
                  <span>班级 / 代码</span>
                  <span>学生人数</span>
                  <span>关联课程</span>
                  <span>操作</span>
                </div>
                {visible.map((g) => (
                  <div key={g.id} className="roster-row">
                    <div>
                      <b>{g.name}</b>
                      <small>{g.code}</small>
                    </div>
                    <span>{g.student_count} 人</span>
                    <span>{g.course_count} 门课</span>
                    <div className="row">
                      <button
                        className="link"
                        disabled={edit !== undefined || remove.isPending}
                        onClick={() => open(g)}
                      >
                        改名
                      </button>
                      {!g.student_count && !g.course_count && (
                        <button
                          className="link danger"
                          disabled={edit !== undefined || remove.isPending}
                          onClick={() => {
                            if (
                              confirm(
                                "确认删除 " + g.name + "（" + g.code + "）？",
                              )
                            )
                              remove.mutate(g);
                          }}
                        >
                          删除
                        </button>
                      )}
                    </div>
                  </div>
                ))}
                {!visible.length && (
                  <p>
                    {groups.length
                      ? "没有符合条件的班级"
                      : "暂无班级，请先新建班级。"}
                  </p>
                )}
              </>
            );
          }}
        </Load>
      </section>
    </>
  );
}
