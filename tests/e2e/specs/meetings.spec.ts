import type { APIRequestContext } from "@playwright/test"
import { Buffer } from "node:buffer"
import { readFile } from "node:fs/promises"
import { expect, test } from "@playwright/test"
import { localDate } from "./meetings-test-date"

// Each writable journey owns its project so saved meetings, activity pages and
// named-person associations from another run cannot change its expectations.
async function createMeetingProject(api: APIRequestContext) {
  const login = await api.post("/api/signin_by_email", { data: { email: "dev.owner@airalogy.dev", password: "AiralogyDev123!" } })
  expect(login.ok()).toBeTruthy()
  const headers = { "Auth-Token": (await login.json()).token }
  const source = await api.get("/api/projects/by_uid", { headers, params: { lab_uid: "dev_lab", project_uid: "quickstart" } })
  expect(source.ok()).toBeTruthy()
  const uid = `meeting_${crypto.randomUUID().replaceAll("-", "").slice(0, 16)}`
  const created = await api.post("/api/projects", { headers, data: { lab_id: (await source.json()).lab_id, uid, name: "Synthetic meeting journey", description: "Isolated meeting and activity acceptance", type: 1 } })
  expect(created.ok(), await created.text()).toBeTruthy()
  return { path: `/labs/dev_lab/projects/${uid}`, projectId: (await created.json()).id, headers }
}

async function meetingProject(api: APIRequestContext) {
  return (await createMeetingProject(api)).path
}

test("project meeting list links the whole row, preserves booking and clears a combined search", async ({ page }, info) => {
  const { path, projectId, headers } = await createMeetingProject(page.request)
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  const rows = [
    { title: "组会 · 研究进展与下周安排", date: "2026-12-14T16:00:00Z", names: ["陈晨", "周宁", "林岚"] },
    { title: "显微成像数据复核", date: "2026-12-11T06:00:00Z", names: ["周宁", "林岚"] },
    { title: "项目协作讨论", date: "2026-12-08T02:00:00Z", names: [] },
  ]
  for (const [index, row] of rows.entries()) {
    const result = await page.request.post("/api/meetings", { headers, data: {
      id: crypto.randomUUID(),
      project_id: projectId,
      title: row.title,
      body: "会议纪要",
      body_format: "md",
      occurred_at: row.date,
      status: "held",
      time_precision: index === 0 ? "date" : "datetime",
      time_zone: "Asia/Shanghai",
      visibility: index === 1 ? "selected" : "project",
      participants: row.names.map(name => ({ name, organization: "", attendance: "attended" })),
      access: [],
    } })
    expect(result.ok(), await result.text()).toBeTruthy()
  }
  await page.goto(`${path}/meetings`)
  const items = page.getByTestId("meeting-list-item")
  await expect(items).toHaveCount(3)
  const first = items.filter({ hasText: rows[0].title }).getByRole("link")
  await expect(first.locator("time")).toContainText("15")
  await expect(first).not.toContainText(/\d{2}:\d{2}/)
  await expect(first).toContainText("陈晨")
  await expect(first).toContainText("项目成员可见")
  await expect(items.filter({ hasText: rows[1].title })).toContainText("仅指定成员可见")
  await expect(items.filter({ hasText: rows[1].title })).toContainText("14:00")
  await expect(items.filter({ hasText: rows[2].title })).toContainText("参会人员待补充")
  const timeline = page.getByTestId("meetings-page").getByRole("link", { name: "会议时间线", exact: true })
  await expect(timeline).toHaveAttribute("href", new RegExp(`project=${projectId}`))
  for (const width of [1440, 848, 390, 320]) {
    await page.setViewportSize({ width, height: 900 })
    await expect(page.getByTestId("meeting-book")).toBeVisible()
    await expect(page.getByTestId("meeting-new")).toBeVisible()
    await expect(timeline).toBeVisible()
    await expect(first).toBeVisible()
    const month = first.locator("time span")
    expect(await month.evaluate(el => el.clientHeight <= Number.parseFloat(getComputedStyle(el).lineHeight) + 1)).toBeTruthy()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
    await page.screenshot({ path: info.outputPath(`meeting-list-${width}.png`) })
  }
  const query = page.getByTestId("meeting-search").locator("input")
  await query.fill("组会")
  await query.press("Enter")
  await expect(items).toHaveCount(1)
  await page.getByTestId("meeting-filters-toggle").click()
  const start = page.getByLabel("开始日期")
  await start.fill("2099-01-01")
  const reset = page.getByRole("button", { name: "清除搜索和筛选" })
  await expect(reset).toBeVisible()
  await page.screenshot({ path: info.outputPath("meeting-empty-320.png") })
  await reset.click()
  await expect(query).toHaveValue("")
  await expect(start).toHaveValue("")
  await expect(items).toHaveCount(3)
  await first.focus()
  await page.keyboard.press("Enter")
  await expect(page.getByTestId("meeting-reading").getByRole("heading", { name: rows[0].title, exact: true })).toBeVisible()
})

test("meeting follow-ups omit an empty project filter and persist a personal task", async ({ page }, testInfo) => {
  const { path, projectId, headers } = await createMeetingProject(page.request)
  const meetingId = crypto.randomUUID()
  const title = "产品协作周会"
  const body = [
    "# 产品协作周会会议纪要",
    "",
    "## 本周进展",
    "团队完成了第一轮体验测试，整理了客户对移动端的反馈。",
    "",
    "## 会后安排",
    "下次例会前汇总试用意见，并与设计同事核对修改后的交互。",
  ].join("\n")
  const meeting = await page.request.post("/api/meetings", { headers, data: {
    id: meetingId,
    project_id: projectId,
    title,
    body,
    body_format: "md",
    occurred_at: "2026-12-02T02:00:00Z",
    status: "held",
    time_precision: "date",
    time_zone: "Asia/Shanghai",
    visibility: "project",
    participants: [{ name: "示例同事", organization: "", attendance: "attended" }],
    access: [],
  } })
  expect(meeting.ok(), await meeting.text()).toBeTruthy()
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  await page.route(`**/meeting-workspace/rooms/${meetingId}/actions`, route =>
    route.fulfill({ status: 422, contentType: "application/json", body: JSON.stringify({ detail: "Synthetic list error" }) }), { times: 1 })
  await page.goto(`${path}/meetings?meeting=${meetingId}`)
  const section = page.locator("section").filter({ has: page.getByRole("heading", { name: "会议待办", exact: true }) }).last()
  const reader = page.getByTestId("meeting-reading")
  await expect(reader.getByRole("heading", { name: title, exact: true })).toBeVisible()
  await expect(reader.getByRole("heading", { name: `${title}会议纪要`, exact: true })).toHaveCount(0)
  await expect(reader.getByRole("heading", { name: "本周进展" })).toBeVisible()
  await expect(section.getByRole("alert")).toContainText("暂时无法加载会议待办")
  await expect(section.getByText("暂无会议待办。", { exact: true })).toBeHidden()
  await section.getByRole("button", { name: "重试" }).click()
  await expect(section.getByText("暂无会议待办。", { exact: true })).toBeVisible()
  await reader.getByRole("button", { name: "录音与逐字稿" }).click()
  await expect(reader.getByRole("button", { name: "录音与逐字稿" })).toHaveAttribute("aria-pressed", "true")
  await expect(reader.getByRole("heading", { name: "本周进展" })).toBeHidden()
  await reader.getByRole("button", { name: "会议纪要" }).click()
  const downloadEvent = page.waitForEvent("download")
  await reader.getByRole("button", { name: "下载纪要" }).click()
  const download = await downloadEvent
  expect(download.suggestedFilename()).toBe(`${title}.md`)
  expect(await readFile((await download.path())!, "utf8")).toBe(body)
  await testInfo.attach("local-meeting-url", { body: page.url(), contentType: "text/plain" })
  const work = page.getByTestId("meeting-work")
  const toggleLink = work.locator("summary").filter({ hasText: "关联已有事项" })
  await toggleLink.click()
  await expect(work.getByText("项目中暂无可关联的事项。")).toBeVisible()
  await toggleLink.click()
  for (const width of [390, 848, 1440]) {
    await page.setViewportSize({ width, height: 900 })
    await expect(page.getByTestId("meeting-add-action-row")).toBeHidden()
    await expect(reader.getByRole("button", { name: "下载纪要" })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
    await page.screenshot({ path: testInfo.outputPath(`project-meeting-${width}.png`), fullPage: true })
    const options = page.waitForResponse(r => new URL(r.url()).pathname.endsWith("/options") && r.url().includes("/meeting-workspace/organizations/"))
    await section.getByRole("button", { name: "创建待办", exact: true }).click()
    const response = await options
    expect(response.ok(), await response.text()).toBeTruthy()
    expect(new URL(response.url()).searchParams.has("project_id")).toBe(false)
    const taskTitle = `核对试用反馈（${width}）`
    await section.getByLabel("待办标题").fill(taskTitle)
    await section.getByRole("button", { name: "创建待办", exact: true }).click()
    await expect(section.getByRole("link", { name: taskTitle })).toBeVisible()
    await page.reload()
    await expect(section.getByRole("link", { name: taskTitle })).toBeVisible()
    await expect(section.getByRole("alert")).toHaveCount(0)
  }
})

test("project meeting, participants, comments, shared action and activity day survive reload", async ({
  page,
}, testInfo) => {
  // This journey reloads the app across meetings, documents and activity at multiple widths.
  test.setTimeout(120_000)
  const failures: string[] = []
  page.on("pageerror", error => failures.push(error.message))
  await page.addInitScript(() =>
    localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })),
  )
  await page.goto(`${await meetingProject(page.request)}/meetings`)
  await page.getByTestId("meeting-new").click()
  const title = `Synthetic meeting ${Date.now()}`
  await page.getByTestId("meeting-title").locator("input").fill(title)
  const day = new Date()
  day.setDate(day.getDate() - 2)
  const date = localDate(day)
  await page.getByTestId("meeting-date").fill(date)
  await page.getByTestId("meeting-people").locator(".n-select").first().click()
  await page.locator(".n-base-select-option").filter({ hasText: "dev_owner" }).click()
  await page.getByRole("button", { name: "添加参会人", exact: true }).click()
  await page.getByPlaceholder("姓名（无需账号）").fill("Synthetic partner")
  await page.getByPlaceholder("单位（可选）").fill("Synthetic organization")
  await page.getByRole("button", { name: "仅在本次会议按姓名添加", exact: true }).click()
  const editor = page.getByTestId("meeting-minutes").locator("[contenteditable=\"true\"]").first()
  await expect(editor).toBeVisible()
  await editor.fill("Synthetic discussion: compare the prototype. Decision remains pending.")
  const saving = page.waitForResponse(
    r => r.url().endsWith("/api/meetings") && r.request().method() === "POST",
  )
  await page.getByTestId("meeting-save").click()
  const response = await saving
  expect(response.ok(), await response.text()).toBeTruthy()
  const meeting = await response.json()
  const headers = { "Auth-Token": (await response.request().allHeaders())["auth-token"] }
  await expect(page).toHaveURL(new RegExp(`meeting=${meeting.id}`))
  await page.reload()
  await expect(page.getByTestId("meeting-reading")).toContainText(title)
  await expect(page.getByTestId("meeting-reading")).toContainText("Decision remains pending")
  await page.getByRole("button", { name: "写意见" }).click()
  await page
    .getByTestId("meeting-comment")
    .locator("textarea")
    .fill("Synthetic participant follow-up")
  await page.getByTestId("meeting-comment-send").click()
  await expect(page.getByTestId("meeting-comments")).toContainText(
    "Synthetic participant follow-up",
  )
  await page.getByTestId("meeting-work").locator("summary").filter({ hasText: "添加行动项" }).click()
  await page.getByTestId("meeting-add-action-row").click()
  await page
    .getByTestId("meeting-action-title")
    .locator("input")
    .fill("Synthetic prototype comparison")
  const workSaved = page.waitForResponse(r =>
    r.url().endsWith(`/api/meetings/${meeting.id}/actions/batch`),
  )
  await page.getByTestId("meeting-create-action").click()
  const workResponse = await workSaved
  expect(workResponse.ok(), await workResponse.text()).toBeTruthy()
  const updated = await workResponse.json()
  expect(updated.work).toHaveLength(1)
  const workId = updated.work[0].item.id
  const canonical = new URL(page.url()).pathname.replace(/meetings$/, "")
  await page.goto(`${canonical}documents`)
  const docs = page.getByTestId("research-documents-list")
  await expect(docs.getByTestId("document-list-empty")).toBeVisible()
  const search = docs.getByRole("textbox", { name: "搜索" })
  await search.fill("Decision remains pending")
  await search.press("Enter")
  const minutes = docs.getByTestId("research-document-link").filter({ hasText: title })
  await expect(minutes).toHaveAttribute("href", `${canonical}meetings?meeting=${meeting.id}`)
  await minutes.click()
  await expect(page.getByTestId("meeting-reading")).toContainText(title)
  const noteTitle = `Handwritten notes ${meeting.id}`
  const note = await page.request.post("/api/research-documents", { headers, data: { scope_type: "project", project_id: meeting.project_id, kind: "meeting", title: noteTitle } })
  expect(note.ok(), await note.text()).toBeTruthy()
  await page.goto(`${canonical}documents`)
  const rows = docs.getByTestId("research-document-link")
  await expect(rows).toHaveCount(1)
  await rows.filter({ hasText: noteTitle }).click()
  await expect(page).toHaveURL(/read=/)
  await page.goto(`${canonical}meetings`)
  const toggle = page.getByTestId("meeting-filters-toggle")
  for (const width of [876, 390]) {
    await page.setViewportSize({ width, height: 983 })
    await expect(toggle).toHaveAttribute("aria-expanded", "false")
    await expect(page.getByLabel("开始日期")).toBeHidden()
    await toggle.click()
    await page.getByLabel("开始日期").fill("2099-01-01")
    await expect(page.getByTestId("meeting-list-item")).toHaveCount(0)
    await toggle.click()
    await expect(page.getByTestId("meeting-filter-summary")).toContainText("2099-01-01")
    await page.getByRole("button", { name: "清除筛选" }).click()
    await expect(page.getByTestId("meeting-list-item")).toContainText(title)
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
    await page.screenshot({ path: testInfo.outputPath(`meeting-search-${width}.png`) })
  }
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.getByTestId("meeting-list-item").getByRole("link").click()
  await page.getByRole("button", { name: "修改历史", exact: true }).click()
  await expect(page.getByRole("dialog")).toContainText("Decision remains pending")
  await page.keyboard.press("Escape")
  await page.goto(`${canonical}overview`)
  const activity = page.getByTestId("research-activity")
  await activity.getByTestId("activity-type").click()
  await page
    .locator(".n-base-select-option")
    .filter({ hasText: /^会议$/ })
    .click()
  await expect(activity.locator(`[data-date="${date}"]`)).toHaveAttribute("data-count", "1")
  await activity.locator(`[data-date="${date}"]`).click()
  await expect(activity.getByTestId("activity-list-title")).toContainText(date)
  await expect(activity).toContainText(title)
  const activityTime = activity.locator("time")
  await expect(activityTime).toBeVisible()
  await expect(activityTime).not.toContainText(/\d{2}:\d{2}/)
  await activity.getByRole("link", { name: title, exact: true }).click()
  await expect(page).toHaveURL(new RegExp(`meeting=${meeting.id}`))
  await expect(page.getByTestId("meeting-work")).toContainText("Synthetic prototype comparison")
  const item = await page.request.get(`/api/project-work/${workId}`, { headers })
  expect(item.ok()).toBeTruthy()
  expect((await item.json()).evidence[0].id).toBe(meeting.id)
  await expect(page.getByTestId("meeting-edit")).toBeVisible()
  await expect(page.getByTestId("meeting-save")).toHaveCount(0)
  await page.setViewportSize({ width: 390, height: 900 })
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
  ).toBeTruthy()
  await page.screenshot({ path: testInfo.outputPath("meeting-mobile.png"), fullPage: true })
  await page.goto(`${canonical}overview`)
  await expect(page.getByTestId("research-activity")).toContainText(title)
  await expect(page.locator(".n-spin-body")).toHaveCount(0)
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
  ).toBeTruthy()
  await page.screenshot({ path: testInfo.outputPath("activity-mobile.png"), fullPage: true })
  expect(failures).toEqual([])
})

test("selected meeting remains hidden from other project members until explicitly shared", async ({
  page,
  browser,
}) => {
  await page.addInitScript(() =>
    localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })),
  )
  await page.goto("/labs/dev_lab/projects/quickstart/meetings")
  await page.getByTestId("meeting-new").click()
  const title = `Synthetic restricted ${Date.now()}`
  await page.getByTestId("meeting-title").locator("input").fill(title)
  await page.getByTestId("meeting-visibility").click()
  await page.locator(".n-base-select-option").filter({ hasText: "仅指定成员可见" }).click()
  const create = page.waitForResponse(
    r => r.url().endsWith("/api/meetings") && r.request().method() === "POST",
  )
  await page.getByTestId("meeting-save").click()
  const response = await create
  expect(response.ok(), await response.text()).toBeTruthy()
  const m = await response.json()
  await expect(page).toHaveURL(new RegExp(`meeting=${m.id}`))
  const viewer = await browser.newContext({ storageState: "tests/e2e/.auth/viewer.json" })
  try {
    const other = await viewer.newPage()
    await other.addInitScript(() =>
      localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })),
    )
    await other.goto(page.url())
    await expect(other.getByTestId("meeting-error")).toBeVisible()
    await expect(other.getByTestId("meeting-title")).toHaveCount(0)
    await page.getByTestId("meeting-edit").click()
    await page.getByTestId("meeting-people").locator("summary").click()
    await page.getByTestId("meeting-access-select").click()
    await page.locator(".n-base-select-option").filter({ hasText: "dev_viewer" }).click()
    await page.getByRole("button", { name: "添加授权", exact: true }).click()
    await page.getByTestId("meeting-save").click()
    await expect(page.getByTestId("meeting-save-state")).toContainText("已保存")
    await other.reload()
    await expect(other.getByTestId("meeting-reading")).toContainText(title)
    await expect(other.getByTestId("meeting-save")).toHaveCount(0)
    await expect(other.getByTestId("meeting-comment-send")).toHaveCount(0)
  }
  finally {
    await viewer.close()
  }
})

test("meeting and two detailed actions save together, and an administrator links a named person", async ({ page }, testInfo) => {
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  await page.goto(`${await meetingProject(page.request)}/meetings`)
  await page.getByTestId("meeting-new").click()
  const title = `Synthetic batch ${Date.now()}`
  await page.getByTestId("meeting-title").locator("input").fill(title)
  await page.getByTestId("meeting-minutes").locator("[contenteditable=true]").first().fill("Synthetic **decision** remains pending.")
  await page.getByTestId("meeting-add-action-row").click()
  const first = page.getByTestId("meeting-action-row-0")
  await first.getByTestId("meeting-action-title").locator("input").fill(`${title} first`)
  await first.getByRole("button", { name: "添加姓名 / 关联账号", exact: true }).click()
  const personName = `Synthetic colleague ${Date.now()}`
  await page.getByTestId("project-person-name").locator("input").fill(personName)
  await page.getByTestId("project-person-add").click()
  await expect(first).toContainText(personName)
  await first.getByText("协作人、目标与验收条件", { exact: true }).click()
  await first.locator("textarea").first().fill("Synthetic explicit goal")
  await page.getByTestId("meeting-add-action-row").click()
  await page.getByTestId("meeting-action-row-1").getByTestId("meeting-action-title").locator("input").fill(`${title} second`)
  const saving = page.waitForResponse(r => r.url().endsWith("/api/meetings/with-actions") && r.request().method() === "POST")
  await page.getByTestId("meeting-save").click()
  const response = await saving
  expect(response.ok(), await response.text()).toBeTruthy()
  const meeting = await response.json()
  expect(meeting.work).toHaveLength(2)
  const action = meeting.work.find((w: any) => w.item.title.endsWith("first")).item
  expect(action.goal).toBe("Synthetic explicit goal")
  expect(action.assignee_person_id).toBeTruthy()
  expect(action.assignee_user_id).toBeNull()
  const canonical = new URL(page.url()).pathname.replace(/meetings$/, "")
  await expect(page.getByTestId("meeting-reading")).toContainText(title)
  await page.getByTestId("meeting-work").getByRole("link", { name: `${title} first`, exact: true }).click()
  const editor = page.getByTestId("work-editor")
  await editor.getByTestId("work-edit").click()
  await editor.getByTestId("work-assignee").getByRole("button", { name: "添加姓名 / 关联账号", exact: true }).click()
  const personRow = page.locator(".n-modal").filter({ hasText: "人员名单在项目内共享" }).locator("div.mt-3.border-t").filter({ hasText: personName })
  await personRow.getByTestId("project-person-account").click()
  await page.locator(".n-base-select-option").filter({ hasText: "dev_owner" }).click()
  await expect(page.getByRole("dialog").last()).toContainText("1 项任务")
  await page.getByRole("button", { name: "确认", exact: true }).last().click()
  await expect(personRow.getByTestId("project-person-account")).toContainText("dev_owner")
  await page.locator(".n-modal").filter({ hasText: "人员名单在项目内共享" }).getByRole("button", { name: "close", exact: true }).click()
  await page.locator(".n-drawer-header__close").click()
  await page.getByText("只看我负责的", { exact: true }).click()
  await expect(page.getByTestId("project-work")).toContainText(`${title} first`)
  await page.goto(`${canonical}overview`)
  await expect(page.getByTestId("project-description")).toBeVisible()
  await expect(page.getByTestId("research-activity")).toContainText(title)
  await expect(page.locator(".n-spin-body")).toHaveCount(0)
  const overview = page.getByTestId("overview-events")
  await expect(overview).toContainText("从会议创建了 2 项待办")
  await expect(overview.locator("li")).toHaveCount(2)
  const headers = { "Auth-Token": (await response.request().allHeaders())["auth-token"] }
  for (let n = 0; n < 3; n++) {
    const created = await page.request.post("/api/project-work", { headers, data: { id: crypto.randomUUID(), project_id: meeting.project_id, title: `Synthetic separate action ${n}` } })
    expect(created.ok(), await created.text()).toBeTruthy()
  }
  await page.reload()
  await expect(overview.locator("li")).toHaveCount(3)
  const workSummary = page.getByTestId("work-summary")
  await expect(workSummary.locator("li")).toHaveCount(3)
  const cell = page.getByTestId("activity-heatmap").locator("[data-count]:not([data-count=\"0\"])").last()
  await cell.click()
  await page.getByTestId("view-day").click()
  await expect(page.getByTestId("activity-list-title")).toContainText("当天活动")
  await expect(page.getByTestId("research-activity")).toContainText("从会议创建了 2 项待办")
  await page.goBack()
  await expect(overview.locator("li")).toHaveCount(3)
  for (const width of [755, 390, 1440]) {
    await page.setViewportSize({ width, height: 983 })
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
    const header = await page.getByTestId("project-header").boundingBox()
    expect(header!.height).toBeLessThan(145)
    await page.screenshot({ path: testInfo.outputPath(`compact-project-${width}.png`), fullPage: true })
  }
})

test("project Aira reviews a temporary meeting draft before saving minutes and actions together", async ({ page }, testInfo) => {
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  const root = await meetingProject(page.request)
  await page.route("**/api/instance", async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...await response.json(), ai_enabled: true } })
  })
  await page.route("**/api/aira/skills?*", route => route.fulfill({ json: { "project-conversation": {}, "project-question": {} } }))
  const title = "Synthetic Aira meeting"
  const draft = { title, body: "Synthetic decision to review fit.", occurred_on: null, actions: ["Check fit", "Review notes"] }
  let finishReply!: () => void
  const firstReply = new Promise<void>((resolve) => {
    finishReply = resolve
  })
  const turns: { user: string, reply: string }[] = []
  await page.route("**/api/meetings/aira/draft", async (route) => {
    const input = route.request().postDataJSON()
    expect(input.expected_turns).toBe(turns.length)
    if (!turns.length)
      await firstReply
    turns.push({ user: input.message, reply: "请核对纪要" })
    await route.fulfill({ json: { id: input.conversation_id, project_id: input.project_id, meeting_id: null, turns, proposal: draft } })
  })
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto(`${root}/records`)
  const filters = page.getByTestId("activity-type")
  expect((await filters.boundingBox())!.height).toBeLessThanOrEqual(36)
  const headerAira = page.getByTestId("header-aira")
  await expect(page.getByTestId("project-aira")).toHaveCount(0)
  await headerAira.click()
  await expect(page.getByTestId("project-aira-panel").getByRole("link", { name: /全部对话/ })).toHaveAttribute("href", "/chat")
  const panel = page.getByTestId("project-aira-panel")
  await expect(panel).toBeVisible()
  const resize = page.getByRole("separator", { name: "调整 Aira 面板宽度" })
  await resize.press("ArrowLeft")
  await expect(resize).toHaveAttribute("aria-valuenow", "396")
  await expect.poll(async () => Math.abs((await panel.boundingBox())!.width - 396)).toBeLessThanOrEqual(1)
  const avatar = panel.getByRole("heading", { name: "Aira", exact: true }).locator("svg")
  await expect(avatar).toHaveCSS("width", "24px")
  expect((await panel.boundingBox())!.x).toBeGreaterThan((await filters.boundingBox())!.x)
  await panel.getByRole("button", { name: "会议草稿" }).click()
  await panel.locator("textarea").fill("Synthetic transcript for a new meeting")
  await page.locator('.n-tabs-tab[data-name="project-work"]').click()
  await expect(panel.locator("textarea")).toHaveValue("Synthetic transcript for a new meeting")
  const requestSent = page.waitForRequest(r => r.url().endsWith("/meetings/aira/draft"))
  await panel.getByRole("button", { name: "发送" }).click()
  await requestSent
  await page.locator('.n-tabs-tab[data-name="project-meetings"]').click()
  await page.getByTestId("meeting-new").click()
  const leftTitle = page.getByTestId("meeting-title").locator("input")
  await leftTitle.fill("Synthetic meeting in progress")
  await expect(panel.getByText("Synthetic meeting in progress")).toBeVisible()
  await leftTitle.press("ArrowLeft")
  const caret = await leftTitle.evaluate(el => (el as HTMLInputElement).selectionStart)
  finishReply()
  await expect(panel.getByTestId("aira-proposal")).toContainText(title)
  await expect(leftTitle).toBeFocused()
  expect(await leftTitle.evaluate(el => (el as HTMLInputElement).selectionStart)).toBe(caret)
  await page.screenshot({ animations: "disabled", path: testInfo.outputPath("aira-desktop.png") })
  await panel.getByRole("button", { name: "核对纪要与待办" }).click()
  const leaveWarning = page.getByRole("dialog").filter({ hasText: "还有未保存的会议内容" })
  await leaveWarning.getByRole("button", { name: "取消" }).click()
  await expect(leftTitle).toHaveValue("Synthetic meeting in progress")
  await expect(panel.getByTestId("aira-proposal")).toContainText(title)
  await leftTitle.fill("")
  await panel.locator("textarea").fill("Keep the two actions")
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(panel).toBeVisible()
  await expect(avatar).toHaveCSS("height", "24px")
  expect((await panel.boundingBox())!.width).toBeGreaterThanOrEqual(385)
  await expect.poll(async () => Math.round((await panel.boundingBox())!.x)).toBe(0)
  await page.screenshot({ animations: "disabled", path: testInfo.outputPath("aira-phone.png") })
  await expect(panel.locator("textarea")).toHaveValue("Keep the two actions")
  await panel.getByRole("button", { name: "发送" }).click()
  await panel.getByRole("button", { name: "核对纪要与待办" }).click()
  await expect(page.getByTestId("meeting-title").locator("input")).toHaveValue(title)
  await expect(page.getByTestId("meeting-action-row-1")).toContainText("2")
  await expect(page.getByTestId("meeting-save")).toBeDisabled()
  await page.getByTestId("meeting-date").fill("2020-03-15")
  const saved = page.waitForResponse(r => r.url().endsWith("/api/meetings/with-actions") && r.request().method() === "POST")
  await page.getByTestId("meeting-save").click()
  const response = await saved
  expect(response.ok(), await response.text()).toBeTruthy()
  const meeting = await response.json()
  expect(meeting.work.map((link: { item: { title: string } }) => link.item.title).sort()).toEqual(draft.actions)
  await expect(page.getByTestId("meeting-reading")).toContainText(draft.body)
})

test("project team follows meetings and separates accounts from named participants", async ({ page }, testInfo) => {
  const { headers, projectId, path } = await createMeetingProject(page.request)
  const name = "Synthetic partner"
  const people = [crypto.randomUUID(), crypto.randomUUID()]
  for (const [index, id] of people.entries()) {
    const saved = await page.request.post("/api/project-people", { headers, data: {
      project_id: projectId,
      id,
      name,
      organization: `Synthetic organization ${index + 1}`,
    } })
    expect(saved.ok(), await saved.text()).toBeTruthy()
  }
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  const errors: string[] = []
  page.on("pageerror", e => errors.push(e.message))
  // Navigation depends on the resolved project permissions, including on a slow connection.
  let lookupStarted!: () => void
  const firstLookup = new Promise<void>((resolve) => {
    lookupStarted = resolve
  })
  let releaseLookup!: () => void
  const heldLookup = new Promise<void>((resolve) => {
    releaseLookup = resolve
  })
  await page.route("**/api/projects/by_uid?**", async (route) => {
    lookupStarted()
    await heldLookup
    await route.continue()
  }, { times: 1 })
  const accounts = page.getByTestId("team-accounts")
  const participants = page.getByTestId("team-participants")
  for (const width of [1440, 876, 390]) {
    await page.setViewportSize({ width, height: width === 390 ? 844 : 983 })
    await page.goto(`${path}/meetings`)
    const team = page.locator('.n-tabs-tab[data-name="project-members"]')
    if (width === 1440) {
      await firstLookup
      try {
        await expect(team).toBeHidden()
      }
      finally {
        releaseLookup()
      }
    }
    await expect(team).toHaveText("团队")
    const tabs = await page.locator(".n-tabs-tab").evaluateAll(nodes => nodes.map(node => node.getAttribute("data-name")))
    expect(tabs.slice(tabs.indexOf("project-meetings"), tabs.indexOf("project-meetings") + 2))
      .toEqual(["project-meetings", "project-members"])
    await team.click()
    await expect(page).toHaveURL(/\/members$/)
    await expect(accounts).toContainText("Dev Owner")
    await expect(accounts).not.toContainText(name)
    await expect(participants.getByText(name, { exact: true })).toHaveCount(2)
    await expect(participants).toContainText("Synthetic organization 2")
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
    await page.screenshot({ path: testInfo.outputPath(`project-team-${width}.png`) })
  }
  const direct = await page.request.get(`/api/projects/${projectId}/users`, { headers })
  expect(direct.ok()).toBeTruthy()
  const userId = (await direct.json()).users.find((u: { username: string }) => u.username === "dev_owner").id
  const linked = await page.request.put(`/api/project-people/${people[0]}`, { headers, data: {
    name,
    user_id: userId,
    expected_revision: 1,
  } })
  expect(linked.ok(), await linked.text()).toBeTruthy()
  await page.reload()
  await expect(participants.getByText(name, { exact: true })).toHaveCount(1)
  await expect(participants).toContainText("Synthetic organization 2")
  await expect(accounts.getByText("Dev Owner", { exact: true })).toHaveCount(1)
  expect(errors).toEqual([])
})

for (const width of [1440, 390]) {
  test(`weekly follow-up keeps the original work across meetings at ${width}px`, async ({ page }, testInfo) => {
    const { headers, projectId, path } = await createMeetingProject(page.request)
    await page.setViewportSize({ width, height: 900 })
    await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
    const person = crypto.randomUUID()
    const previous = crypto.randomUUID()
    const blocked = crypto.randomUUID()
    const other = crypto.randomUUID()
    const ids = [blocked, other, crypto.randomUUID(), crypto.randomUUID()]
    const personResult = await page.request.post("/api/project-people", { headers, data: { id: person, project_id: projectId, name: "测试工程师", organization: "测试单位" } })
    expect(personResult.ok(), await personResult.text()).toBeTruthy()
    const body = { title: "验证样机", state: "blocked", assignee_person_id: person, blocker: "等待样机", next_step: "收到后测试" }
    const setup = await page.request.post("/api/meetings/with-actions", { headers, data: {
      meeting: { id: previous, project_id: projectId, title: "上周研发例会", occurred_at: new Date(Date.now() - 7 * 86400000).toISOString() },
      actions: { request_id: crypto.randomUUID(), expected_revision: 1, actions: [
        { id: blocked, ...body },
        { id: other, title: "讨论接口" },
        { id: ids[2], title: "已经完成", state: "done", acceptance: "验证通过" },
        { id: ids[3], title: "已经取消", state: "cancelled" },
      ] },
    } })
    expect(setup.ok(), await setup.text()).toBeTruthy()
    await page.goto(`${path}/meetings?meeting=new`)
    await page.getByTestId("meeting-title").locator("input").fill("本周研发例会")
    await page.getByTestId("meeting-status").click()
    await page.locator(".n-base-select-option").filter({ hasText: "会前准备" }).click()
    const review = page.getByTestId("meeting-follow-up")
    await review.locator("summary").click()
    await review.locator("select").selectOption(previous)
    await expect(review.getByRole("checkbox")).toHaveCount(2)
    await expect(review).toContainText("测试工程师")
    await expect(review).toContainText("等待样机")
    await expect(review).toContainText("收到后测试")
    await expect(review).toContainText("暂未分配")
    await review.locator(`input[value="${blocked}"]`).check()
    await review.scrollIntoViewIfNeeded()
    const box = await review.boundingBox()
    expect(box!.x).toBeGreaterThanOrEqual(0)
    expect(box!.x + box!.width).toBeLessThanOrEqual(width + 1)
    await page.screenshot({ path: testInfo.outputPath(`weekly-follow-up-${width}.png`) })
    const saving = page.waitForResponse(r => r.url().endsWith("/api/meetings/with-actions") && r.request().method() === "POST")
    await page.getByTestId("meeting-save").click()
    const response = await saving
    expect(response.ok(), await response.text()).toBeTruthy()
    const target = (await response.json()).id
    const replay = await page.request.post("/api/meetings/with-actions", { headers, data: response.request().postDataJSON() })
    expect(replay.ok(), await replay.text()).toBeTruthy()
    await expect(page).toHaveURL(new RegExp(`meeting=${target}`))
    const original = await (await page.request.get(`/api/meetings/${previous}`, { headers })).json()
    const item = original.work.find((link: { item: { id: string } }) => link.item.id === blocked).item
    const updated = await page.request.put(`/api/project-work/${blocked}`, { headers, data: { ...body, evidence: item.evidence.map(({ kind, id, version }: { kind: string, id: string, version: string }) => ({ kind, id, version })), next_step: "更换样机后复测", expected_revision: item.revision, request_id: crypto.randomUUID(), change_reason: "测试跟进" } })
    expect(updated.ok(), await updated.text()).toBeTruthy()
    await page.reload()
    const work = page.getByTestId("meeting-work")
    await expect(work).toContainText("更换样机后复测")
    await expect(work.getByRole("link", { name: body.title })).toHaveAttribute("href", new RegExp(blocked))
    await review.locator("summary").click()
    await review.locator("select").selectOption(previous)
    await expect(review.locator(`input[value="${blocked}"]`)).toBeDisabled()
    await review.locator(`input[value="${other}"]`).check()
    await review.getByRole("button", { name: "加入本次讨论", exact: false }).click()
    await expect(work.getByRole("link", { name: "讨论接口" })).toBeVisible()
    for (const [id, expected] of [[target, [blocked, other]], [previous, ids]] as const) {
      const meeting = await (await page.request.get(`/api/meetings/${id}`, { headers })).json()
      expect(meeting.work.map((link: { item: { id: string } }) => link.item.id).sort()).toEqual([...expected].sort())
      expect(meeting.work.find((link: { item: { id: string } }) => link.item.id === blocked).item.next_step).toBe("更换样机后复测")
    }
    const inventory = await (await page.request.get("/api/project-work", { headers, params: { project_id: projectId } })).json()
    expect(inventory.total).toBe(4)
  })
}

test.describe("Project member directory", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test("project managers select multiple organization members without typing their accounts", async ({ page }, testInfo) => {
    const { headers, path, projectId } = await createMeetingProject(page.request)
    const candidates = `/api/projects/${projectId}/member-candidates`
    const batch = `/api/projects/${projectId}/organization-members`
    const accounts = page.getByTestId("team-accounts")
    const directory = page.getByTestId("project-member-directory")
    const login = await page.request.post("/api/signin_by_email", { data: { email: "dev.viewer@airalogy.dev", password: "AiralogyDev123!" } })
    const viewerHeaders = { "Auth-Token": (await login.json()).token }
    expect((await page.request.get(candidates, { headers: viewerHeaders })).ok()).toBe(false)
    await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
    await page.goto("/login")
    await page.getByTestId("login-email").locator("input").fill("dev.owner@airalogy.dev")
    await page.getByTestId("login-password").locator("input").fill("AiralogyDev123!")
    await page.getByTestId("login-submit").click()
    await expect(page).not.toHaveURL(/\/login/)
    await page.goto(`${path}/members`)
    for (const width of [1440, 390]) {
      await page.setViewportSize({ width, height: width === 390 ? 844 : 980 })
      await accounts.getByRole("button", { name: "添加成员", exact: true }).click()
      await expect(directory.getByRole("checkbox", { name: /dev_viewer/ })).toBeVisible()
      await expect(directory.getByRole("checkbox", { name: /dev_owner/ })).toHaveCount(0)
      await directory.getByRole("checkbox", { name: /dev_viewer/ }).check()
      await page.getByPlaceholder("搜索组织内显示名或用户名").fill("dev_collaborator")
      await expect(directory.getByRole("checkbox")).toHaveCount(1)
      await directory.getByRole("checkbox", { name: /dev_collaborator/ }).check()
      await page.getByRole("button", { name: "查看已选（2）" }).click()
      await expect(directory.getByRole("checkbox", { checked: true })).toHaveCount(2)
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
      const modalWidth = (await page.locator(".n-modal").boundingBox())!.width
      expect(modalWidth).toBeLessThanOrEqual(Math.min(550, width - 16))
      await page.screenshot({ path: testInfo.outputPath(`organization-picker-${width}.png`), animations: "disabled" })
      if (width === 1440) {
        await page.getByRole("button", { name: "取消", exact: true }).click()
        continue
      }
      const posted = page.waitForResponse(r => r.url().endsWith(batch) && r.request().method() === "POST")
      await page.getByRole("button", { name: "添加成员（2）" }).click()
      const response = await posted
      expect(await response.json()).toEqual({ added: 2, already_members: 0 })
      const payload = response.request().postDataJSON()
      const duplicate = await page.request.post(batch, { headers, data: payload })
      expect(await duplicate.json()).toEqual({ added: 0, already_members: 2 })
      expect((await page.request.post(batch, { headers: viewerHeaders, data: payload })).ok()).toBe(false)
      const invalid = await page.request.post(batch, { headers, data: [{ user_id: crypto.randomUUID(), role: 40 }] })
      expect(invalid.status()).toBe(409)
      await page.reload()
      await expect(accounts).toContainText("Dev Collaborator")
      await accounts.getByRole("button", { name: "添加成员", exact: true }).click()
      await expect(directory.getByText("暂无可添加的组织成员").or(directory.getByRole("checkbox").first())).toBeVisible()
      await expect(directory.getByRole("checkbox", { name: /dev_viewer|dev_collaborator/ })).toHaveCount(0)
    }
  })
})

test("organize minutes reviews current unsaved notes and stages the result in the same meeting", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  const { path: root, projectId, headers } = await createMeetingProject(page.request)
  await page.route("**/api/instance", async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...await response.json(), ai_enabled: true } })
  })
  await page.route("**/api/aira/skills?*", route => route.fulfill({ json: { "project-conversation": {} } }))
  const title = "Synthetic project review"
  const notes = "Synthetic notes from the editor"
  const organized = "Synthetic reviewed minutes"
  const initialBody = "Previously saved minutes"
  const created = await page.request.post("/api/meetings", { headers, data: { id: crypto.randomUUID(), project_id: projectId, title, body: initialBody, status: "planned", time_precision: "date", time_zone: "Asia/Shanghai", visibility: "project", participants: [], access: [] } })
  expect(created.ok(), await created.text()).toBeTruthy()
  const meeting = await created.json()
  await page.route("**/api/meetings/aira/draft", async (route) => {
    const data = route.request().postDataJSON()
    expect(data.message).toContain(notes)
    expect(data.meeting_id).toBe(meeting.id)
    await route.fulfill({ json: { id: data.conversation_id, project_id: data.project_id, meeting_id: data.meeting_id, turns: [{ user: data.message, reply: "Review the draft" }], proposal: { title: "Alternative title", body: organized, occurred_on: null, actions: ["Review results"] } } })
  })
  await page.goto(`${root}/meetings?meeting=${meeting.id}`)
  await page.getByTestId("meeting-edit").click()
  const editor = page.getByTestId("meeting-minutes").locator('[contenteditable="true"]').first()
  await editor.fill(notes)
  await page.setViewportSize({ width: 390, height: 844 })
  const original = page.url()
  await page.getByTestId("meeting-organize").click()
  const panel = page.getByTestId("project-aira-panel")
  await expect(panel.locator("textarea")).toHaveValue(new RegExp(notes))
  await panel.locator('button[type="submit"]').click()
  await expect(panel.getByTestId("aira-proposal")).toContainText(organized)
  await panel.getByRole("button", { name: "将草稿带回当前会议" }).click()
  await expect(editor).toContainText(organized)
  await expect(page.getByTestId("meeting-title").locator("input")).toHaveValue(title)
  await expect(page.getByTestId("meeting-action-title").locator("input")).toHaveValue("Review results")
  expect(page.url()).toBe(original)
  const persisted = await page.request.get(`/api/meetings/${meeting.id}`, { headers })
  expect(persisted.ok()).toBeTruthy()
  expect(await persisted.json()).toMatchObject({ id: meeting.id, body: initialBody, work: [] })
})

test("project Aira opens cited work from project questions on desktop and phone", async ({ page }, testInfo) => {
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  const { path, projectId, headers } = await createMeetingProject(page.request)
  const itemId = crypto.randomUUID()
  const item = await page.request.post("/api/project-work", { headers, data: { project_id: projectId, id: itemId, title: "Synthetic fixture check" } })
  expect(item.ok(), await item.text()).toBeTruthy()
  await page.route("**/api/instance", async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...await response.json(), ai_enabled: true } })
  })
  await page.route("**/api/aira/skills?*", route => route.fulfill({ json: { "project-question": {} } }))
  await page.route("**/api/meetings/aira/answer", async (route) => {
    const input = route.request().postDataJSON()
    expect(input.project_id).toBe(projectId)
    expect(input.time_zone).toBeTruthy()
    await route.fulfill({ json: {
      id: input.conversation_id,
      project_id: projectId,
      meeting_id: null,
      mode: "question",
      proposal: null,
      turns: [{ user: input.message, reply: "等待测试夹具 [1]", sources: [{ title: "Synthetic fixture check", href: `${path}/work?item=${itemId}` }] }],
    } })
  })
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 880 })
    await page.goto(`${path}/overview`)
    if (width < 640) {
      await page.getByTestId("account-menu").click()
      await page.locator(".n-dropdown-menu:visible").getByText("Aira", { exact: true }).click()
    }
    else {
      await page.getByTestId("header-aira").click()
    }
    const panel = page.getByTestId("project-aira-panel")
    await expect(panel.getByRole("button", { name: "会议草稿" })).toHaveCount(0)
    await panel.getByRole("textbox").fill("哪些工作还受阻？")
    await panel.getByRole("button", { name: "发送" }).click()
    await expect(panel.getByText("等待测试夹具 [1]")).toBeVisible()
    await expect(panel.getByTestId("aira-proposal")).toHaveCount(0)
    const source = panel.getByRole("link", { name: "Synthetic fixture check" })
    await expect(source).toBeInViewport()
    const popup = page.waitForEvent("popup")
    await source.click()
    const opened = await popup
    await expect(opened).toHaveURL(new RegExp(`/work\\?item=${itemId}$`))
    await expect(opened.getByText("Synthetic fixture check", { exact: true }).first()).toBeVisible()
    await opened.close()
    await page.screenshot({ animations: "disabled", path: testInfo.outputPath(`project-question-${width}.png`) })
  }
})

for (const mode of ["visual", "source", "md"] as const) {
  test(`project minutes cite an untimed statement at the cursor in ${mode} mode`, async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
    const { path, projectId, headers } = await createMeetingProject(page.request)
    const id = crypto.randomUUID()
    const meeting = await page.request.post("/api/meetings", {
      headers,
      data: { id, project_id: projectId, title: "Synthetic citations", occurred_at: new Date().toISOString(), body: "AB", body_format: mode === "md" ? "md" : "aimd" },
    })
    expect(meeting.ok(), await meeting.text()).toBeTruthy()
    const lines = Array.from({ length: 43 }, (_, i) => `Guest：Statement number ${i + 1}`)
    const upload = await page.request.post(`/api/meeting-workspace/rooms/${id}/transcript`, {
      headers,
      multipart: { file: { name: "statements.txt", mimeType: "text/plain", buffer: Buffer.from(lines.join("\n")) } },
    })
    expect(upload.ok(), await upload.text()).toBeTruthy()
    await page.goto(`${path}/meetings?meeting=${id}`)
    await page.getByTestId("meeting-edit").click()
    const section = page.getByTestId("meeting-minutes")
    if (mode === "source")
      await section.locator(".aimd-editor-mode-btn").first().click()
    if (mode === "md") {
      await section.locator("textarea").evaluate((input) => {
        input.focus()
        input.setSelectionRange(1, 1)
      })
    }
    else if (mode === "visual") {
      const textBlock = section.locator("[contenteditable=true] p").filter({ hasText: /^AB$/ })
      await textBlock.click()
      await textBlock.evaluate(el => window.getSelection()!.collapse(el.firstChild!, 1))
      await expect.poll(() => page.evaluate(() => window.getSelection()?.anchorOffset)).toBe(1)
    }
    else {
      await section.locator(".monaco-editor .view-lines").click()
      await page.keyboard.press("ControlOrMeta+a")
      await page.keyboard.press("ArrowRight")
      await page.keyboard.press("ArrowLeft")
    }
    await expect(section.getByRole("button", { name: "引用发言" })).toBeHidden()
    await section.getByText("文稿工具", { exact: true }).click()
    await section.getByRole("button", { name: "引用发言" }).click()
    const dialog = page.getByRole("dialog", { name: "引用发言" })
    await dialog.getByRole("textbox").fill("number 42")
    await dialog.getByRole("button", { name: /第 42 段.*Guest/ }).click()
    await expect(dialog).toBeHidden()
    await page.getByTestId("meeting-save").click()
    const reading = page.getByTestId("meeting-reading")
    await expect(reading.locator(".minutes")).toHaveText("A第 42 段 · GuestB")
    await page.reload()
    await reading.getByRole("link", { name: "第 42 段 · Guest" }).click()
    await expect(page.locator('.transcript-cue[aria-current="location"]')).toContainText("Statement number 42")
    await expect(page.locator("audio")).toHaveCount(0)
  })
}
