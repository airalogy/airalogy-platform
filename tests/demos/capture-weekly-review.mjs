import assert from "node:assert/strict"
import { randomUUID } from "node:crypto"
import { copyFile, mkdir, mkdtemp, readdir, readFile, rm } from "node:fs/promises"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { chromium, expect, request } from "@playwright/test"

const root = new URL("../../", import.meta.url)
const examples = new URL("docs/public/manual/cell-viability/", root)
const output = new URL("docs/public/manual/weekly-review/", root)
const liveAI = process.env.DEMO_LIVE_AI === "1"
const api = process.env.DEMO_API_URL || "http://127.0.0.1:4100"
const web = process.env.DEMO_WEB_URL || "http://127.0.0.1:3100"
for (const target of [api, web])
  assert.ok(["localhost", "127.0.0.1", "[::1]"].includes(new URL(target).hostname), "Use the isolated local demo environment")

async function captureWeeklyReview() {
  const client = await request.newContext({ baseURL: api })
  const browser = await chromium.launch()
  const staging = await mkdtemp(join(tmpdir(), "aira-manual-"))
  try {
    const json = async (result) => {
      const response = await result
      assert.ok(response.ok(), `${response.status()} ${new URL(response.url()).pathname}: ${response.ok() ? "" : await response.text()}`)
      return response.json()
    }
    const fixture = await json(client.post("/dev/fixtures/quickstart"))
    const professor = fixture.accounts.find(a => a.key === "owner")
    const student = fixture.accounts.find(a => a.key === "collaborator")
    // Each role signs in independently so the personal and team views exercise real permissions.
    const signIn = async (account, name) => {
      const context = await browser.newContext({ baseURL: web, locale: "zh-CN", timezoneId: "Asia/Shanghai", viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1.5 })
      await context.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
      const page = await context.newPage()
      page.setDefaultTimeout(30000)
      await page.goto("/login")
      await page.getByTestId("login-email").locator("input").fill(account.email)
      await page.getByTestId("login-password").locator("input").fill(account.password)
      const signedIn = page.waitForResponse(r => r.url().endsWith("/api/signin_by_email"))
      await page.getByTestId("login-submit").click()
      const headers = { "Auth-Token": (await json(signedIn)).token }
      await expect(page).not.toHaveURL(/\/login/)
      await json(client.put("/users/update_profile", { headers, multipart: { name } }))
      return { page, headers }
    }
    const faculty = await signIn(professor, "陈教授")
    const doctoral = await signIn(student, "林同学")
    const headers = faculty.headers
    await json(client.put(`/labs/${fixture.lab.id}`, { headers, data: { name: "药理学实验室", description: "虚构大学课题组，用于产品演示。" } }))
    const post = (path, data) => json(client.post(path, { headers, data }))
    const uid = `c17_${Date.now().toString(36)}`
    const name = "C-17 细胞活力初筛"
    const project = await post("/projects", { lab_id: fixture.lab.id, uid, name, type: 1, description: "大学药理实验室 · 陈教授和博士生林同学复核候选化合物的细胞活力读数。虚构教学数据。" })
    const projectPath = `/orgs/${fixture.lab.uid}/projects/${uid}`
    const protocolPath = `${projectPath}/protocols/cell_viability`
    const archive = await readFile(new URL("cell-viability.zip", examples))
    await json(client.post("/protocols", { headers, multipart: { project_id: project.id, file: { name: "cell-viability.zip", mimeType: "application/zip", buffer: archive } } }))
    const owner = (await json(client.get(`/projects/${project.id}/users`, { headers }))).users.find(u => u.username === "dev_owner")
    const candidates = await json(client.get(`/projects/${project.id}/member-candidates?q=dev_collaborator`, { headers }))
    const colleague = candidates.users[0]
    await post(`/projects/${project.id}/users`, { user_id: colleague.id, role: 30 })
    const past = days => new Date(Date.now() - days * 86400000).toISOString()
    const participants = [owner, colleague].map(u => ({ user_id: u.id, attendance: "attended" }))
    await post("/meetings", { id: randomUUID(), project_id: project.id, title: "C-17 初筛安排", body: "林同学按孔记录 A549 细胞的发光读数，周会一起核对两批实验的资料。", occurred_at: past(4), participants })
    const meetingTitle = "C-17 是否进入复测？"
    const minutes = "林同学已核对 B01 板 C05 孔的相对活力为 68%。B02 是独立批次，缺少读板文件。陈教授请林同学找回原始导出，下次组会再决定是否复测。"
    const action = "待补材料：B02 读板文件尚未找回"
    const meeting = await post("/meetings", { id: randomUUID(), project_id: project.id, title: meetingTitle, body: minutes, occurred_at: past(1), participants })
    await post(`/meetings/${meeting.id}/actions`, { id: randomUUID(), expected_revision: 1, title: action, goal: "核对 B02 后再讨论复测。", state: "blocked", blocker: "B02 原始导出缺失。", next_step: "从仪器工作站取回文件。", assignee_user_id: colleague.id })
    const page = doctoral.page
    const capture = async (file, locator, clip, activePage = page) => {
      await activePage.waitForLoadState("networkidle")
      await activePage.evaluate(() => document.fonts.ready)
      await activePage.locator(".n-message").first().waitFor({ state: "hidden" })
      await locator.screenshot({ clip, path: join(staging, `${file}.png`), animations: "disabled", style: "#vue-devtools__anchor { visibility: hidden !important }" })
    }
    await page.goto(`${projectPath}/protocols`)
    const entry = page.getByRole("link", { name: "细胞活力读板记录", exact: true })
    await expect(entry).toBeVisible()
    await capture("project", page)
    if (liveAI) {
      await page.getByTestId("header-aira").click()
      const assistant = page.getByTestId("project-aira-panel")
      await expect(assistant.getByTestId("aira-action-activity-review")).toBeVisible()
      await assistant.locator("textarea").fill("请帮我回顾最近七天的工作，哪些读数已经核对，还有什么需要导师帮忙？")
      await page.setViewportSize({ width: 1280, height: 540 })
      await capture("aira-project", assistant)
      await page.setViewportSize({ width: 1280, height: 800 })
      await assistant.getByRole("button", { name: "关闭", exact: true }).click()
    }
    if (liveAI) {
      await page.goto(`${protocolPath}/add`)
      const recorder = page.locator(".record-inline-content")
      await expect(recorder).toBeVisible()
      await page.getByTestId("header-aira").click()
      const message = page.getByTestId("chat-input").locator("[contenteditable=true]")
      await message.fill("请按我的读板表填写：实验板 B01，孔位 C05，原始读数 7800，相对活力 68，读板文件 B01-reader.csv。")
      await capture("aira-form", page)
      // Document the prompt before sending. Use the same verified inputs for the saved example.
      await page.goto(`${projectPath}/protocols`)
    }
    await entry.click()
    await page.getByRole("button", { name: "新增记录", exact: true }).first().click()
    const field = key => page.locator(`#form-research_variable-${key} input, #form-research_variable-${key} textarea`).first()
    await field("plate_id").fill("B01")
    await field("well").fill("C05")
    await field("raw_rlu").fill("7800")
    await field("relative_signal").fill("68")
    await field("source_file").fill("B01-reader.csv")
    await page.getByRole("button", { name: "提交", exact: true }).click()
    const dialog = page.getByRole("dialog")
    await expect(dialog).toContainText(name)
    await dialog.getByRole("button", { name: "提交 Record", exact: true }).click()
    await dialog.getByRole("button", { name: "查看已保存记录", exact: true }).click()
    await expect(page).toHaveURL(/\/record\/[^/]+\/v1$/)
    await page.reload()
    await expect(page.getByRole("button", { name: "修订", exact: true })).toBeVisible()
    await expect(page.getByText("原始读数（RLU）：7800", { exact: true })).toBeVisible()
    await capture("record", page)
    await page.goto(`${protocolPath}/records`)
    await page.getByRole("button", { name: "批量上传", exact: true }).click()
    await dialog.locator("input[type=file]").setInputFiles({ name: "B01-补录.csv", mimeType: "text/csv", buffer: await readFile(new URL("records.csv", examples)) })
    await dialog.getByRole("button", { name: "预检文件", exact: true }).click()
    await expect(dialog).toContainText("预检通过（尚未导入）")
    await capture("import-preview", dialog)
    await page.goto(`${projectPath}/meetings?meeting=${meeting.id}`)
    await expect(page.getByRole("heading", { name: meetingTitle, exact: true })).toBeVisible()
    await expect(page.getByText(action, { exact: true }).first()).toBeVisible()
    await page.setViewportSize({ width: 840, height: 800 })
    const title = page.getByTestId("meeting-reading").getByRole("heading", { level: 1 })
    await title.scrollIntoViewIfNeeded()
    const top = await title.boundingBox()
    const body = await page.getByText(minutes, { exact: true }).boundingBox()
    await capture("meeting", page, { x: top.x, y: top.y, width: top.width, height: body.y + body.height - top.y + 10 })
    await capture("action", page.getByTestId("meeting-work").locator("li").filter({ hasText: action }))
    await page.setViewportSize({ width: 1280, height: 800 })
    const review = `/activity-review?lab=${fixture.lab.id}&project=${project.id}`
    await page.goto(review)
    const panel = page.locator("main.review")
    await expect(panel.locator("tbody tr")).toHaveCount(1)
    const occupied = panel.locator("td button[data-level]:not([data-level='0'])")
    await expect(occupied.first()).toBeVisible()
    await capture("my-week", panel)
    await occupied.last().click()
    await expect(panel.getByRole("link", { name: /细胞活力读板记录 #1 v1/ })).toBeVisible()
    await capture("sources", panel)
    await panel.getByRole("link", { name: /细胞活力读板记录 #1 v1/ }).click()
    await expect(page.getByText("孔位：C05", { exact: true })).toBeVisible()
    if (liveAI) {
      await page.goto(review)
      await page.getByTestId("review-aira-open").click()
      const assistant = page.getByTestId("review-aira-panel")
      await assistant.getByTestId("review-aira-input").fill("这段时间推进了什么，遇到了哪些困难，需要什么帮助？")
      await assistant.getByTestId("review-aira-send").click()
      const report = assistant.locator('[aria-live="polite"]')
      await expect(report).toContainText("B02", { timeout: 165000 })
      await expect(report.getByRole("link", { name: /C-17 是否进入复测|B02 读板文件/ }).first()).toBeVisible()
      await capture("aira-report", report)
      const meetingLink = report.getByRole("link", { name: /C-17 是否进入复测/ }).first()
      if (await meetingLink.isVisible()) {
        await meetingLink.click()
      }
      else {
        await report.getByRole("link", { name: /B02 读板文件尚未找回/ }).first().click()
        await page.getByRole("link", { name: /C-17 是否进入复测/ }).first().click()
      }
      await expect(page.getByRole("heading", { name: meetingTitle, exact: true })).toBeVisible()
    }
    await faculty.page.goto(`${review}&team=1`)
    const teamPanel = faculty.page.locator("main.review")
    await expect(teamPanel.locator("tbody tr")).toHaveCount(2)
    await expect(teamPanel.getByRole("button", { name: "林同学", exact: true })).toBeVisible()
    await expect(teamPanel.getByRole("button", { name: "陈教授", exact: true })).toBeVisible()
    await capture("team-week", teamPanel, undefined, faculty.page)
    if (liveAI) {
      await page.goto(protocolPath)
      await expect(page.getByRole("button", { name: "新增记录", exact: true }).first()).toBeVisible()
      await page.getByTestId("header-aira").click()
      const assistant = page.getByTestId("context-aira")
      const input = assistant.getByTestId("chat-input").locator("[contenteditable=true]")
      await input.fill("C05 为 7800 RLU，空白为 1000，溶剂对照为 11000。样品和溶剂对照都要扣除同一空白。请计算 (7800-1000)/(11000-1000)，用一句中文列出两个净信号和百分数。")
      const response = page.waitForResponse(r => r.url().endsWith("/chats/qa/message"), { timeout: 90000 })
      await input.press("Enter")
      const reply = await response
      assert.ok(reply.ok(), `Protocol Q&A returned ${reply.status()}`)
      await reply.finished()
      await expect(assistant).toContainText(/68(?:\.0+)?\s*[%％]/)
      await page.locator(".aira-resize-handle:visible").press("End")
      await page.setViewportSize({ width: 1280, height: 650 })
      await capture("aira-check", assistant)
    }
    console.info(`C-17 teaching project: ${uid}`)
    await mkdir(output, { recursive: true })
    for (const file of await readdir(staging))
      await copyFile(join(staging, file), new URL(file, output))
  }
  finally {
    await rm(staging, { recursive: true, force: true })
    await browser.close()
    await client.dispose()
  }
}

captureWeeklyReview().catch((error) => {
  console.error(error)
  process.exitCode = 1
})
