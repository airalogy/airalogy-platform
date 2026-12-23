import { expect, test } from "@playwright/test"
import { loadFixtures, mockAIEnabled } from "./fixtures"

test("a standalone chat request opens a task brief once, without creating or starting a task", async ({ page }) => {
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  let release!: () => void
  const capabilities = new Promise<void>((resolve) => {
    release = resolve
  })
  await page.route("**/api/organizations/uid/*/ai-capabilities", async (route) => {
    await capabilities
    await route.fallback()
  })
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
  const submit = page.getByTestId("chat-submit")
  if (await submit.isEnabled()) {
    try {
      await submit.click()
    }
    finally {
      release()
    }
  }
  else {
    release()
    await submit.click()
  }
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
  await expect(page).toHaveURL(/\/members\?view=activity/)
  expect(modelRequests).toEqual([])
})

test("the project team and member links share the heatmap within the current project", async ({ page }) => {
  const { project } = await loadFixtures()
  const path = `/orgs/${project.lab_uid}/projects/${project.uid}/members`
  const requests: Array<{ project_id: string | null }> = []
  let organizationLists = 0
  page.on("request", (request) => {
    const url = new URL(request.url()).pathname
    if (url.endsWith("/activity-review/organizations"))
      organizationLists++
    if (/\/activity-review\/(?:scope|heatmap|detail)$/.test(url))
      requests.push(request.postDataJSON())
  })
  await page.goto(path)
  const team = page.getByTestId("project-team")
  const review = page.getByTestId("project-team-activity")
  const views = page.getByTestId("team-views")
  const roster = views.getByRole("link", { name: "Member list" })
  const activity = views.getByRole("link", { name: "Activity heatmap" })
  await expect(roster).toHaveAttribute("aria-current", "page")
  await activity.click()
  await expect(activity).toHaveAttribute("aria-current", "page")
  await expect(page).toHaveURL(/\/members\?.*view=activity/)
  await expect(page.getByTestId("project-header")).toBeVisible()
  const grid = review.getByRole("table")
  await expect.poll(() => grid.locator("tbody tr").count()).toBeGreaterThan(1)
  await review.locator("button[aria-controls='review-filters']").click()
  await expect(review.getByTestId("activity-review-members")).toBeVisible()
  await expect(review.locator("#review-filters .n-select")).toHaveCount(1)
  await grid.locator("button.cell").first().click()
  await expect(review.locator("#review-day")).toBeVisible()
  await page.goBack()
  const memberLink = team.locator("a[href*='view=activity'][href*='member=']").first()
  const person = new URL((await memberLink.getAttribute("href"))!, page.url()).searchParams.get("member")
  const loaded = page.waitForResponse("**/activity-review/heatmap")
  await memberLink.click()
  expect((await loaded).request().postDataJSON().members).toEqual([person])
  const deepLink = new URL(page.url())
  deepLink.searchParams.set("project", "another-project")
  deepLink.searchParams.set("lab", "another-organization")
  await page.goto(deepLink.href)
  await expect(grid.locator("tbody tr")).toHaveCount(1)
  await roster.click()
  await expect(roster).toHaveAttribute("aria-current", "page")
  await expect(team).toBeVisible()
  expect(organizationLists).toBe(0)
  expect(requests.length).toBeGreaterThan(0)
  expect(requests.every(request => request.project_id === project.id)).toBe(true)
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
  await page.getByTestId("review-aira-open").click()
  const form = page.getByTestId("review-aira-panel").locator("form")
  await form.locator("textarea").fill("How did Alex do last month?")
  await form.getByRole("checkbox", { name: "Use the scope in my question" }).click()
  await page.getByTestId("review-aira-send").click()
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
  await form.getByRole("checkbox", { name: "Use the scope in my question" }).click()
  await page.getByTestId("review-aira-send").click()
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
  await expect(page).toHaveURL(/\/members\?view=activity/)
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
  await page.getByTestId("review-aira-open").click()
  await page.getByTestId("review-askProgress").click()
  await page.getByTestId("review-aira-send").click()
  const report = page.locator("[aria-live=polite]").filter({ hasText: "Coordinate the shared schedule." }).last()
  await expect(report.locator("h3")).toHaveCount(3)
  await expect(report.getByRole("heading", { name: "Alpha", exact: true })).toBeVisible()
  await expect(report.getByRole("heading", { name: "Beta", exact: true })).toBeVisible()
  await expect(report.getByText("Coordinate the shared schedule.", { exact: false }).last()).toBeVisible()
})

test("a long activity window scrolls inside the calendar and clears the day when paging", async ({ page }) => {
  const { lab } = await loadFixtures()
  const api = "**/api/aira/skills/activity-review/"
  await page.route(`${api}heatmap`, route => route.fulfill({ json: [] }))
  await page.route(`${api}detail`, route => route.fulfill({ json: { items: [], has_more: false } }))
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto(`/activity-review?lab=${lab.id}`)
  const review = page.locator("main.review")
  const filters = review.locator("button[aria-controls='review-filters']")
  await expect(review.locator("button.cell")).toHaveCount(7)
  await expect(filters).toHaveAttribute("aria-expanded", "false")
  await review.locator("[data-period=custom]").click()
  const dates = review.locator("input[type=date]")
  await dates.first().fill("2025-01-01")
  await dates.last().fill("2025-02-01")
  const cells = review.locator("button.cell")
  await expect(cells).toHaveCount(31)
  await cells.last().focus()
  await page.keyboard.press("Enter")
  await expect(cells.last()).toHaveAttribute("aria-pressed", "true")
  await expect(review.locator(".day-detail")).toContainText("2025-01-31")
  expect(await review.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true)
  await review.locator(".page-days button").last().click()
  await expect(cells).toHaveCount(1)
  await expect(cells).toHaveAttribute("aria-label", /2025-02-01/)
  await expect(review.locator(".day-detail")).toHaveCount(0)
})

test("a calendar year groups member counts by month and drills down to leap day", async ({ page }) => {
  const { lab } = await loadFixtures()
  const detail: { date_from: string, date_to: string }[] = []
  const prefix = "**/api/aira/skills/activity-review/"
  await page.route(`${prefix}heatmap`, (route) => {
    const { members } = route.request().postDataJSON()
    return route.fulfill({ json: ["2024-02-01", "2024-02-29"].map(day => ({ member_id: members[0], day, count: 2 })) })
  })
  await page.route(`${prefix}detail`, (route) => {
    detail.push(route.request().postDataJSON())
    return route.fulfill({ json: { items: [], has_more: false } })
  })
  await page.goto(`/activity-review?lab=${lab.id}`)
  const review = page.locator("main.review")
  await review.locator("[data-period=custom]").click()
  const dates = review.locator("input[type=date]")
  await dates.first().fill("2024-02-01")
  await dates.last().fill("2024-02-29")
  await review.locator("[data-period=year]").click()
  const cells = review.locator("button.cell")
  await expect(cells).toHaveCount(12)
  await expect(cells.nth(1)).toHaveText("4")
  await cells.nth(1).click()
  await expect.poll(() => detail.at(-1)).toMatchObject({ date_from: "2024-02-01", date_to: "2024-02-29" })
  await review.getByRole("button", { name: "View days in this month" }).click()
  await expect(cells).toHaveCount(29)
  await cells.last().click()
  await expect.poll(() => detail.at(-1)).toMatchObject({ date_from: "2024-02-29", date_to: "2024-02-29" })
  await review.locator(".period-navigation button").first().click()
  await expect(cells).toHaveCount(31)
  await expect(cells.first()).toHaveAttribute("aria-label", /2024-01-01/)
})

test("a team question analyzes the selected scope and links the cited meeting", async ({ page }) => {
  const { project } = await loadFixtures()
  const api = "**/api/aira/skills/activity-review/"
  await page.route(`${api}scope`, async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...await response.json(), ai_enabled: true } })
  })
  const calls: string[] = []
  await page.route(`${api}interpret`, (route) => {
    calls.push("interpret")
    return route.fulfill({ status: 502 })
  })
  const href = `/orgs/${project.lab_uid}/projects/${project.uid}/meetings`
  await page.route(`${api}analyze`, (route) => {
    calls.push("analyze")
    expect(route.request().postDataJSON()).toMatchObject({ project_id: project.id, members: null, question: "What blocked us this period?" })
    return route.fulfill({ json: { reviewed: 1, total: 1, findings: [{ category: "blocker", text: "Awaiting a delivery.", sources: [{ kind: "meeting", identity: "test", day: "2026-05-03", title: "Planning meeting", href, project: project.uid, project_id: project.id, member: "Test member", relation: "attended" }] }] } })
  })
  await page.goto(`/orgs/${project.lab_uid}/projects/${project.uid}/members?view=activity&team=1`)
  const review = page.getByTestId("project-team-activity")
  await expect(review.locator("textarea")).toHaveCount(0)
  await review.getByTestId("review-aira-open").click()
  await page.getByTestId("review-aira-input").fill("What blocked us this period?")
  expect(calls).toEqual([])
  await page.getByTestId("review-aira-send").click()
  await expect(page.getByTestId("review-aira-panel").getByRole("link", { name: "Planning meeting" })).toHaveAttribute("href", /\/meetings$/)
  expect(calls).toEqual(["analyze"])
})

test("workspace chat shows localized shortcuts and readable scoped history on desktop and mobile", async ({ page }, testInfo) => {
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  const rows = [
    { id: "meeting", title: "这次组会决定了什么？", kind: "meeting", project_name: "成像项目" },
    { id: "project", title: "整理本周项目进展", kind: "project", project_name: "成像项目" },
    { id: "general", title: "怎样查找项目文献？", kind: "general" },
  ]
  await page.route("**/api/chats/history/global?*", route => route.fulfill({ json: { items: rows, has_more: false } }))
  const posts: string[] = []
  page.on("request", (request) => {
    if (request.method() === "POST" && /\/(?:chats\/|aira\/skills\/)/.test(new URL(request.url()).pathname))
      posts.push(new URL(request.url()).pathname)
  })
  await page.setViewportSize({ width: 848, height: 985 })
  await page.goto("/chat")
  const shortcuts = page.getByRole("group", { name: "Aira 快捷操作" })
  await expect(shortcuts.getByTestId("survey-from-chat")).toBeVisible()
  await expect(shortcuts.getByTestId("aira-action-activity-review")).toBeVisible()
  await expect(shortcuts.getByTestId("aira-action-activity-heatmap")).toBeVisible()
  const history = page.getByTestId("account-chat-history")
  await expect(history.getByRole("button", { name: /这次组会决定了什么.*会议.*成像项目/ })).toBeVisible()
  await expect(history.getByRole("button", { name: /整理本周项目进展.*项目.*成像项目/ })).toBeVisible()
  const docs = page.locator("summary").filter({ hasText: "在哪里看使用手册？" })
  await expect(docs).toBeVisible()
  await page.screenshot({ path: testInfo.outputPath("aira-chat-desktop.png") })
  await docs.click()
  await expect(page.getByRole("link", { name: /入门指南/ })).toHaveAttribute("href", /user-guide\//)
  await page.getByTestId("chat-input").locator("[contenteditable=true]").fill("这份未发送草稿不应成为第一条消息")
  await page.getByRole("button", { name: "新建聊天", exact: true }).click()
  await expect(page.getByTestId("chat-input").locator("[contenteditable=true]")).toHaveText("")
  expect(posts).toEqual([])
  await page.setViewportSize({ width: 390, height: 844 })
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
  await page.getByRole("button", { name: "对话历史", exact: true }).click()
  await expect(history.getByRole("button", { name: "怎样查找项目文献？" })).toBeVisible()
  await expect(page.locator(".n-drawer").getByText("新建聊天", { exact: true })).toBeVisible()
  await expect.poll(async () => Math.abs((await page.locator(".n-drawer").boundingBox())?.x ?? 100)).toBeLessThan(1)
  await page.screenshot({ path: testInfo.outputPath("aira-chat-mobile-history.png"), animations: "disabled" })
})
