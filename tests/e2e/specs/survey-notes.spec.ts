import { expect, test } from "@playwright/test"
import { mockAIEnabled } from "./fixtures"

test("turn a saved conversation into a project note and continue it without replacing the original", async ({ page }) => {
  await mockAIEnabled(page, () => true)
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "en-US", expire: null })))
  const id = "da3e0433-dd52-4009-b34c-223ce793b2c9"
  const title = "Reading group comparison"
  await page.route("**/api/chats/history/global?**", route => route.fulfill({ json: {
    items: [{ id, kind: "general", title, updated_at: "2026-10-01T12:00:00Z" }],
    has_more: false,
  } }))
  await page.route(`**/api/chats/${id}`, async route => route.fulfill({ json: {
    id,
    title,
    type: 1,
    user_id: await page.evaluate(() => JSON.parse(localStorage.getItem("userInfo") || "{}").data.id),
    context: {},
    messages: [
      { role: "user", content: "Compare the two studies. https://example.org/study" },
      { role: "assistant", content: "Check how each group was sampled." },
    ],
    created_at: "2026-10-01T12:00:00Z",
  } }))
  const inputs: Record<string, unknown>[] = []
  await page.route("**/api/aira/survey-notes/preview", (route) => {
    inputs.push(route.request().postDataJSON())
    return route.fulfill({ json: inputs.length === 1
      ? { title, body: "### Findings with sources\n\nStudy one used two cohorts. [1]\n\n[1] First study" }
      : { title: "Follow-up", body: "    A new observation. [1]\n\n[1] Second study\n" } })
  })
  await page.goto("/chat")
  await page.getByRole("button", { name: title, exact: true }).click()
  const entry = page.getByTestId("survey-from-chat")
  await expect(entry).toHaveText("Turn chat into a research note")
  await entry.click()
  const dialog = page.getByTestId("survey-dialog")
  const destination = dialog.getByLabel("Save to", { exact: true })
  await expect(destination.locator('option[value^="project:"]').first()).toBeAttached()
  await destination.selectOption(await destination.locator('option[value^="project:"]').first().getAttribute("value") as string)
  await expect(dialog.getByTestId("survey-references").locator("textarea")).toHaveValue("https://example.org/study")
  await dialog.getByTestId("survey-references").locator("textarea").fill("First study | Two cohorts were observed.")
  await dialog.getByTestId("survey-generate").click()
  await expect(dialog.getByTestId("survey-preview")).toContainText("Study one used two cohorts")
  expect(inputs[0].conversation).toContain("Check how each group was sampled.")
  expect(inputs[0].project_id).toBeTruthy()
  const created = page.waitForResponse(r => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/research-documents")
  await dialog.getByTestId("survey-save").click()
  const first = await (await created).json()
  expect(first.project_id).toBe(inputs[0].project_id)
  expect(first.body_format).toBe("aimd")
  await expect(page).toHaveURL(new RegExp(first.id))
  await page.getByTestId("document-continue-survey").click()
  await dialog.getByTestId("survey-question").locator("textarea").fill("Compare the new cohort.")
  await dialog.getByTestId("survey-references").locator("textarea").fill("Second study | A new observation.")
  await dialog.getByTestId("survey-generate").click()
  await expect(dialog.getByTestId("survey-preview")).toContainText("A new observation.")
  expect(inputs[1].document_id).toBe(first.id)
  expect(inputs[1].expected_revision).toBe(first.revision)
  const updated = page.waitForResponse(r => r.request().method() === "PUT" && new URL(r.url()).pathname === `/api/research-documents/${first.id}`)
  await dialog.getByTestId("survey-save").click()
  const second = await (await updated).json()
  expect(second.revision).toBe(first.revision + 1)
  expect(second.body).toBe(`${first.body}\n\n## Follow-up\n\n    A new observation. [1]\n\n[1] Second study\n`)
  await page.reload()
  await expect(page.getByTestId("document-continue-survey")).toBeVisible()
})

test("dismissing a personal research preview leaves the document list untouched", async ({ page }) => {
  await mockAIEnabled(page, () => true)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  let writes = 0
  page.on("request", (r) => {
    if (r.method() === "POST" && new URL(r.url()).pathname === "/api/research-documents")
      writes++
  })
  let drafts = 0
  await page.route("**/api/aira/survey-notes/preview", (route) => {
    const data = route.request().postDataJSON()
    if (drafts++)
      expect(data.previous_draft).toContain("待核实")
    expect(data.project_id == null).toBe(true)
    return route.fulfill({ json: { title: "阅读笔记", body: drafts === 1 ? "待核实" : "继续查找原文" } })
  })
  await page.goto("/chat")
  await page.getByTestId("survey-from-chat").click()
  const dialog = page.getByTestId("survey-dialog")
  await dialog.getByTestId("survey-question").locator("textarea").fill("我该比较哪些指标？")
  await dialog.getByTestId("survey-generate").click()
  await expect(dialog.getByTestId("survey-preview")).toContainText("待核实")
  await dialog.getByRole("button", { name: "补充问题或来源" }).click()
  await dialog.getByTestId("survey-question").locator("textarea").fill("请把问题缩小到成像质量。")
  await dialog.getByTestId("survey-generate").click()
  await expect(dialog.getByTestId("survey-preview")).toContainText("继续查找原文")
  await page.keyboard.press("Escape")
  await expect(dialog).toHaveCount(0)
  expect(writes).toBe(0)
})

test("an author can save a personal note and retry an unacknowledged creation without duplicating it", async ({ page }) => {
  await mockAIEnabled(page, () => true)
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  await page.route("**/api/aira/survey-notes/preview", route => route.fulfill({ json: {
    title: "我的阅读笔记",
    body: "### 文献依据\n\n两篇文章采用不同口径。 [1]",
    sources: [{ label: "第一篇论文", excerpt: "一组按样本计数。" }],
  } }))
  const createdIds: string[] = []
  await page.route(/\/api\/research-documents$/, async (route) => {
    if (route.request().method() !== "POST")
      return route.fallback()
    const result = await route.fetch()
    expect(result.ok()).toBe(true)
    const document = await result.json()
    expect(document.scope_type).toBe("personal")
    createdIds.push(document.id)
    if (createdIds.length === 1)
      return route.abort("failed")
    return route.fulfill({ response: result })
  })
  await page.goto("/chat")
  await page.getByTestId("survey-from-chat").click()
  const dialog = page.getByTestId("survey-dialog")
  await dialog.getByTestId("survey-question").locator("textarea").fill("比较两篇论文的统计口径。")
  await dialog.getByTestId("survey-generate").click()
  await dialog.getByText("核对来源与摘录", { exact: true }).click()
  await expect(dialog.getByText("一组按样本计数。", { exact: true })).toBeVisible()
  await dialog.getByTestId("survey-save").click()
  await expect(dialog.getByRole("alert")).toBeVisible()
  await dialog.getByTestId("survey-save").click()
  await expect(page.getByTestId("document-continue-survey")).toBeVisible()
  expect(createdIds).toHaveLength(2)
  expect(createdIds[0]).toBe(createdIds[1])
})
