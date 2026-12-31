import { readFileSync } from "node:fs"
import { expect, test } from "@playwright/test"

const zh = JSON.parse(readFileSync(new URL("../../../packages/shared/src/locales/langs/zh-cn.json", import.meta.url), "utf8"))
const labels = zh.page.projectWork
const project = process.env.E2E_DEPLOYMENT_MODE?.startsWith("single") ? "/projects/quickstart" : "/orgs/dev_lab/projects/quickstart"
test.use({ storageState: { cookies: [], origins: [] } })
test.beforeEach(async ({ page }) => {
  page.setDefaultTimeout(30000)
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  await page.goto("/login", { waitUntil: "domcontentloaded", timeout: 45000 })
  await page.getByTestId("login-email").locator("input").fill("dev.owner@airalogy.dev")
  await page.getByTestId("login-password").locator("input").fill("AiralogyDev123!")
  await page.getByTestId("login-submit").click()
  await expect(page).not.toHaveURL(/\/login/)
})

test("cancel new issue closes empty forms and discards only confirmed input", async ({ page }, testInfo) => {
  const writes: string[] = []
  page.on("request", (req) => {
    if (req.method() === "POST" && req.url().endsWith("/api/project-work"))
      writes.push(req.url())
  })
  await page.goto(`${project}/work?create=1`)
  const editor = page.getByTestId("work-editor")
  const cancel = editor.getByTestId("work-cancel-new")
  const title = editor.getByTestId("work-title").locator("input")
  const dialog = page.locator(".n-dialog")
  for (const width of [1440, 390, 320]) {
    await page.setViewportSize({ width, height: 820 })
    await expect(cancel).toBeInViewport()
    await expect(editor.getByTestId("work-save")).toBeInViewport()
    await expect.poll(() => editor.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true)
    await page.screenshot({ path: testInfo.outputPath(`new-issue-${width}.png`) })
  }
  await cancel.click()
  await expect(editor).toBeHidden()
  await expect(page).not.toHaveURL(/create=1/)
  await page.getByTestId("work-new").click()
  await title.fill("临时输入")
  await cancel.click()
  await dialog.getByRole("button", { name: zh.page.meetingPlan.keepEditing }).click()
  await expect(title).toHaveValue("临时输入")
  await editor.locator(".n-drawer-header__close").click()
  await dialog.getByRole("button", { name: labels.keepDraft }).click()
  await expect(editor).toBeHidden()
  await page.getByTestId("work-new").click()
  await editor.getByRole("button", { name: labels.restore }).click()
  await expect(title).toHaveValue("临时输入")
  await cancel.click()
  await dialog.getByRole("button", { name: labels.discardNew, exact: true }).click()
  await expect(editor).toBeHidden()
  await page.getByTestId("work-new").click()
  await expect(title).toHaveValue("")
  await expect(editor).not.toContainText(labels.localDraft)
  await cancel.click()
  await expect(editor).toBeHidden()
  expect(writes).toEqual([])
})

test("researcher starts from project overview, creates a minimal item and distinguishes filtered results", async ({ page }, testInfo) => {
  const title = `Synthetic UX ${Date.now()}`
  await page.goto(`${project}/overview`)
  await page.getByTestId("overview-new-work").click()
  const editor = page.getByTestId("work-editor")
  const input = editor.getByTestId("work-title").locator("input")
  await expect(input).toBeVisible()
  await expect(editor.getByTestId("work-editor-footer")).toContainText(labels.notCreated)
  await editor.getByTestId("work-save").click()
  await expect(editor.getByTestId("work-error")).toContainText(labels.titleRequired)
  await expect(input).toBeFocused()
  await input.fill(title)
  const request = page.waitForResponse(r => r.url().endsWith("/api/project-work") && r.request().method() === "POST")
  await editor.getByTestId("work-save").click()
  const created = await request
  expect(created.ok(), await created.text()).toBeTruthy()
  const item = await created.json()
  await expect(page).toHaveURL(new RegExp(`item=${item.id}`))
  await expect(editor.getByTestId("work-reader")).toContainText(title)
  await expect(editor.getByTestId("work-editor-footer")).toContainText("版本 1")
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 })
    const save = await editor.getByTestId("work-follow").boundingBox()
    expect(save).not.toBeNull()
    expect(save!.y + save!.height).toBeLessThanOrEqual(900)
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
    await page.screenshot({ path: testInfo.outputPath(`work-editor-${width}.png`), animations: "disabled" })
  }
  // Phones keep a full-width panel with its own close button.
  await expect.poll(() => editor.evaluate(el => el.clientWidth)).toBe(390)
  const closeButton = editor.locator(".n-drawer-header__close")
  await expect(closeButton).toHaveCSS("width", "44px")
  await expect(closeButton).toHaveCSS("height", "44px")
  await closeButton.click()
  await expect(editor).toBeHidden()
  await page.setViewportSize({ width: 1440, height: 900 })
  const workspace = page.getByTestId("project-work")
  await workspace.getByRole("button", { name: new RegExp(title) }).click()
  await expect(editor.getByTestId("work-reader")).toContainText(title)
  await page.locator(".n-drawer-mask").click({ position: { x: 12, y: 180 } })
  await expect(editor).toBeHidden()
  await expect(page).not.toHaveURL(/[?&]item=/)
  await workspace.getByPlaceholder(labels.search).fill(`${title}-not-found`)
  await workspace.getByRole("button", { name: zh.common.search, exact: true }).click()
  await expect(workspace).toContainText(labels.noMatches)
  await expect(workspace).not.toContainText(labels.emptyHint)
  await workspace.getByTestId("work-clear-filters").click()
  await expect(workspace).toContainText(title)

  const token = (await created.request().allHeaders())["auth-token"]
  const blockedTitle = `${title} blocked`
  const blocked = await page.request.post("/api/project-work", {
    headers: { "Auth-Token": token },
    data: { id: crypto.randomUUID(), project_id: item.project_id, title: blockedTitle, state: "blocked", blocker: "Waiting for a synthetic fixture" },
  })
  expect(blocked.ok(), await blocked.text()).toBeTruthy()
  await workspace.getByTestId("work-state-filter").click()
  await page.locator(".n-base-select-option").filter({ hasText: labels.states.blocked }).click()
  await expect(workspace.getByRole("button", { name: new RegExp(blockedTitle) })).toBeVisible()
  await expect(workspace.locator(".work-row").filter({ hasText: title }).filter({ hasNotText: blockedTitle })).toHaveCount(0)
  await page.goto("/home")
  await page.locator(`[data-testid="home-project-card"][data-project-id="${item.project_id}"]`).getByTestId("home-project-work").click()
  await expect(page).toHaveURL(new RegExp(`${project}/work$`))
})

test("activity date and outcome survive reload before body text is entered", async ({ page }, testInfo) => {
  await page.goto(`${project}/work`)
  await page.getByTestId("work-new").click()
  const editor = page.getByTestId("work-editor")
  await editor.getByTestId("work-title").locator("input").fill(`Synthetic activity recovery ${Date.now()}`)
  const request = page.waitForResponse(r => r.url().endsWith("/api/project-work") && r.request().method() === "POST")
  await editor.getByTestId("work-save").click()
  const response = await request
  expect(response.ok()).toBeTruthy()
  const item = await response.json()
  await expect(page).toHaveURL(new RegExp(`item=${item.id}`))
  await editor.getByTestId("work-follow-tab").click()
  await editor.getByTestId("more-actions").click()
  await page.locator(".n-dropdown-option").filter({ hasText: labels.events.test }).click()
  await editor.locator("input[type=datetime-local]").fill("2026-11-13T10:00")
  await editor.getByTestId("work-activity-outcome").click()
  await page.locator(".n-base-select-option").getByText(labels.outcomes.passed, { exact: true }).click()
  await expect(editor.getByTestId("follow-dirty")).toContainText(labels.unsaved)
  await expect(editor.getByTestId("save-action")).toBeDisabled()
  await page.locator(".n-drawer-mask").click({ position: { x: 12, y: 180 } })
  const confirm = page.locator(".n-dialog").filter({ hasText: labels.unsaved })
  await confirm.getByRole("button", { name: zh.common.cancel }).click()
  await expect(editor.locator("input[type=datetime-local]")).toHaveValue("2026-11-13T10:00")
  page.once("dialog", dialog => dialog.accept())
  await page.reload()
  await editor.getByTestId("work-follow-tab").click()
  await expect(editor.locator("input[type=datetime-local]")).toHaveValue("2026-11-13T10:00")
  await expect(editor.getByTestId("action-panel")).toContainText(labels.outcomes.passed)
  await expect(editor.getByTestId("action-note").locator(".ProseMirror[contenteditable=true]")).toHaveText("")
  await expect(editor.getByTestId("save-action")).toBeDisabled()
  // Switching panels must retain both kinds of unsaved input.
  await expect(page).toHaveURL(/panel=follow/)
  await editor.getByTestId("work-details-tab").click()
  await expect(page).not.toHaveURL(/panel=follow/)
  await expect(confirm).toBeHidden()
  await editor.getByTestId("work-edit").click()
  await editor.getByTestId("work-title").locator("input").fill("Synthetic detail edit retained")
  await editor.getByTestId("work-follow-tab").click()
  await expect(editor).toContainText(labels.saveFirst)
  await expect(editor.getByTestId("save-action")).toBeDisabled()
  await expect(editor.locator("input[type=datetime-local]")).toHaveValue("2026-11-13T10:00")
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 })
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
    await page.screenshot({ path: testInfo.outputPath(`work-activity-${width}.png`), animations: "disabled" })
  }
  await page.locator(".n-drawer-header__close").click()
  await confirm.getByRole("button", { name: zh.common.confirm }).click()
  await expect(editor).toBeHidden()
  await expect(page).not.toHaveURL(/[?&]item=/)
})

test("one follow-up timeline preserves evidence, decisions, test results and acceptance", async ({ page }) => {
  await page.goto(`${project}/work`)
  await page.getByTestId("work-new").click()
  const editor = page.getByTestId("work-editor")
  await editor.getByTestId("work-title").locator("input").fill(`Synthetic review ${Date.now()}`)
  await editor.getByTestId("work-save").click()
  await expect(page).toHaveURL(/item=/)
  await editor.getByTestId("work-follow-tab").click()
  const panel = editor.getByTestId("action-panel")
  const entry = panel.getByTestId("action-note").locator(".ProseMirror[contenteditable=true]")
  const save = panel.getByTestId("save-action")
  const latest = panel.getByTestId("work-event").first()
  for (const [kind, outcome] of [["decision", "proposed"], ["decision", "adopted"], ["test", "passed"], ["acceptance", "accepted"]]) {
    await panel.getByTestId("more-actions").click()
    await page.locator(".n-dropdown-option").getByText(labels.events[kind], { exact: true }).click()
    await panel.getByTestId("work-activity-outcome").click()
    await page.locator(".n-base-select-option").getByText(labels.outcomes[outcome], { exact: true }).click()
    if (outcome === "adopted") {
      await panel.getByTestId("replace-decision").click()
      await page.locator(".n-base-select-option").filter({ hasText: "Review proposed" }).click()
    }
    await entry.fill(`Review ${outcome}`)
    await panel.getByTestId("activity-reason").locator("textarea").fill(`Evidence for ${outcome}`)
    await expect(save).toBeDisabled()
    await panel.getByTestId("attach-activity").click()
    const dialog = page.getByRole("dialog", { name: labels.linkEvidence })
    await dialog.locator(".n-select").click()
    await page.locator(".n-base-select-option").getByText(labels.sources.external, { exact: true }).click()
    await dialog.getByLabel("URL").fill(`https://example.org/${outcome}`)
    await dialog.getByRole("button", { name: zh.common.add, exact: true }).click()
    if (kind !== "decision") {
      await expect(save).toBeDisabled()
      await panel.locator("input[type=datetime-local]").fill("2025-10-07T09:30")
    }
    await save.click()
    await expect(latest).toContainText(labels.outcomes[outcome])
    await expect(latest).toContainText(`Evidence for ${outcome}`)
    await expect(latest.getByRole("link")).toHaveAttribute("href", `https://example.org/${outcome}`)
    if (outcome === "adopted")
      await expect(latest).toContainText("Review proposed")
  }
  await page.reload()
  await editor.getByTestId("work-follow-tab").click()
  await expect(panel.getByTestId("work-event")).toHaveCount(5)
  await expect(panel.locator("header .action-status")).toHaveText(labels.states.pending)
  await expect(latest).toContainText(labels.outcomes.accepted)
  // Activity increments revisions, but it does not change the work item.
  await expect(panel.getByTestId("work-event").locator("summary")).toHaveCount(0)
  await editor.getByTestId("work-details-tab").click()
  await editor.getByTestId("work-edit").click()
  await editor.getByTestId("work-title").locator("input").fill("Revised review")
  await editor.getByTestId("work-change-reason").locator("input, textarea").fill("Clarify title")
  await editor.getByTestId("work-save").click()
  await expect(editor.getByTestId("work-reader")).toContainText("Revised review")
  await editor.getByTestId("work-follow-tab").click()
  await expect(panel.getByTestId("work-event")).toHaveCount(6)
  await expect(panel.getByTestId("work-event").locator("summary")).toHaveCount(1)
  await panel.getByTestId("work-event").last().locator("summary").click()
  await expect(panel.locator(".snapshot")).toContainText("Synthetic review")
})

test("The home preview opens the full list of assigned items in the work center", async ({ page }) => {
  const response = await page.request.post("/api/signin_by_email", { data: { email: "dev.owner@airalogy.dev", password: "AiralogyDev123!" } })
  expect(response.ok()).toBeTruthy()
  const { token, user } = await response.json()
  const headers = { "Auth-Token": token }
  const projectResponse = await page.request.get("/api/projects/by_uid", { headers, params: { lab_uid: "dev_lab", project_uid: "quickstart" } })
  expect(projectResponse.ok()).toBeTruthy()
  const prefix = `Synthetic assigned pagination ${Date.now()}`
  const project = await page.request.post("/api/projects", {
    headers,
    data: { lab_id: (await projectResponse.json()).lab_id, uid: `queue_${Date.now()}`, name: prefix, type: 1 },
  })
  expect(project.ok(), await project.text()).toBeTruthy()
  const { id } = await project.json()
  for (let index = 0; index < 7; index++) {
    const created = await page.request.post("/api/project-work", { headers, data: { id: crypto.randomUUID(), project_id: id, assignee_user_id: user.id, title: `${prefix} ${index}` } })
    expect(created.ok(), await created.text()).toBeTruthy()
  }
  await page.goto("/home")
  const summary = page.getByTestId("home-attention-panel")
  await expect(summary.getByTestId("workbench-attention").getByRole("link")).toHaveCount(5)
  await summary.getByRole("link", { name: /查看全部/ }).click()
  await expect(page).toHaveURL(/my-work\?view=todos&scope=mine&period=all/)
  const select = page.locator(".todo-filters .n-select").nth(1)
  await select.click()
  await select.locator("input").fill(prefix)
  await page.locator(".n-base-select-option").filter({ hasText: prefix }).click()
  await expect(page).toHaveURL(new RegExp(`project=${id}`))
  await expect(page.locator("article.todo").filter({ hasText: prefix })).toHaveCount(7)
})

test("work filters, hold and revision-safe quick completion share a single drawer", async ({ page }, testInfo) => {
  test.setTimeout(150_000)
  const login = await page.request.post("/api/signin_by_email", { data: {
    email: "dev.owner@airalogy.dev",
    password: "AiralogyDev123!",
  } })
  const { token, user } = await login.json()
  const headers = { "Auth-Token": token }
  const source = await page.request.get("/api/projects/by_uid", { headers, params: { lab_uid: "dev_lab", project_uid: "quickstart" } })
  const uid = `follow_${Date.now()}`
  const result = await page.request.post("/api/projects", { headers, data: {
    lab_id: (await source.json()).lab_id,
    uid,
    name: "项目协作演示",
    type: 1,
  } })
  expect(result.ok(), await result.text()).toBeTruthy()
  const projectId = (await result.json()).id
  const url = `${project.slice(0, project.lastIndexOf("/"))}/${uid}/work`
  const title = "核对项目文档"
  for (const [name, state, next] of [
    ["归档上期材料", "done", ""],
    ["讨论下一轮计划", "on_hold", "等本轮评审结束后再安排"],
    ["整理组会纪要", "in_progress", "补充负责人和预计交付时间"],
    ["确认交付时间", "blocked", "等待合作方回复"],
    ["复核演示材料", "in_review", "请负责人确认演示内容"],
    [title, "pending", "核实最新版本，整理下一步安排"],
  ]) {
    const created = await page.request.post("/api/project-work", { headers, data: {
      id: crypto.randomUUID(),
      project_id: projectId,
      title: name,
      state,
      acceptance: "核对完毕并同步反馈",
      assignee_user_id: state === "blocked" ? null : user.id,
      next_step: next,
      blocker: state === "blocked" ? next : "",
    } })
    expect(created.ok(), await created.text()).toBeTruthy()
  }
  const listing = page.waitForResponse(r => r.url().includes("/api/project-work?") && r.ok())
  await page.goto(url)
  const params = new URL((await listing).url()).searchParams
  expect(params.get("active_only")).toMatch(/true|1/)
  const list = page.getByTestId("project-work")
  const row = list.locator(".work-entry").filter({ hasText: title })
  await expect(row.locator(".person-avatar")).toBeVisible()
  await expect(row.locator(".issue-time")).toHaveAttribute("aria-label", /创建.*\n更新/)
  await expect(list.getByTestId("work-held")).toHaveAttribute("aria-expanded", "false")
  await list.getByTestId("work-sort").selectOption("created_desc")
  await list.getByTestId("work-range").selectOption("week")
  for (const width of [1739, 1280, 1049, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 900 })
    await expect(row).toBeVisible()
    await expect(list.locator(".n-spin-body")).toBeHidden()
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
    const views = list.locator(".issue-views")
    expect(await views.evaluate(el => el.scrollHeight - el.clientHeight)).toBe(0)
    const rows = list.locator(".work-row")
    await expect(rows).toHaveCount(4)
    const layout = await rows.evaluateAll(entries => entries.map((entry) => {
      const time = entry.querySelector(".issue-time")!.getBoundingClientRect()
      const owner = entry.querySelector(".issue-owner")!.getBoundingClientRect()
      const status = entry.querySelector(".action-status")!.getBoundingClientRect()
      return { left: time.left, right: time.right, avatar: owner.left, ownerSpace: status.left - owner.left }
    }))
    const edge = width <= 390 ? "right" : "left"
    for (const item of layout) {
      expect(item[edge]).toBeCloseTo(layout[0][edge], 0)
      expect(item.avatar).toBeCloseTo(layout[0].avatar, 0)
      if (width >= 1280)
        expect(item.ownerSpace).toBeLessThanOrEqual(144)
    }
    await page.screenshot({ path: testInfo.outputPath(`issues-${width}.png`), animations: "disabled" })
  }
  await page.setViewportSize({ width: 1280, height: 900 })
  await list.getByTestId("work-range").selectOption("custom")
  const custom = list.locator(".date-range input")
  await custom.nth(0).fill("2001-01-01")
  await custom.nth(1).fill("2001-01-02")
  await expect(list.getByTestId("work-empty")).toBeVisible()
  await list.getByTestId("work-range").selectOption("week")
  await list.getByRole("checkbox", { name: labels.mine }).click()
  const search = list.locator(".collection-search input")
  await search.fill(title)
  await search.press("Enter")
  await expect(list.locator(".work-entry")).toHaveCount(1)
  await list.getByTestId("issue-view-board").click()
  await expect(list.locator("[data-work-state=pending]")).toContainText(title)
  await page.goto("/home")
  await page.goto(url)
  await expect(list.locator("[data-work-state=on_hold]")).toBeVisible()
  await expect(search).toHaveValue("")
  await expect(list.getByRole("checkbox", { name: labels.mine })).toBeChecked()
  await expect(list.getByTestId("work-sort")).toHaveValue("created_desc")
  await expect(list.getByTestId("work-range")).toHaveValue("week")
  await list.getByTestId("issue-view-list").click()
  await row.locator(".work-row").click()
  const editor = page.getByTestId("work-editor")
  await editor.getByTestId("work-follow").click()
  const panel = editor.getByTestId("action-panel")
  await expect(panel.getByTestId("action-note").locator(".ProseMirror[contenteditable=true]")).toBeFocused()
  const choose = async (label: string) => {
    await panel.getByTestId("choose-action").click()
    await page.locator(".n-dropdown-option").getByText(label, { exact: true }).click()
  }
  await panel.getByRole("button", { name: zh.page.actions.report }).click()
  await panel.getByTestId("action-note").locator(".ProseMirror[contenteditable=true]").first().fill("已完成第一轮检查")
  await panel.getByTestId("save-action").click()
  await expect(panel.locator("ol")).toContainText(labels.events.progress)
  await choose(zh.page.actions.on_hold)
  await expect(page.locator(".n-drawer")).toHaveCount(1)
  await expect(panel.getByTestId("save-action")).toBeEnabled()
  await panel.getByTestId("save-action").click()
  await expect(panel.locator(".action-status")).toHaveText(labels.states.on_hold)
  await expect(row).toBeHidden()
  await editor.locator(".n-drawer-header__close").click()
  await list.getByTestId("work-held").click()
  await row.getByRole("button", { name: zh.page.actions.follow, exact: true }).click()
  await choose(zh.page.actions.resume)
  await panel.getByTestId("save-action").click()
  await expect(panel.locator(".action-status")).toHaveText(labels.states.pending)
  await expect(panel.locator("ol")).toContainText(labels.transitions.resume)
  await choose(zh.page.actions.cancelled)
  await expect(panel.getByTestId("save-action")).toBeDisabled()
  await choose(zh.page.actions.done)
  await expect(panel.locator(".action-status")).toHaveText(labels.states.done)
  await page.getByTestId("undo-work").click()
  await expect(panel.locator(".action-status")).toHaveText(labels.states.pending)
  await expect(page.locator(".n-message")).toHaveCount(0)
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 900 })
    await expect.poll(() => panel.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBeTruthy()
    await page.screenshot({ path: testInfo.outputPath(`follow-${width}.png`), animations: "disabled" })
  }
  await editor.locator(".n-drawer-header__close").click()
  const toggle = list.getByTestId("work-filter-switch")
  await expect(toggle).toHaveAttribute("aria-expanded", "false")
  await expect(toggle).toContainText(labels.week)
  await expect(list.getByTestId("work-sort")).toBeHidden()
  await toggle.click()
  await expect(list.getByTestId("work-sort")).toBeVisible()
  await list.getByTestId("work-clear-filters").click()
  await expect(list.getByTestId("work-sort")).toHaveValue("updated_desc")
  await expect(list.getByTestId("work-range")).toHaveValue("allTime")
  await expect(list.getByTestId("work-state-filter")).toContainText(labels.allStates)
  const mine = list.getByRole("checkbox", { name: labels.mine })
  await expect(mine).not.toBeChecked()
  await mine.click()
  const assignee = list.getByTestId("work-assignee-filter")
  await assignee.click()
  await page.locator(".n-base-select-option").first().click()
  await expect(mine).not.toBeChecked()
  await mine.click()
  await expect(assignee).toContainText(labels.assignee)
})
