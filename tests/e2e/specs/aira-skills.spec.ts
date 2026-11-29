import { expect, test } from "@playwright/test"
import { loadFixtures, mockAIEnabled } from "./fixtures"

test("a standalone chat request opens a task brief once, without creating or starting a task", async ({ page }) => {
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  let selections = 0
  let writes = 0
  await page.route("**/api/aira/skills/select", async (route) => {
    selections++
    expect(route.request().postDataJSON().scene).toBe("workspace")
    await route.fulfill({ json: { skill: "research-task-draft" } })
  })
  page.on("request", (request) => {
    if (request.method() === "POST" && /\/research-tasks(?:$|\/draft-with-aira$|\/[^/]+\/(?:start|runs)$)/.test(new URL(request.url()).pathname))
      writes++
  })
  await page.goto("/chat")
  const question = "Please help me turn this delivery question into a plan with success criteria."
  await page.locator("[contenteditable=\"true\"]").last().fill(question)
  await page.getByTestId("chat-submit").click()
  await expect(page.getByTestId("research-task-aira-question").locator("textarea")).toHaveValue(question)
  await expect(page).toHaveURL(/\/research\/tasks$/)
  expect(selections).toBe(1)
  expect(writes).toBe(0)
  await page.reload()
  await expect(page.getByTestId("research-task-aira-question")).toHaveCount(0)
  expect(selections).toBe(1)
})

test("the project shortcut retains its project and opens a draft requiring confirmation", async ({ page }) => {
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  const { project } = await loadFixtures()
  const prefix = `/orgs/${project.lab_uid}/projects/${project.uid}`
  await page.goto(`${prefix}/meetings`)
  await page.getByTestId("project-aira").click()
  const panel = page.getByTestId("project-aira-panel")
  await panel.getByTestId("aira-action-research-task-draft").click()
  await expect(page).toHaveURL(new RegExp(`${prefix}/research$`))
  await expect(page.getByTestId("research-task-aira-question").locator("textarea")).toBeVisible()
  await expect(page.getByRole("dialog").locator(".n-select").first().locator("input")).toBeDisabled()
  await expect(panel).toBeHidden()
})

test("cancelled skill selection does not redirect or send a second message", async ({ page }) => {
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  let release!: () => void
  const delayed = new Promise<void>((resolve) => {
    release = resolve
  })
  await page.route("**/api/aira/skills/select", async (route) => {
    await delayed
    await route.fulfill({ json: { skill: "research-task-draft" } }).catch(() => {})
  })
  let qa = 0
  page.on("request", (r) => {
    if (r.url().endsWith("/chats/qa/message"))
      qa++
  })
  await page.goto("/chat")
  await page.locator("[contenteditable=\"true\"]").last().fill("Please help me turn an idea into a brief.")
  const started = page.waitForRequest("**/api/aira/skills/select")
  const submit = page.getByTestId("chat-submit")
  await submit.click()
  await started
  try {
    await submit.click()
  }
  finally {
    release()
  }
  await expect(submit).toBeDisabled()
  await expect(page).toHaveURL(/\/chat(?:\?|$)/)
  expect(qa).toBe(0)
})

test("opening activity review from a project loads its heatmap without a model call", async ({ page }) => {
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  const { project } = await loadFixtures()
  const modelRequests: string[] = []
  page.on("request", (request) => {
    const path = new URL(request.url()).pathname
    if (path === "/api/aira/skills/select" || /\/activity-review\/(?:analyze|interpret)$/.test(path))
      modelRequests.push(path)
  })
  await page.goto(`/orgs/${project.lab_uid}/projects/${project.uid}/meetings`)
  await page.getByTestId("project-aira").click()
  const heatmap = page.waitForResponse(response => response.url().endsWith("/activity-review/heatmap"))
  await page.getByTestId("aira-action-activity-review").click()
  const response = await heatmap
  expect(response.ok()).toBe(true)
  expect(response.request().postDataJSON().project_id).toBe(project.id)
  await expect(page).toHaveURL(/\/activity-review\?/)
  expect(modelRequests).toEqual([])
})

test("an unrecognized selection continues the original chat", async ({ page }) => {
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  await page.route("**/api/aira/skills/select", route => route.fulfill({ json: { skill: "research-run" } }))
  await page.route("**/api/chats/qa/message", route => route.fulfill({
    status: 200,
    contentType: "text/event-stream",
    body: `data: ${JSON.stringify({ type: "message", data: { index: 0, message: { role: "assistant", content: "Original conversation reply." } } })}\n\ndata: [DONE]\n\n`,
  }))
  await page.goto("/chat")
  const question = "Please help me understand how a research question is reviewed."
  await page.locator("[contenteditable=\"true\"]").last().fill(question)
  const submitted = page.waitForRequest("**/api/chats/qa/message")
  await page.getByTestId("chat-submit").click()
  expect((await submitted).postData()).toContain(question)
  await expect(page.getByText("Original conversation reply.", { exact: true })).toBeVisible()
  await expect(page).toHaveURL(/\/chat(?:\?|$)/)
})

test("project chat carries protocol instructions into its editor and waits for confirmation", async ({ page }) => {
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  const { project } = await loadFixtures()
  const prefix = `/orgs/${project.lab_uid}/projects/${project.uid}`
  const writes: string[] = []
  page.on("request", (r) => {
    if (r.method() === "POST" && /\/editor\/protocol_generate|\/api\/protocols(?:\?|$)/.test(r.url()))
      writes.push(r.url())
  })
  await page.goto(`${prefix}/meetings`)
  await page.getByTestId("project-aira").click()
  const panel = page.getByTestId("project-aira-panel")
  await expect(panel.getByTestId("aira-action-protocol-draft")).toBeVisible()
  const question = "Draft a protocol for reviewing monthly inventory."
  await panel.locator("textarea").fill(question)
  await panel.locator("button[type=submit]").click()
  await expect(page).toHaveURL(new RegExp(`${prefix}/new/editor/`))
  await expect(page.getByTestId("ai-protocol-requirements").locator("textarea")).toHaveValue(question)
  expect(page.url()).not.toContain("inventory")
  expect(writes).toEqual([])
  await page.reload()
  await expect(page.getByTestId("ai-protocol-requirements").locator("textarea")).toHaveValue("")
  expect(writes).toEqual([])
})

test("a typed review question updates the selected period, and ambiguity requires a manual choice", async ({ page }) => {
  const { lab, project } = await loadFixtures()
  const path = "**/api/aira/skills/activity-review/"
  await page.route(`${path}scope`, async (route) => {
    const response = await route.fetch()
    const scope = await response.json()
    const members = scope.members.map((member: { name: string, username: string }, i: number) => ({ ...member, name: i < 2 ? "Alex" : member.name }))
    await route.fulfill({ response, json: { ...scope, members, ai_enabled: true } })
  })
  let ambiguous = true
  let interpretations = 0
  await page.route(`${path}interpret`, (route) => {
    interpretations++
    const { members, project_id } = route.request().postDataJSON()
    return ambiguous
      ? route.fulfill({ status: 422, json: { detail: "Select the member to review" } })
      : route.fulfill({ json: { members, project_id, date_from: "2026-05-03", date_to: "2026-05-05" } })
  })
  const analyses: Record<string, unknown>[] = []
  await page.route(`${path}analyze`, (route) => {
    analyses.push(route.request().postDataJSON())
    return route.fulfill({ json: { reviewed: 1, total: 1, findings: [{ category: "help_requested", text: "A member requested a document review.", sources: [{ kind: "work", identity: "review", day: "2026-05-03", project_id: project.id, project: project.uid, title: "Review request", href: "/my-work" }] }] } })
  })
  await page.goto(`/activity-review?lab=${lab.id}&project=${project.id}`)
  const form = page.locator("form").filter({ has: page.locator("textarea") })
  await form.locator("textarea").fill("How did Alex do last month?")
  await form.locator("button[type=submit]").click()
  await expect(page.getByRole("alert")).toBeVisible()
  expect(analyses).toHaveLength(0)
  await page.getByTestId("activity-review-members").click()
  await expect(page.locator(".n-base-select-option").filter({ hasText: "Alex · @" })).toHaveCount(2)
  await page.keyboard.press("Escape")
  await form.locator("button[type=submit]").click()
  await expect(page.getByText("A member requested a document review.", { exact: false })).toBeVisible()
  expect(analyses).toHaveLength(1)
  expect(interpretations).toBe(1)
  ambiguous = false
  await form.locator("textarea").fill("Review my work from May 3 to May 5.")
  await form.locator("button[type=submit]").click()
  await expect(page.locator("input[type=date]").first()).toHaveValue("2026-05-03")
  await expect.poll(() => analyses.length).toBe(2)
  expect(analyses[1]).toMatchObject({ project_id: project.id, date_from: "2026-05-03", date_to: "2026-05-05" })
})

test("project members can open their review when meeting drafting is unavailable", async ({ page }) => {
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  const { project } = await loadFixtures()
  await page.route("**/api/aira/skills?**", route => route.fulfill({ json: { "activity-review": {} } }))
  await page.goto(`/orgs/${project.lab_uid}/projects/${project.uid}/meetings`)
  await expect(page.getByTestId("project-aira")).toHaveCount(0)
  await page.getByTestId("header-aira").click()
  const panel = page.getByTestId("project-aira-panel")
  await expect(panel.getByTestId("aira-action-research-task-draft")).toHaveCount(0)
  await expect(panel.getByTestId("aira-action-protocol-draft")).toHaveCount(0)
  let conversations = 0
  page.on("request", (r) => {
    if (r.url().endsWith("/meetings/aira/draft"))
      conversations++
  })
  await panel.locator("textarea").fill("Hello")
  await panel.locator("button[type=submit]").click()
  await expect(panel.getByRole("alert")).toBeVisible()
  expect(conversations).toBe(0)
  await panel.getByTestId("aira-action-activity-review").click()
  await expect(page).toHaveURL(/activity-review\?/)
})

test("asking for the team heatmap shows the roster and opens daily sources without inference", async ({ page }) => {
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  const { project } = await loadFixtures()
  const calls: string[] = []
  page.on("request", (r) => {
    if (/\/skills\/select$|\/activity-review\/(?:interpret|analyze)$/.test(r.url()))
      calls.push(r.url())
  })
  await page.goto(`/orgs/${project.lab_uid}/projects/${project.uid}/meetings`)
  await page.getByTestId("project-aira").click()
  const panel = page.getByTestId("project-aira-panel")
  await panel.locator("textarea").fill("Show me the team activity heatmap")
  const loaded = page.waitForResponse("**/activity-review/heatmap")
  await panel.locator("button[type=submit]").click()
  const response = await loaded
  expect(response.request().postDataJSON()).toMatchObject({ members: null, project_id: project.id })
  const grid = page.locator("table").filter({ has: page.locator("button.cell") })
  await expect.poll(() => grid.locator("tbody tr").count()).toBeGreaterThan(1)
  const day = grid.locator("button.cell").first()
  const detail = page.waitForResponse("**/activity-review/detail")
  await day.click()
  expect((await detail).ok()).toBe(true)
  expect(calls).toEqual([])
})

test("organization findings are grouped by cited project IDs including cross-project coordination", async ({ page }) => {
  const { lab } = await loadFixtures()
  const api = "**/api/aira/skills/activity-review/"
  await page.route(`${api}scope`, async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...await response.json(), ai_enabled: true } })
  })
  await page.route(`${api}analyze`, (route) => {
    const facts = ["Alpha", "Beta"].map(project => ({ project_id: project, project, title: project, identity: project, day: "2026-05-03", kind: "work", href: "/my-work" }))
    return route.fulfill({ json: { reviewed: 2, total: 2, findings: [
      { category: "progress", text: "First project ready.", sources: [facts[0]] },
      { category: "blocker", text: "Second project waiting.", sources: [facts[1]] },
      { category: "suggestion", text: "Coordinate the shared schedule.", sources: facts },
    ] } })
  })
  await page.goto(`/activity-review?lab=${lab.id}`)
  await page.locator("form").filter({ has: page.locator("textarea") }).locator("button[type=submit]").click()
  const report = page.locator("[aria-live=polite]").filter({ hasText: "Coordinate the shared schedule." }).last()
  await expect(report.locator("h3")).toHaveCount(3)
  await expect(report.getByRole("heading", { name: "Alpha", exact: true })).toBeVisible()
  await expect(report.getByRole("heading", { name: "Beta", exact: true })).toBeVisible()
  await expect(report.getByText("Coordinate the shared schedule.", { exact: false }).last()).toBeVisible()
})
