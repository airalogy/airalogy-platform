import type { Page } from "@playwright/test"
import { Buffer } from "node:buffer"
import { randomUUID } from "node:crypto"
import { readFile } from "node:fs/promises"
import { createRequire } from "node:module"
import { expect, test } from "@playwright/test"
import { loadFixtures } from "./fixtures"

const chart = `\`\`\`mermaid
gantt
    title 近期产品路线图
    dateFormat YYYY-MM-DD
    axisFormat %m/%d
    tickInterval 1day
    todayMarker off
    section 需求评审
    工作实例整理 :done, examples, 2026-12-25, 4d
    功能核查 :review, after examples, 3d
    section 里程碑
    周会评审 :milestone, 2026-12-31, 0d
\`\`\``
const python = "\n\n```python\nprint('保留代码')\n```"

async function signIn(page: Page) {
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  const login = await page.request.post("/api/signin_by_email", { data: {
    email: process.env.E2E_OWNER_EMAIL || "dev.owner@airalogy.dev",
    password: process.env.E2E_OWNER_PASSWORD || "AiralogyDev123!",
  } })
  const { user, token } = await login.json()
  return { headers: { "Auth-Token": token }, user }
}

async function createChartProject(page: Page, headers: Record<string, string>) {
  const single = process.env.E2E_DEPLOYMENT_MODE === "single_organization"
  const { lab } = single ? await (await page.request.get("/api/instance")).json() : await loadFixtures()
  const uid = `charts_${randomUUID().slice(0, 8)}`
  const project = await page.request.post("/api/projects", { headers, data: { lab_id: lab.id, uid, name: "Diagram review", type: 1 } })
  expect(project.ok(), await project.text()).toBeTruthy()
  const path = single ? `/projects/${uid}` : `/orgs/${lab.uid}/projects/${uid}`
  return { id: (await project.json()).id, path }
}

async function readDocument(page: Page, body_format: "md" | "aimd", suffix = "") {
  const { headers } = await signIn(page)
  const title = `Mermaid ${randomUUID()}`
  const response = await page.request.post("/api/research-documents", { headers, data: {
    id: randomUUID(),
    scope_type: "personal",
    title,
    body_format,
    body: `读数 {{var|reading: int}}\n\n${chart}${python}${suffix}`,
    ...(body_format === "aimd" && { record_data: { var: { reading: 42 } } }),
  } })
  expect(response.ok(), await response.text()).toBeTruthy()
  const doc = await response.json()
  expect(doc.body_format).toBe("aimd")
  await page.goto(`/research-documents?read=${doc.id}`)
  await expect(page.getByTestId("document-reader-title")).toHaveText(title)
  await expect(page.getByTestId("document-reader").locator("pre").filter({ hasText: "保留代码" })).toBeVisible()
  return async () => (await page.request.get(`/api/research-documents/${doc.id}`, { headers })).json()
}

test("Markdown keeps literal fields, isolates bad diagrams and exports Chinese charts", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 940 })
  await readDocument(page, "md", "\n\n```mermaid\nnot a diagram\n```\n\n```mermaid\nflowchart LR\n A[整理] --> B[评审]\n```")
  const reader = page.getByTestId("document-reader")
  await expect(reader).toContainText("{{var|reading: int}}")
  await expect(reader.getByRole("status").filter({ hasText: "图表无法显示" })).toBeVisible()
  await expect(reader.locator(".aimd-mermaid img")).toHaveCount(2)
  await expect(reader.locator(".aimd-mermaid pre")).toHaveText(["not a diagram"])
  const gantt = reader.locator(".aimd-mermaid").first()
  await expect(gantt.getByRole("img", { name: "近期产品路线图" })).toBeVisible()
  for (const format of ["SVG", "PNG"]) {
    const [file] = await Promise.all([
      page.waitForEvent("download"),
      gantt.getByRole(format === "SVG" ? "link" : "button", { name: new RegExp(format) }).click(),
    ])
    const data = await readFile(await file.path())
    if (format === "SVG") {
      expect(data.toString()).toContain("工作实例整理")
      expect(data.toString()).toContain("周会评审")
    }
    else {
      expect(data.subarray(1, 4).toString()).toBe("PNG")
      expect(data.length).toBeGreaterThan(1024)
    }
  }
})

test("AIMD shows Chinese Gantt on mobile and keeps the original fence and recorded field across editing modes", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  const reread = await readDocument(page, "aimd")
  const image = page.locator(".aimd-mermaid img")
  await expect(image).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
  const viewport = page.locator(".aimd-mermaid__viewport")
  const fits = () => viewport.evaluate(el => el.scrollWidth <= el.clientWidth + 1)
  await expect.poll(fits).toBeTruthy()
  await page.getByRole("button", { name: "查看原始尺寸" }).click()
  expect(await fits()).toBeFalsy()
  await page.getByRole("button", { name: "适应宽度" }).click()
  expect(await fits()).toBeTruthy()
  await expect(page.locator("pre[data-language=mermaid]")).toBeHidden()
  await page.getByTestId("document-open-editor").click()
  await expect(image).toBeVisible()
  await expect(page.locator("pre[data-language=mermaid]")).toBeHidden()
  await expect(page.locator("pre").filter({ hasText: "保留代码" })).toBeVisible()
  const frame = page.locator(".aimd-diagram-editor").first()
  await expect(frame.locator(".aimd-diagram-caption")).toHaveText("甘特图")
  const editDiagram = frame.locator("summary")
  await expect(editDiagram).toHaveText("编辑图表")
  await editDiagram.click()
  await expect(page.locator("pre[data-language=mermaid]")).toBeVisible()
  await expect(editDiagram).toHaveText("收起源码")
  await expect(frame.locator(".aimd-mermaid img")).toBeVisible()
  await editDiagram.press("Enter")
  await expect(frame.locator("pre")).toBeHidden()
  await expect(editDiagram).toHaveText("编辑图表")
  await editDiagram.click()
  const reading = page.locator('[data-rec-focus-key="var:reading"]')
  await expect(reading).toBeEditable()
  await expect(reading).toHaveValue("42")
  await expect(image).toBeVisible()
  const toolbar = page.locator(".aimd-editor-toolbar-toggle:visible")
  await expect(toolbar).toHaveAttribute("aria-expanded", "false")
  await toolbar.click()
  await expect(toolbar).toHaveAttribute("aria-expanded", "true")
  await expect(reading).toHaveValue("42")
  await page.getByTestId("document-source-mode").click()
  await expect(page.locator(".monaco-editor:visible").first()).toBeVisible()
  await expect(toolbar).toHaveAttribute("aria-expanded", "true")
  await toolbar.click()
  await page.getByRole("button", { name: "可视化", exact: true }).click()
  await expect(toolbar).toHaveAttribute("aria-expanded", "false")
  await expect(image).toBeVisible()
  await expect(reading).toHaveValue("42")
  const code = page.locator("pre[data-language=mermaid] code")
  if (!await code.isVisible())
    await editDiagram.click()
  await code.click()
  await code.evaluate((el) => {
    const range = document.createRange()
    const text = el.firstChild!
    const position = text.textContent!.indexOf("近期产品路线图")
    range.setStart(text, position)
    range.setEnd(text, position + "近期产品路线图".length)
    const selection = window.getSelection()!
    selection.removeAllRanges()
    selection.addRange(range)
  })
  await page.keyboard.insertText("新版路线图")
  await expect(image).toHaveAttribute("alt", "新版路线图")
  await expect.poll(async () => (await reread()).body).toContain(chart.replace("近期产品路线图", "新版路线图"))
  const doc = await reread()
  expect(doc.record_data.var.reading).toBe(42)
  const [file] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: /\.aimd$/ }).click(),
  ])
  expect(await readFile(await file.path(), "utf8")).toBe(doc.body)
  await page.locator('input[accept=".md,.aimd"]').setInputFiles({
    name: "替换.md",
    mimeType: "text/markdown",
    buffer: Buffer.from("新正文"),
  })
  await expect(page.getByTestId("document-error")).toContainText("已有填写记录")
  await expect(reading).toHaveValue("42")
  await expect(image).toHaveAttribute("alt", "新版路线图")
  expect((await reread()).revision).toBe(doc.revision)
  await page.getByTestId("document-finish").click()
  await expect(page.getByTestId("document-reader")).toBeVisible()
  await expect(image).toHaveAttribute("alt", "新版路线图")
  await expect(editDiagram).toHaveCount(0)
  await expect(code).toBeHidden()
  expect((await reread()).revision).toBe(doc.revision)
})

test("meeting minutes retain the chart for each saved revision", async ({ page }) => {
  const { headers, user } = await signIn(page)
  const project = await createChartProject(page, headers)
  const content = {
    title: "评审排期",
    status: "held",
    visibility: "project",
    occurred_at: new Date().toISOString(),
    time_precision: "datetime",
    participants: [{ user_id: user.id, attendance: "attended" }],
  }
  const id = randomUUID()
  const first = await page.request.post("/api/meetings", { headers, data: {
    ...content,
    project_id: project.id,
    id,
    body: chart,
    body_format: "md",
  } })
  expect(first.ok(), await first.text()).toBeTruthy()
  const second = await page.request.put(`/api/meetings/${id}`, { headers, data: {
    ...content,
    expected_revision: 1,
    body: chart.replace("近期产品路线图", "修订后的排期"),
    body_format: "aimd",
  } })
  expect(second.ok(), await second.text()).toBeTruthy()
  await page.goto(`${project.path}/meetings?meeting=${id}`)
  await expect(page.getByRole("img", { name: "修订后的排期" })).toBeVisible()
  await page.getByText("修改历史", { exact: true }).click()
  await expect(page.getByRole("img", { name: "近期产品路线图" })).toBeVisible()
  await expect(page.locator("article").filter({ hasText: "v1 ·" }).locator("details pre")).toHaveText(chart)
})

test("one diagram follows the Protocol through reading, recording and the saved report", async ({ page }) => {
  test.setTimeout(120_000)
  const { headers } = await signIn(page)
  const project = await createChartProject(page, headers)
  const { zipSync, strToU8 } = createRequire(new URL("../../../apps/web/package.json", import.meta.url))("fflate")
  const buffer = Buffer.from(zipSync({
    "protocol.aimd": strToU8(`# 计划验收\n\n${chart}\n\n读数 {{var|reading: int}}\n`),
    "protocol.toml": strToU8('[airalogy_protocol]\nid="schedule"\nname="Schedule"\nversion="0.1.0"\n'),
  }))
  const uploaded = await page.request.post("/api/protocols", { headers, multipart: {
    project_id: project.id,
    file: { name: "schedule.zip", mimeType: "application/zip", buffer },
  } })
  expect(uploaded.ok(), await uploaded.text()).toBeTruthy()
  const { data: protocol } = await uploaded.json()
  const path = `${project.path}/protocols/${protocol.uid}`
  const diagram = page.getByRole("img", { name: "近期产品路线图", exact: true })
  await page.goto(`${path}/protocol`)
  await expect(diagram).toBeVisible()
  await expect(page.locator("[data-rec-focus-key]")).toHaveCount(0)
  await page.goto(`${path}/add`)
  await expect(diagram).toBeVisible()
  await page.locator("#form-research_variable-reading input").fill("42")
  await page.getByRole("button", { name: "提交", exact: true }).click()
  const dialog = page.getByRole("dialog")
  const save = dialog.getByRole("button", { name: "提交 Record", exact: true })
  await expect(save).toBeVisible()
  await save.click()
  await dialog.getByRole("button", { name: "查看已保存记录", exact: true }).click()
  await expect(page).toHaveURL(/\/record\/[^/]+\/v1$/)
  await page.reload()
  await expect(diagram).toBeVisible()
  await expect(page.getByText("42", { exact: true }).first()).toBeVisible()
  await expect(page.getByTestId("record-main-content").locator("input[data-rec-focus-key]")).toHaveCount(0)
})

test("import Markdown locally, save AIMD and download the exact protected source", async ({ page }) => {
  const { headers } = await signIn(page)
  const id = randomUUID()
  const result = await page.request.post("/api/research-documents", {
    headers,
    data: { id, scope_type: "personal", title: "排期.md", body: "" },
  })
  expect(result.ok()).toBeTruthy()
  await page.goto(`/research-documents/${id}`)
  const editor = page.getByTestId("research-document-editor")
  const source = `字段示例 {{var|reading: int}}\n\n${chart}\n`
  const expected = source.replace("{{var|reading: int}}", "`{{var|reading: int}}`")
  const save = page.waitForResponse(r => r.url().endsWith(`/research-documents/${id}`) && r.request().method() === "PUT")
  await editor.locator('input[accept=".md,.aimd"]').setInputFiles({ name: "排期.MD", mimeType: "text/markdown", buffer: Buffer.from(source) })
  expect(await (await save).json()).toMatchObject({ body_format: "aimd", body: expected })
  await page.reload()
  await expect(editor.locator(".ProseMirror")).toContainText("{{var|reading: int}}")
  await expect(editor.getByRole("img", { name: "近期产品路线图" })).toBeVisible()
  const file = page.waitForEvent("download")
  await editor.getByRole("button", { name: /\.aimd$/ }).click()
  const downloaded = await file
  expect(downloaded.suggestedFilename()).toBe("排期.aimd")
  expect(await readFile(await downloaded.path(), "utf8")).toBe(expected)
})

test("shared document edits stay private until finished and can be discarded after reload", async ({ page }, testInfo) => {
  test.setTimeout(120000)
  const { headers } = await signIn(page)
  const project = await createChartProject(page, headers)
  const id = randomUUID()
  const path = `/api/research-documents/${id}`
  const data = { id, title: "共同计划", body: "第一版", scope_type: "project", project_id: project.id }
  const result = await page.request.post("/api/research-documents", { headers, data })
  expect(result.ok(), await result.text()).toBeTruthy()
  const read = async (suffix = "") => {
    const response = await page.request.get(path + suffix, { headers })
    expect(response.ok()).toBeTruthy()
    return response.json()
  }
  const ui = (key: string) => page.getByTestId(`document-${key}`)
  const open = () => page.goto(`/research-documents/${id}`)
  const title = ui("title").locator("textarea")
  await open()
  await expect(ui("finish")).toHaveText("退出编辑")
  await ui("finish").click()
  await expect(ui("reader-title")).toHaveText(data.title)
  expect((await read("/editing-draft")).draft).toBeNull()
  await open()
  await title.fill("仅作者可见的修改")
  await expect(ui("save-state")).toHaveText("个人草稿已保存")
  await expect(ui("draft-hint")).toContainText("30 天")
  await page.screenshot({ path: testInfo.outputPath("private-draft-desktop.png") })
  expect(await read()).toMatchObject({ title: data.title, revision: 1 })
  expect((await read("/revisions")).items).toHaveLength(1)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.reload()
  await expect(title).toHaveValue("仅作者可见的修改")
  await ui("cancel").click()
  await ui("keep-editing").click()
  await expect(title).toHaveValue("仅作者可见的修改")
  await title.fill("还没自动保存的修改")
  await ui("cancel").click()
  await expect(ui("discard")).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
  await page.screenshot({ animations: "disabled", path: testInfo.outputPath("private-discard-phone.png") })
  await ui("discard").click()
  await expect(ui("reader-title")).toHaveText(data.title)
  expect((await read("/editing-draft")).draft).toBeNull()
  expect(await read()).toMatchObject({ title: data.title, revision: 1 })
  await open()
  await title.fill("第二版")
  await expect(ui("save-state")).toHaveText("个人草稿已保存")
  await page.locator(".ProseMirror[contenteditable=true]").fill("正式内容")
  await ui("finish").click()
  await expect(ui("reader-title")).toHaveText("第二版")
  await expect(ui("reader")).toContainText("正式内容")
  expect(await read()).toMatchObject({ title: "第二版", revision: 2 })
  expect((await read("/editing-draft")).draft).toBeNull()
  expect((await read("/revisions")).items).toHaveLength(2)
})
