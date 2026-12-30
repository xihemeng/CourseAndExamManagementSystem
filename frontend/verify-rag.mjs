import { chromium, expect } from "@playwright/test";
import { loadEnvFile } from "node:process";
import { join } from "node:path";
import { existsSync } from "node:fs";
if (existsSync("../.env")) loadEnvFile("../.env");
const site = new URL(process.env.UI_URL || "http://127.0.0.1:5173");
if (!["127.0.0.1", "localhost"].includes(site.hostname))
  throw Error("仅允许本机演示服务");
const browser = await chromium.launch(
  process.env.CI ? {} : { channel: "msedge" },
);
const errors = [];
const title = "排序与观察 " + Date.now().toString().slice(-4);
const click = (p, name) => p.getByRole("button", { name, exact: true }).click();
const see = (p, text) =>
  expect(p.getByText(text).first()).toBeVisible({ timeout: 12000 });
const shot = async (p, name) => {
  await expect(p.locator("vite-error-overlay")).toHaveCount(0);
  await expect(p.locator("main")).toBeVisible();
  expect(
    await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
  ).toBe(true);
  if (process.env.RAG_SCREENSHOTS)
    await p.screenshot({
      path: join(process.env.RAG_SCREENSHOTS, name + ".png"),
    });
};
async function login(username) {
  const p = await browser.newPage({ viewport: { width: 1440, height: 960 } });
  p.setDefaultTimeout(15000);
  p.on("dialog", (d) => d.accept());
  p.on("pageerror", (e) => errors.push(e.message));
  p.on("console", (m) => {
    if (["error", "warning"].includes(m.type()))
      errors.push(m.location().url + " " + m.text());
  });
  await p.goto(site.origin + "/login");
  await expect(p).toHaveTitle("课序 · 课程与考试管理");
  await p.getByLabel("账号").fill(username);
  const password = process.env[username.toUpperCase() + "_PASSWORD"];
  if (!password)
    throw Error(
      "请提供演示账号当前密码 " + username.toUpperCase() + "_PASSWORD",
    );
  await p.getByLabel("密码").fill(password);
  const capability = p.waitForResponse(site.origin + "/api/v1/qa/capabilities");
  await click(p, "登录");
  const caps = await capability;
  expect(caps.ok()).toBeTruthy();
  expect(await caps.json()).toMatchObject({
    enabled: true,
    demo: true,
    mode: "mock",
    external: false,
    retriever: "mock",
  });
  await p.waitForURL("**/courses");
  const course = p
    .locator(".course")
    .filter({ hasText: "Python 程序设计" })
    .first();
  await course
    .getByRole("link", {
      name: username === "teacher1" ? "课程知识库" : "课程答疑",
    })
    .click();
  return p;
}
async function upload(t, version) {
  await click(t, version === 1 ? "上传资料" : "上传新版");
  await t.getByLabel("资料标题").fill(title);
  await t.locator('input[type="file"]').setInputFiles({
    name: "tutorial.md",
    mimeType: "text/markdown",
    buffer: Buffer.from(
      "# 观察顺序\nRAGDEMO 排序演示第" +
        version +
        "版。\n\n# 独立章节\n学习打印。",
    ),
  });
  await click(t, "确认上传");
  await see(
    t.locator("section").filter({ has: t.locator("footer") }),
    title + " · v" + version,
  );
  await see(t.locator("main"), "待审阅");
  await see(t, "规范化原文");
  await t.locator(".rag-chunks button").first().click();
  await expect(t.locator("mark")).toContainText("RAGDEMO");
  await t.getByLabel("已核对原文", { exact: false }).check();
  await click(t, "审阅通过并建立索引");
  await click(t, "发布");
  await see(
    t.locator("section").filter({ has: t.locator("footer") }),
    "已发布",
  );
}
async function ask(p, q) {
  await p.getByLabel("课程问题").fill(q);
  await click(p, "发送问题");
}
try {
  const t = await login("teacher1");
  await expect(t).toHaveURL(/materials\?course=/);
  await upload(t, 1);
  await t.getByLabel("试问内容").fill("RAGDEMO");
  await click(t, "本地试问");
  await see(t, "相关且不重复");
  await t.evaluate(() => scrollTo(0, 0));
  await shot(t, "teacher");
  const s = await login("student1");
  await expect(s).toHaveURL(/qa\?course=/);
  const created = s.waitForResponse(
    (r) =>
      r.url().endsWith("/qa/conversations") && r.request().method() === "POST",
  );
  await click(s, "新建会话");
  const chat = (await (await created).json()).id;
  await expect(s).toHaveURL(new RegExp("chat=" + chat + "$"));
  await ask(s, "提前找到目标后为什么没打印未找到？");
  await see(s.locator("article"), "break");
  await see(s, "课程讲解");
  await s.locator(".rag-source button").first().click();
  await expect(s.locator(".rag-source p")).toContainText("PY-A");
  await ask(s, "换成 continue 呢？");
  await expect(
    s.locator("article").last().locator(".rag-source"),
  ).toContainText("PY-B", { timeout: 10000 });
  await s.reload();
  await see(s, "换成 continue 呢？");
  await s.locator(".rag-source button").last().click();
  await see(s.locator(".rag-source p"), "PY-B");
  await shot(s, "student");
  await s.setViewportSize({ width: 390, height: 844 });
  await s.locator(".rag-chat").scrollIntoViewIfNeeded();
  await s.locator(".rag-source p").last().scrollIntoViewIfNeeded();
  await shot(s, "mobile");
  await s.setViewportSize({ width: 1440, height: 960 });
  await ask(s, "帮我解释 break");
  await see(s.locator('[aria-live="polite"]'), "break");
  await click(s, "停止生成");
  await see(s, "已停止生成");
  await s.getByLabel("选择课程").selectOption({ label: "数据处理基础" });
  await expect(s.getByText("换成 continue 呢？")).toHaveCount(0);
  const b = await login("student2");
  await ask(b, "C01-LOOP");
  await see(b, "证据不足");
  await expect(b.locator(".rag-source")).toHaveCount(0);
  await upload(t, 2);
  await click(t, "撤回发布");
  await expect(t.locator(".rag-label")).toHaveText("已撤回");
  await s.getByLabel("选择课程").selectOption({ label: "Python 程序设计" });
  await see(s, "课程资料已更新，请重新提问。");
  await expect(s.locator(".rag-source")).toHaveCount(0);
  await click(t, "归档");
  await expect(t.locator(".rag-choice").filter({ hasText: title })).toHaveCount(
    0,
  );
  expect(errors).toEqual([]);
  console.log(
    "PASS teacher, streaming, follow-up, sources, reload, mobile, stop, switch, class isolation, replace, withdraw, archive. No page or console errors.",
  );
} finally {
  await browser.close();
}
