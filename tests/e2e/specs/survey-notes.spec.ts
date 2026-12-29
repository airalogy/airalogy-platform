import { expect, type Page, test } from "@playwright/test"
import { loadFixtures, mockAIEnabled } from "./fixtures"

async function prepareResearchNote(page: Page) {
  const question = "比较两篇文章的依据"
  const answer = "请核对两篇文章的样本和统计口径。"
  const messages: string[] = []
  await page.route("**/chats/qa/message", async (route) => {
    messages.push(JSON.stringify(route.request().postDataJSON().message))
    await route.fulfill({
      contentType: "text/event-stream",
      body: [
        JSON.stringify({ type: "meta", data: { chat_id: crypto.randomUUID() } }),
        JSON.stringify({ type: "message", data: { index: 0, message: { role: "assistant", content: answer } } }),
        "[DONE]",
      ].map(data => `data: ${data}\n\n`).join(""),
    })
  })
  await page.goto("/chat")
  const shortcut = page.getByTestId("survey-from-chat")
  const input = page.getByTestId("chat-input").locator("[contenteditable=true]")
  await shortcut.click()
  await expect(input).toBeFocused()
  await expect(page.getByTestId("survey-dialog")).toHaveCount(0)
  await input.fill(question)
  await page.getByTestId("chat-submit").click()
  await expect(page.getByText(answer, { exact: true })).toBeVisible()
  expect(messages).toHaveLength(1)
  expect(messages[0]).toContain(question)
  expect(messages[0]).toContain("待核实")
  await expect(page.getByTestId("survey-prompt")).toHaveCount(0)
  await expect(shortcut).toHaveText("整理为文档")
  await shortcut.click()
}

for (const width of [1030, 390]) {
  test(`document center research shortcut uses the existing composer at ${width}px`, async ({ page }) => {
    await mockAIEnabled(page, () => true, { 1: "test-model" })
    const chinese = width === 1030
    await page.addInitScript(lang => localStorage.setItem("lang", JSON.stringify({ data: lang, expire: null })), chinese ? "zh-CN" : "en-US")
    const posts: string[] = []
    page.on("request", (r) => {
      if (r.method() === "POST" && /\/(?:chats\/qa|aira\/|research-documents)/.test(r.url()))
        posts.push(r.url())
    })
    await page.setViewportSize({ width, height: width === 1030 ? 1105 : 844 })
    await page.goto("/research-documents?tab=documents")
    await page.getByTestId("header-aira").click()
    const panel = page.getByTestId("home-aira-panel")
    const input = panel.getByTestId("chat-input").locator("[contenteditable=true]")
    const shortcut = panel.getByTestId("survey-from-chat")
    await expect(shortcut).toHaveText(chinese ? "开始调研" : "Start research")
    const url = page.url()
    await shortcut.click()
    await expect(input).toBeFocused()
    await expect(input).toHaveText("")
    await expect(panel.getByTestId("chat-submit")).toBeDisabled()
    const prompt = panel.getByTestId("survey-prompt")
    await expect(prompt).toBeInViewport({ ratio: 1 })
    await expect(prompt).toContainText(chinese ? "待核实" : "evidence")
    const question = chinese ? "如何判断试点成效？" : "How can we evaluate a pilot?"
    await input.fill(question)
    await shortcut.click()
    await expect(input).toBeFocused()
    await expect(prompt).toHaveCount(1)
    await expect(page.getByTestId("research-rail")).toHaveCount(0)
    await prompt.getByRole("button").click()
    await expect(prompt).toHaveCount(0)
    await expect(input).toHaveText(question)
    await expect(input).toBeFocused()
    expect(page.url()).toBe(url)
    expect(posts).toEqual([])
  })
}

test("project research shortcut sends one scoped question and stays in chat", async ({ page }) => {
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  const { project } = await loadFixtures()
  await page.route("**/api/aira/skills?*", route => route.fulfill({ json: { "project-question": {}, "survey-note-draft": {} } }))
  const messages: string[] = []
  const current = page.waitForResponse(r => new URL(r.url()).pathname === "/api/projects/by_uid")
  await page.goto(`/orgs/${project.lab_uid}/projects/${project.uid}/meetings`)
  const active = await (await current).json()
  expect(active.uid).toBe(project.uid)
  await page.route("**/api/meetings/aira/answer", (route) => {
    const input = route.request().postDataJSON()
    expect(input.project_id).toBe(active.id)
    messages.push(input.message)
    return route.fulfill({ json: {
      id: input.conversation_id,
      project_id: active.id,
      mode: "question",
      meeting_id: null,
      proposal: null,
      turns: [{ user: input.message, reply: "Review the trial records.", sources: [] }],
    } })
  })
  await page.getByTestId("header-aira").click()
  const panel = page.getByTestId("project-aira-panel")
  const input = panel.locator("textarea")
  const question = "What needs verification?"
  await input.fill(question)
  await panel.getByTestId("survey-from-chat").click()
  await expect(panel.getByTestId("survey-prompt")).toBeVisible()
  await expect(input).toBeFocused()
  await expect(input).toHaveValue(question)
  expect(messages).toEqual([])
  await panel.locator("button[type=submit]").click()
  await expect(panel).toContainText("Review the trial records.")
  expect(messages).toHaveLength(1)
  expect(messages[0]).toContain(question)
  const previews: Record<string, unknown>[] = []
  await page.route("**/api/aira/survey-notes/preview", (route) => {
    previews.push(route.request().postDataJSON())
    return route.fulfill({ json: { title: "Trial report", body: "## Method\n\nReview the records." } })
  })
  await input.fill("Turn this discussion into a report with references.")
  await panel.locator("button[type=submit]").click()
  await expect(panel.getByTestId("chat-document")).toContainText("Trial report")
  expect(previews[0]).toMatchObject({ project_id: active.id, chat_document: true, turn_count: 1 })
  expect(previews[0].conversation).toContain("Review the trial records.")
  expect(messages).toHaveLength(1)
  await expect(panel.getByTestId("survey-save")).toHaveCount(0)
  await expect(panel.getByTestId("survey-prompt")).toHaveCount(0)
  await expect(page.getByTestId("survey-dialog")).toHaveCount(0)
})

test("quick questions keep an unsent draft through errors and cancellation on mobile", async ({ page }) => {
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  const ui = (id: string) => page.getByTestId(id)
  const id = "00000000-0000-4000-8000-000000000380"
  await page.route(`**/api/research-documents/${id}`, route => route.fulfill({ json: {
    id,
    title: "交付计划",
    body: "计划于五月交付。",
    body_format: "aimd",
    can_edit: true,
    scope_type: "personal",
    revision: 3,
    state: "draft",
    record_data: {},
    files: [],
    tags: [],
    updated_at: "2026-10-01T12:00:00Z",
  } }))
  const sent: string[] = []
  let resume!: () => void
  const hold = new Promise<void>((resolve) => {
    resume = resolve
  })
  await page.route("**/api/aira/survey-notes/preview", async (route) => {
    const request = route.request().postDataJSON()
    expect(request).not.toHaveProperty("read_all")
    sent.push(request.instruction)
    if (sent.length === 1)
      return route.fulfill({ status: 503, json: {} })
    if (sent.length === 2)
      await hold
    return route.fulfill({ json: { title: "答复", body: "核实交付日期。" } })
  })
  await page.goto(`/research-documents?tab=documents&read=${id}&standalone=1`)
  await ui("reader-continue-survey").click()
  const panel = ui("document-writing")
  const ask = (name: string) => panel.getByRole("button", { name, exact: true })
  const draft = "先保留这句，还没写完。"
  const evidence = "哪些判断还需要补充依据？"
  const next = "建议接下来做什么？"
  await ui("writing-input").fill(draft)
  await expect(ui("read-all")).toHaveCount(0)
  await ask(evidence).click()
  await expect(panel.getByRole("alert")).toBeVisible()
  await expect(ui("writing-input")).toHaveValue(draft)
  await ask(next).click()
  await expect.poll(() => sent.length).toBe(2)
  await expect(ui("writing-send")).toBeDisabled()
  await ask("停止").click()
  resume()
  await expect(ui("writing-input")).toHaveValue(draft)
  await expect(ui("survey-answer")).toHaveCount(0)
  await ask(next).click()
  await expect(ui("survey-answer")).toHaveCount(1)
  await expect(ui("writing-input")).toHaveValue(draft)
  expect(sent).toEqual([evidence, next, next])
})

test("a streamed document answer links back to the correct section on mobile", async ({ page }) => {
  await mockAIEnabled(page, () => true)
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "clipboard", { value: {
      writeText: async (value: string) => { document.body.dataset.clip = value },
    } })
  })
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "en-US", expire: null })))
  const ui = (id: string) => page.getByTestId(id)
  const id = "00000000-0000-4000-8000-000000000379"
  const title = "Reading test"
  const text = "Test paragraphs. ".repeat(900)
  const body = `# ${title}\n\n${text}\n\n## Results\n\nValue 89\n\n## Next steps\n\n${text}`
  await page.route(`**/api/research-documents/${id}`, route => route.fulfill({ json: {
    id,
    title,
    body,
    body_format: "aimd",
    can_edit: true,
    scope_type: "personal",
    revision: 3,
    state: "draft",
    record_data: {},
    files: [],
    tags: [],
    updated_at: "2026-10-01T12:00:00Z",
  } }))
  const inputs: Record<string, unknown>[] = []
  await page.route("**/api/aira/survey-notes/preview", (route) => {
    inputs.push(route.request().postDataJSON())
    const sections = [title, "Results", "Next steps"].map((name, index) => ({ title: name, heading: index + 1, id: index + 1, complete: true }))
    const continuation = "00000000-0000-4000-8000-000000000111"
    const events = inputs.length === 3
      ? [
          { type: "data-conversation", data: { title: "Shorter", answer: "89.", body: "89.", reading: { reused: true, total: 3, completed: 0, full: false, sections: [], citations: [] } } },
        ]
      : [
          { type: "data-reading", data: { stage: "reading", completed: 1, total: 3, batch: 1, batches: 2, title: "Results" } },
          { type: "data-conversation", data: { title: "Numbers", answer: "Value 89", body: "Draft with value 89", reading: { continuation, total: 3, completed: 3, full: true, sections, citations: [2] } } },
        ]
    return route.fulfill({
      contentType: "text/event-stream",
      body: `${events.map(e => `data: ${JSON.stringify(e)}\n\n`).join("")}data: [DONE]\n\n`,
    })
  })
  await page.goto(`/research-documents?tab=documents&read=${id}&standalone=1`)
  await ui("reader-continue-survey").click()
  const question = "Summarize the main points"
  const followup = "Please read the entire document and check the results."
  await expect(ui("read-all")).toHaveCount(0)
  await ui("writing-input").fill(followup)
  await ui("document-writing").getByRole("button", { name: question, exact: true }).click()
  await expect(ui("survey-answer")).toContainText("Value 89")
  await expect(ui("writing-input")).toHaveValue(followup)
  await expect(ui("copy-answer")).toHaveAccessibleName("Copy")
  await expect(ui("copy-answer")).toHaveText("")
  await ui("copy-answer").click()
  await expect(page.locator("body")).toHaveAttribute("data-clip", "Value 89")
  await expect(ui("copy-answer")).toHaveAccessibleName("Copied")
  expect(inputs).toHaveLength(1)
  expect(inputs[0]).toMatchObject({ instruction: question, expected_revision: 3, document_id: id })
  expect(inputs[0]).not.toHaveProperty("read_all")
  await expect(ui("reading-receipt")).toContainText("Entire document read")
  await expect(ui("reading-receipt").locator("details").first()).not.toHaveAttribute("open", "")
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(ui("section-citation")).toBeHidden()
  await ui("reading-receipt").locator("summary").first().click()
  await expect(ui("section-citation")).toHaveText("Results")
  await expect(ui("section-citation")).toBeInViewport({ ratio: 1 })
  await expect(ui("add-references")).toBeInViewport({ ratio: 1 })
  await expect(ui("copy-answer")).toHaveAccessibleName("Copy")
  await expect(ui("copy-answer")).toBeInViewport({ ratio: 1 })
  await expect.poll(() => ui("document-writing").evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
  await ui("section-citation").click()
  await expect(ui("research-rail")).not.toBeVisible()
  await expect(page.locator(".reader-body").getByRole("heading", { name: "Results" })).toBeInViewport()
  await ui("reader-continue-survey").click()
  await expect(ui("survey-answer")).toHaveCount(1)
  await expect(ui("writing-input")).toHaveValue(followup)
  await ui("writing-send").click()
  await expect(ui("copy-answer")).toHaveCount(2)
  expect(inputs[1].instruction).toBe(followup)
  expect(inputs[1]).not.toHaveProperty("read_all")
  await ui("copy-answer").last().click()
  await expect(ui("copy-answer").last()).toHaveAccessibleName("Copied")
  await expect(ui("copy-answer").first()).toHaveAccessibleName("Copy")
  await ui("writing-input").fill("Just the number")
  await ui("writing-send").click()
  await expect(ui("survey-answer")).toHaveCount(3)
  expect(inputs[2].continuation).toBe("00000000-0000-4000-8000-000000000111")
  expect(inputs[2].conversation).toBe("")
  await expect(ui("reading-receipt")).toHaveCount(2)
  await expect(ui("document-writing").locator("footer details.reading-help")).toHaveCount(0)
  await ui("document-writing").getByRole("button", { name: "How reading works" }).click()
  await expect(page.getByText(/Aira uses earlier findings/)).toBeVisible()
})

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
  await expect(entry).toHaveText("Turn into document")
  await page.getByTestId("draft-materials").click()
  const transcript = page.getByTestId("draft-transcript").locator("textarea")
  await expect(transcript).toHaveValue(/https:\/\/example.org\/study/)
  await transcript.fill("Check how each group was sampled.")
  await page.getByTestId("draft-discard").click()
  expect(inputs).toHaveLength(0)
  await entry.click()
  await expect(page.getByTestId("survey-dialog")).toHaveCount(0)
  const dialog = page.getByTestId("chat-document")
  const destination = dialog.getByLabel("Save to", { exact: true })
  await expect(destination).toHaveCount(0)
  await dialog.getByTestId("draft-preview").click()
  await expect(dialog.getByTestId("survey-preview")).toContainText("Study one used two cohorts")
  expect(inputs[0].conversation).toContain("Check how each group was sampled.")
  expect(inputs[0].chat_document).toBe(true)
  expect(inputs[0].references).toEqual(["https://example.org/study"])
  expect(inputs[0].project_id).toBeUndefined()
  await dialog.getByTestId("draft-save-options").click()
  const project = destination.locator("option[value^='project:']").first()
  await expect(project).toBeAttached()
  const projectValue = await project.getAttribute("value") as string
  await destination.selectOption(projectValue)
  const created = page.waitForResponse(r => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/research-documents")
  await dialog.getByTestId("survey-save").click()
  const first = await (await created).json()
  expect(first.project_id).toBe(projectValue.slice(8))
  expect(first.body_format).toBe("aimd")
  await expect(page.getByTestId("draft-saved")).toContainText(title)
  await expect(page).toHaveURL(/\/chat/)
  await page.getByTestId("draft-editor").click()
  await expect(page).toHaveURL(new RegExp(first.id))
  await page.getByTestId("document-writing-open").click()
  const writer = page.getByTestId("document-writing")
  await writer.getByTestId("add-references").click()
  await writer.getByTestId("writing-input").fill("Compare the new cohort.")
  await writer.getByTestId("survey-references").locator("textarea").fill("Second study | A new observation.")
  await writer.getByTestId("writing-send").click()
  await expect(writer.getByTestId("survey-answer")).toContainText("A new observation.")
  await writer.getByTestId("review-note").click()
  await expect(writer.getByTestId("survey-preview")).toContainText("A new observation.")
  expect(inputs[1].document_id).toBe(first.id)
  expect(inputs[1].expected_revision).toBe(first.revision)
  const updated = page.waitForResponse(r => r.request().method() === "PUT" && new URL(r.url()).pathname === `/api/research-documents/${first.id}/editing-draft`)
  await writer.getByTestId("survey-save").click()
  const response = await updated
  expect(response.ok()).toBeTruthy()
  expect(response.request().postDataJSON().content.body).toBe(`${first.body}\n\n## Follow-up\n\n    A new observation. [1]\n\n[1] Second study\n`)
  const shared = await page.request.get(`/api/research-documents/${first.id}`, { headers: { "Auth-Token": response.request().headers()["auth-token"] } })
  expect((await shared.json()).body).toBe(first.body)
  await page.reload()
  await expect(page.getByTestId("document-writing-open")).toBeVisible()
  await page.goto(`/research-documents?tab=documents&read=${first.id}&standalone=1`)
  await expect(page.getByTestId("document-reader-title")).toHaveText(title)
  await expect(page.getByTestId("document-meta")).toHaveCount(0)
  await page.getByTestId("document-info").click()
  await expect(page.getByTestId("document-meta")).toContainText("v1")
  await page.getByTestId("document-info").click()
  await page.getByTestId("reader-continue-survey").click()
  await writer.getByTestId("writing-input").fill("What is missing?")
  await writer.getByTestId("writing-send").click()
  await expect(writer.getByTestId("survey-answer")).toHaveCount(1)
  await page.setViewportSize({ width: 390, height: 844 })
  const rail = page.getByTestId("research-rail")
  await rail.getByRole("button", { name: "Close", exact: true }).click()
  await expect(rail).not.toBeVisible()
  await page.getByTestId("reader-continue-survey").click()
  await expect(writer.getByTestId("survey-answer")).toContainText("A new observation.")
  await writer.getByTestId("writing-input").fill("And what else?")
  await writer.getByTestId("writing-send").click()
  await expect(writer.getByTestId("survey-answer")).toHaveCount(2)
  expect(inputs[3].conversation).toContain("What is missing?")
  expect(inputs[3].conversation).toContain("A new observation.")
  expect(inputs[3].edit_token).toBeUndefined()
  expect(inputs[3].conversational).toBe(true)
  await expect(writer.getByTestId("survey-save")).toHaveCount(0)
  await writer.getByTestId("review-note").last().click()
  const draftSaved = page.waitForResponse(r => r.request().method() === "PUT" && r.url().endsWith(`/research-documents/${first.id}/editing-draft`))
  await writer.getByTestId("survey-save").click()
  const draft = await draftSaved
  expect(draft.ok()).toBeTruthy()
  expect(draft.request().postDataJSON().content.body).toMatch(/^### Findings[\s\S]+## Follow-up[\s\S]+## Follow-up/)
  expect(draft.request().postDataJSON().token).toBeTruthy()
  await expect(page.getByTestId("document-writing-open")).toBeVisible()
  const unchanged = await page.request.get(`/api/research-documents/${first.id}`, { headers: { "Auth-Token": draft.request().headers()["auth-token"] } })
  expect((await unchanged.json()).body).toBe(first.body)
})

test("dismissing a personal research preview leaves the document list untouched", async ({ page }) => {
  await mockAIEnabled(page, () => true, { 1: "test-model" })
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
  await prepareResearchNote(page)
  const dialog = page.getByTestId("chat-document")
  await dialog.getByTestId("draft-preview").click()
  await expect(dialog.getByTestId("survey-preview")).toContainText("待核实")
  await page.getByTestId("chat-input").locator("[contenteditable=true]").fill("请把问题缩小到成像质量。")
  await page.getByTestId("chat-submit").click()
  await expect(dialog.getByTestId("survey-preview")).toContainText("继续查找原文")
  await page.getByTestId("pause-draft").click()
  await expect(dialog).toBeVisible()
  await dialog.getByRole("button", { name: "继续修改" }).click()
  await expect(page.getByTestId("pause-draft")).toBeVisible()
  await dialog.getByTestId("draft-discard").click()
  await expect(dialog).toHaveCount(0)
  expect(writes).toBe(0)
})

test("an author can save a personal note and retry an unacknowledged creation without duplicating it", async ({ page }) => {
  await mockAIEnabled(page, () => true, { 1: "test-model" })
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
  await prepareResearchNote(page)
  const dialog = page.getByTestId("chat-document")
  await dialog.getByText("1 份参考资料", { exact: true }).click()
  await expect(dialog.getByText("一组按样本计数。", { exact: true })).toBeVisible()
  await dialog.getByTestId("draft-save-options").click()
  await dialog.getByTestId("survey-save").click()
  await expect(dialog.getByRole("alert")).toBeVisible()
  await dialog.getByTestId("survey-save").click()
  await expect(page.getByTestId("draft-saved")).toContainText("我的阅读笔记")
  await expect(page).toHaveURL(/\/chat/)
  expect(createdIds).toHaveLength(2)
  expect(createdIds[0]).toBe(createdIds[1])
})

test("workspace document requests stay in the composer, can stop, and only send retained materials", async ({ page }) => {
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "en-US", expire: null })))
  const calls: Record<string, unknown>[] = []
  let release!: () => void
  const gate = new Promise<void>(resolve => release = resolve)
  await page.route("**/api/aira/survey-notes/preview", async (route) => {
    calls.push(route.request().postDataJSON())
    if (calls.length === 1)
      await gate
    await route.fulfill({
      contentType: "text/event-stream",
      body: `${[
        { type: "data-progress", data: { stage: "composing" } },
        { type: "data-context", data: { model: "test-model", capacity: 16000, input: 320 } },
        { type: "data-conversation", data: { title: "Weekly update", body: "## Progress\n\nReviewed." } },
      ].map(event => `data: ${JSON.stringify(event)}\n\n`).join("")}data: [DONE]\n\n`,
    })
  })
  await page.goto("/research-documents?tab=documents")
  await page.getByTestId("header-aira").click()
  const panel = page.getByTestId("home-aira-panel")
  const composer = panel.getByTestId("chat-input").locator("[contenteditable=true]")
  const url = page.url()
  await composer.fill("Write a weekly report based on the review.")
  await panel.getByTestId("chat-submit").click()
  await expect.poll(() => calls.length).toBe(1)
  await panel.getByTestId("draft-stop").click()
  release()
  await expect(panel.getByTestId("draft-preview")).toHaveCount(0)
  await panel.getByTestId("survey-generate").click()
  await expect(panel.getByTestId("chat-document")).toContainText("Weekly update")
  await expect(panel.getByTestId("chat-document").locator("select")).toHaveCount(0)
  await composer.focus()
  await composer.press("@")
  await panel.getByTestId("survey-references").locator("textarea").fill("Minutes | Review on Wednesday.")
  await composer.fill("Add the date.")
  await panel.getByTestId("chat-submit").click()
  await expect.poll(() => calls.length).toBe(3)
  expect(calls[2].references).toEqual(["Minutes | Review on Wednesday."])
  expect(calls[2].previous_draft).toContain("Progress")
  await expect(panel.getByTestId("draft-save-options")).toBeVisible()
  expect(await panel.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true)
  expect(page.url()).toBe(url)
})
