import { chromium, expect } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { loadEnvFile } from "node:process";
loadEnvFile("../.env");
const site = new URL(process.env.UI_URL || "http://127.0.0.1:5173");
if (!["127.0.0.1", "localhost"].includes(site.hostname))
  throw new Error("验收只允许使用本机演示服务");
const base = site.origin;
const browser = await chromium.launch({ channel: "msedge" });
const course = "验收" + Date.now();
const click = (p, s) => p.getByText(s, { exact: true }).first().click();
const see = (p, s) =>
  expect(p.getByText(s, { exact: false }).first()).toBeVisible();
const card = (p, s) => p.locator("section").filter({ hasText: s }).first();
const choose = (p, s, label) =>
  p.getByLabel(s, { exact: true }).selectOption({ label });
const errors = [];
const accept = (d) => d.accept();
async function login(username) {
  const p = await browser.newPage();
  p.setDefaultTimeout(9000);
  p.on("dialog", accept);
  p.on("pageerror", (e) => errors.push(e.message));
  p.on("console", (m) => {
    if (!["warning", "error"].includes(m.type())) return;
    // The negative cases below deliberately fail these HTTP requests.
    if (
      /Failed to load resource/.test(m.text()) &&
      /\/(auth\/me|assignments\/\d+(\/submissions(\/me)?)?)$/.test(
        m.location().url,
      )
    )
      return;
    errors.push(m.text());
  });
  await p.goto(base);
  await expect(p).toHaveTitle("课序 · 课程与考试管理");
  await p.getByLabel("账号").fill(username);
  const password =
    process.env[username.toUpperCase() + "_PASSWORD"] ||
    (username.startsWith("student")
      ? process.env.SEED_PASSWORD
      : process.env["SEED_" + username.toUpperCase() + "_PASSWORD"]);
  await p.getByLabel("密码").fill(password);
  await click(p, "登录");
  await p
    .getByRole("heading", { name: /^(我的课程|课程管理|修改初始密码)$/ })
    .or(p.getByRole("alert"))
    .first()
    .waitFor();
  if (
    (await p.getByText("修改初始密码", { exact: true }).isVisible()) ||
    (await p.getByRole("alert").isVisible())
  )
    throw new Error(
      "请先在网页完成首次改密，并设置 " +
        username.toUpperCase() +
        "_PASSWORD 为该账号的当前密码",
    );
  await p.waitForURL("**/courses");
  await see(p, "进入课程");
  await expect(p.locator("vite-error-overlay")).toHaveCount(0);
  return p;
}
async function exam(s, path) {
  const submit = s.getByRole("button", { name: "确认交卷" });
  const endpoint = "**/assignments/" + path.split("/").at(-1) + "/submissions";
  await see(s, "剩余");
  s.off("dialog", accept);
  const dialog = s.waitForEvent("dialog");
  const clickBlank = submit.click();
  const prompt = await dialog;
  expect(prompt.message()).toContain("1 道空题");
  await prompt.dismiss();
  await clickBlank;
  s.on("dialog", accept);
  await s.locator("textarea").fill("2");

  // Lost request and failed confirmation lookup. Only the lookup may be retried.
  await s.route(endpoint, (r) => r.abort("timedout"), { times: 1 });
  await s.route(
    endpoint + "/me",
    (r) => r.fulfill({ status: 503, json: { detail: "回执暂不可用" } }),
    { times: 1 },
  );
  await submit.click();
  await see(s, "提交状态未知");
  await expect(submit).toBeDisabled();
  await click(s, "重新查询提交状态");
  await expect(submit).toBeEnabled();
  await expect(s.locator("textarea")).toHaveValue("2");

  // A second window still has the original form when the first one submits.
  const other = await login("student1");
  await other.goto(base + path);
  await other.locator("textarea").fill("different");
  // Lose only the response after the real backend has accepted the paper.
  let accepted;
  await s.route(
    endpoint,
    async (r) => {
      accepted = (await r.fetch()).status();
      await r.abort("timedout");
    },
    { times: 1 },
  );
  const receipt = s.waitForResponse(
    (r) => r.url().endsWith("/submissions/me") && r.ok(),
  );
  await submit.click();
  await see(s, "答卷已锁定");
  expect(accepted).toBe(200);
  expect((await (await receipt).json()).answers[0].answer_text).toBe("2");
  const conflict = other.waitForResponse((r) => r.status() === 409);
  await click(other, "确认交卷");
  await conflict;
  await see(other, "不能重复提交");
  await see(other, "答卷已锁定");
  await expect(other.locator("fieldset p")).toHaveText("2");
  await other.close();
  await s.reload();
  await see(s, "答卷已锁定");
  await expect(s.locator("textarea")).toHaveCount(0);
  console.log(
    "blank warning, interrupted requests, receipt lookup, 409 and reload passed",
  );
}
async function sample(t, s) {
  const main = "Python 程序设计";
  const h1 = "作业 1 · 基础练习";
  await click(s, "个人分析");
  await choose(s, "课程", main);
  await expect(s.locator("tbody tr").first().locator("td")).toHaveText([
    h1,
    "50",
    "100",
    "50%",
  ]);
  await expect(s.locator("tbody tr").nth(1).locator("td").last()).toHaveText(
    "80%",
  );
  await expect(s.locator(".recharts-surface").first()).toBeVisible();
  await expect(
    s.locator(".recharts-label-list").first().getByText("0%", { exact: true }),
  ).toBeVisible();
  await choose(s, "课程", "数据处理基础");
  await expect(s.locator("tbody tr td").last()).toHaveText("70%");
  await expect(s.locator("tbody tr")).toHaveCount(1);
  for (const view of ["试题分析", "班级分析"]) {
    await click(t, view);
    await expect(t.getByRole("heading", { name: view })).toBeVisible();
    await choose(t, "课程", main);
    await choose(t, "任务", h1);
    for (const second of [false, true]) {
      await choose(t, "班级", second ? "二班" : "一班");
      const tables = t.locator("tbody");
      if (view === "试题分析") {
        await expect(tables.locator("tr")).toHaveCount(5);
        await expect(tables.locator("tr").first().locator("td")).toHaveText([
          "1",
          "循环",
          "8",
          "20",
          ...(second ? ["15", "62.5%", "1"] : ["17.5", "75%", "0"]),
        ]);
      } else {
        await expect(tables.first().locator("td")).toHaveText(
          second ? ["9", "1", "0", "8", "55"] : ["10", "2", "0", "8", "71.25"],
        );
        await expect(
          tables.last().locator("tr").first().locator("td"),
        ).toHaveText(
          second ? ["1", "字符串", "12.5%"] : ["1", "文件操作", "37.5%"],
        );
        await expect(t.locator(".recharts-legend-item-text")).toHaveText(
          (second ? [4, 2, 1, 1, 0] : [2, 1, 2, 1, 2]).map(
            (n) => new RegExp(n + " 人$"),
          ),
        );
      }
    }
  }
  console.log(
    "H1 class means 71.25 / 55, distributions, rankings, questions and personal trends passed",
  );
}
async function attachment(p) {
  const [d] = await Promise.all([
    p.waitForEvent("download"),
    click(p, "下载附件"),
  ]);
  expect(await readFile(await d.path(), "utf8")).toBe("gate7");
  if (!process.env.CHECK_PATH)
    expect(d.suggestedFilename()).toBe("作业答案.txt");
  console.log("download verified", d.suggestedFilename());
}
try {
  const s = await login("student1");
  if (process.env.CHECK_PATH) {
    await s.goto(base + process.env.CHECK_PATH);
    await attachment(s);
  } else {
    if (process.env.QA_IMAGE)
      await s.screenshot({ path: process.env.QA_IMAGE });
    const b = await login("student2"),
      t = await login("teacher1");
    await sample(t, s);
    await click(t, "课程管理");
    await click(s, "我的课程");
    await click(t, "新建课程");
    await t.getByLabel("课程名称").fill(course + "初稿");
    await t.getByLabel("一班").check();
    await click(t, "保存课程");
    await click(card(t, course + "初稿"), "编辑课程");
    await t.getByLabel("课程名称").fill(course);
    await expect(t.getByLabel("一班")).toBeDisabled();
    await t.getByLabel("二班").check();
    await click(t, "保存课程");
    await see(t, course);
    for (const p of [s, b]) {
      await click(p, "可选课程");
      await click(card(p, course), "确认选课");
      await expect(card(p, course).getByText("进入课程")).toBeVisible();
    }
    console.log(course, "enrolled");
    await click(card(t, course), "学生名单");
    for (const [group, name] of [
      ["一班", "student1"],
      ["二班", "student2"],
    ]) {
      await choose(t, "班级", group);
      await expect(t.locator("tbody tr td:first-child")).toHaveText([name]);
    }
    for (const test of [false, true]) {
      const title = course + (test ? "测验" : "作业");
      await t.goto(base);
      await click(card(t, course), "进入课程");
      await click(t, "新建任务");
      if (test) {
        await choose(t, "类型", "测试");
        await choose(t, "目标班级", "一班");
      }
      await t.getByLabel("任务标题").fill(title);
      await t.locator("textarea").fill("1+1=?");
      await t.getByLabel("知识点").fill("加法");
      await t.getByLabel("分值").fill("5");
      await click(t, "保存草稿");
      await see(t, "满分 5");
      await click(t, "编辑草稿");
      await t.getByLabel("分值").fill("10");
      await click(t, "保存草稿");
      await see(t, "满分 10");
      await click(t, "发布任务");
      await see(t, "提前结束");
      const path = new URL(t.url()).pathname;
      console.log(title, path);
      await s.goto(base);
      await click(card(s, course), "进入课程");
      await click(s, title);
      if (test) {
        await b.goto(base);
        await click(card(b, course), "进入课程");
        await see(b, course + "作业");
        await expect(b.getByText(title)).toHaveCount(0);
        await b.goto(base + path);
        await see(b, "无权限");
        await exam(s, path);
      } else {
        await s.locator("textarea").fill("2");
        await click(s, "提交作业");
        await see(s, "作业提交回执");
        await s.locator("textarea").fill("3");
        await s.locator("[type=file]").setInputFiles({
          name: "作业答案.txt",
          mimeType: "text/plain",
          buffer: Buffer.from("gate7"),
        });
        await click(s, "更新作业");
        await attachment(s);
        await expect(s.locator("fieldset p")).toHaveText("3");
      }
      await click(t, "提前结束");
      await see(t, "已结束");
      await s.reload();
      await see(s, "成绩未公布");
      await expect(s.locator("textarea")).toHaveCount(0);
      await click(t.locator("main"), "批改与成绩");
      await expect(t.getByRole("button", { name: "公布成绩" })).toBeDisabled();
      await click(t, "查看答卷");
      if (!test) await attachment(t);
      await t.getByLabel("评分").fill(test ? "10" : "0");
      await click(t, "提交评分");
      await see(t, "答卷 · 总分 " + (test ? "10" : "0"));
      await s.reload();
      await see(s, "提交时间");
      await expect(s.getByText(/得分 /)).toHaveCount(0);
      await expect(s.getByText(/总分 /)).toHaveCount(0);
      await click(s, "我的成绩");
      await see(s, "基础练习");
      await expect(s.getByText(title)).toHaveCount(0);
      await s.goto(base + path);
      await see(s, "成绩未公布");
      await click(t, "公布成绩");
      await see(t, "成绩已公布");
      await click(s, "我的成绩");
      await see(s, title);
      await s.getByText(title).click();
      await see(s, test ? "得分 10" : "得分 0");
      for (const [p, page] of [
        [s, "个人分析"],
        [t, "试题分析"],
        [t, "班级分析"],
      ]) {
        await click(p, page);
        await expect(p.getByRole("heading", { name: page })).toBeVisible();
        await choose(p, "课程", course);
        if (p === t) await choose(p, "任务", title);
        await see(p.locator("tbody"), p === s ? title : "加法");
        if (page === "个人分析") {
          await expect(
            p.locator("tbody tr").filter({ hasText: title }).locator("td"),
          ).toHaveText([title, test ? "10" : "0", "10", test ? "100%" : "0%"]);
        } else if (page === "试题分析") {
          await expect(p.locator("tbody td")).toHaveText([
            "1",
            "加法",
            "1",
            "10",
            test ? "10" : "0",
            test ? "100%" : "0%",
            "暂无数据",
          ]);
        } else if (!test) {
          await expect(p.locator("tbody").first().locator("td")).toHaveText([
            "1",
            "0",
            "0",
            "1",
            "0",
          ]);
          await choose(t, "班级", "二班");
          await expect(p.locator("tbody").first().locator("td")).toHaveText([
            "1",
            "1",
            "0",
            "0",
            "暂无数据",
          ]);
          await expect(p.locator(".recharts-surface")).toHaveCount(0);
          await expect(p.getByText("加法")).toHaveCount(0);
        } else {
          await expect(p.locator("tbody").first().locator("td")).toHaveText([
            "1",
            "0",
            "0",
            "1",
            "10",
          ]);
          await expect(p.getByLabel("班级").locator("option")).toHaveText([
            "一班",
          ]);
        }
      }
      console.log(title, "passed");
    }
    await s.route("**/api/v1/auth/me", (route) => {
      const headers = route.request().headers();
      delete headers.authorization;
      return route.continue({ headers });
    });
    await s.reload();
    await s.waitForURL("**/login");
    expect(errors).toEqual([]);
    console.log("401 passed, no page errors");
  }
} finally {
  await browser.close();
}
