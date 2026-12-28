import { readFileSync } from "node:fs"
import { expect, test } from "@playwright/test"
import { localDate } from "./meetings-test-date"

const messages = JSON.parse(readFileSync(new URL("../../../packages/shared/src/locales/langs/en-us.json", import.meta.url), "utf8"))
const labels = messages.page.projectWork
const projectPath = "/labs/dev_lab/projects/quickstart/work"
test.use({ storageState: { cookies: [], origins: [] } })

test("researcher coordinates a prototype without a Protocol or AI and retains conflicting edits", async ({ page }, testInfo) => {
  page.setDefaultTimeout(15000)
  page.on("pageerror", error => console.error("R&D page error:", error.message))
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "en-US", expire: null })))
  await page.goto("/login", { waitUntil: "domcontentloaded", timeout: 45000 })
  await page.getByTestId("login-email").locator("input").fill("dev.owner@airalogy.dev")
  await page.getByTestId("login-password").locator("input").fill("AiralogyDev123!")
  const loginResponse = page.waitForResponse(r => r.url().endsWith("/api/signin_by_email"))
  await page.getByTestId("login-submit").click()
  const login = await loginResponse
  expect(login.ok()).toBeTruthy()
  const headers = { "Auth-Token": (await login.json()).token }
  await expect(page).not.toHaveURL(/\/login/)
  // This test owns its project: other meeting tests may associate the owner's
  // account with a named contact in the shared quickstart project.
  const source = await page.request.get("/api/projects/by_uid", { headers, params: { lab_uid: "dev_lab", project_uid: "quickstart" } })
  expect(source.ok()).toBeTruthy()
  const uid = `work_${Date.now()}`
  const project = await page.request.post("/api/projects", { headers, data: { lab_id: (await source.json()).lab_id, uid, name: `Synthetic work journey ${uid}`, type: 1 } })
  expect(project.ok(), await project.text()).toBeTruthy()
  await page.goto(`/labs/dev_lab/projects/${uid}/work`)
  await page.getByTestId("work-new").click()
  const title = `Synthetic prototype ${Date.now()}`
  const editor = page.getByTestId("work-editor")
  await editor.getByTestId("work-title").locator("input").fill(title)
  const description = editor.getByTestId("work-goal")
  const content = description.locator(".ProseMirror[contenteditable=true]")
  await content.fill("Verify the prototype")
  await content.press("ControlOrMeta+a")
  const toggle = description.locator(".aimd-editor-toolbar-toggle")
  await expect(toggle).toHaveAttribute("aria-expanded", "true")
  await toggle.click()
  await toggle.click()
  await expect(description.locator(".aimd-editor-fmt-btn")).toHaveCount(8)
  await description.locator(".aimd-editor-fmt-btn").first().click()
  await expect(content.locator("strong")).toHaveText("Verify the prototype")
  await editor.getByText(messages.page.workPlanning.more, { exact: true }).click()
  await editor.getByTestId("work-acceptance").locator("textarea").fill("Link the measured comparison and review the design")
  await editor.getByTestId("work-assignee").locator(".n-select").click()
  await page.locator(".n-base-select-option").filter({ hasText: "dev_owner" }).click()
  // Home shows only five items. Use the due-today view so earlier overdue
  // fixtures cannot push this work item out of the home preview.
  const due = new Date()
  const start = new Date(due)
  start.setDate(start.getDate() - 8)
  await editor.locator("input[type=date]").nth(0).fill(localDate(start))
  await editor.locator("input[type=date]").nth(1).fill(localDate(due))
  const createdResponse = page.waitForResponse(r => r.url().endsWith("/api/project-work") && r.request().method() === "POST")
  await editor.getByTestId("work-save").click()
  const created = await createdResponse
  expect(created.ok(), await created.text()).toBeTruthy()
  const item = await created.json()
  expect(item.goal.trim()).toBe("**Verify the prototype**")
  await expect(editor.getByTestId("work-reader").locator("strong").filter({ hasText: "Verify the prototype" })).toBeVisible()
  await expect(page).toHaveURL(new RegExp(`item=${item.id}`))
  await expect(editor.getByTestId("work-reader")).toContainText(title)
  await expect(editor.getByTestId("work-reader")).toContainText(`#${item.work_number}`)
  await expect(editor.getByTestId("work-title")).toHaveCount(0)
  await editor.getByTestId("work-edit").click()
  await editor.getByTestId("work-title").locator("input").fill("Discard this edit")
  await editor.getByTestId("work-cancel-edit").click()
  await expect(editor.getByTestId("work-reader")).toContainText(title)
  await editor.getByTestId("work-edit").click()
  await expect(editor.getByTestId("work-title").locator("input")).toHaveValue(title)
  await expect(editor.locator("[role=status]")).toHaveCount(0) // saved item reopens with its persisted version

  await editor.getByRole("button", { name: labels.createDocument, exact: true }).click()
  const docDialog = page.getByRole("dialog", { name: labels.createDocument })
  await docDialog.locator("input").fill("Synthetic optical design")
  await docDialog.getByRole("button", { name: labels.createDocument, exact: true }).click()
  await expect(editor).toContainText("Synthetic optical design")
  await editor.getByTestId("work-change-reason").locator("input").fill("Link design evidence")
  const updateResponse = page.waitForResponse(r => r.url().endsWith(`/api/project-work/${item.id}`) && r.request().method() === "PUT")
  await editor.getByTestId("work-save").click()
  const updated = await updateResponse
  expect(updated.ok(), await updated.text()).toBeTruthy()
  const updatedItem = await updated.json()
  await expect(editor.getByTestId("work-reader")).not.toContainText("Synthetic optical design")
  await editor.getByTestId("work-links-tab").click()
  await editor.getByTestId("work-related").getByRole("button", { name: /Synthetic optical design/ }).click()
  const snapshot = page.getByRole("dialog", { name: labels.exactSnapshot })
  await expect(snapshot).toContainText(title)
  const currentLink = snapshot.getByTestId("work-open-project-document")
  await expect(currentLink).toHaveAttribute("href", new RegExp(`/projects/${uid}/documents[?]read=${updatedItem.evidence[0].id}(&|$)`))
  await expect(currentLink).not.toHaveAttribute("target", "_blank")
  await page.keyboard.press("Escape")
  await expect(editor.locator(".issue-panels button")).toHaveCount(3)
  await editor.getByTestId("work-follow-tab").click()
  await editor.getByTestId("action-note").locator(".ProseMirror[contenteditable=true]").fill("Discussed the synthetic optical holder; measurements still pending.")
  await editor.getByTestId("save-action").click()
  await expect(editor.getByTestId("work-event").first()).toContainText("measurements still pending")
  await editor.getByTestId("reply-work-note").first().click()
  await expect(editor.getByTestId("reply-target")).toContainText("measurements still pending")
  await editor.getByTestId("action-note").locator(".ProseMirror[contenteditable=true]").fill("I will check the measurements.")
  await editor.getByTestId("save-action").click()
  await expect(editor.getByTestId("work-event").first().getByTestId("reply-preview")).toContainText("measurements still pending")
  const follow = editor.getByTestId("action-panel")
  await expect(follow.getByTestId("reply-preview")).toContainText("measurements still pending")
  await follow.getByTestId("reply-work-note").first().click()
  await expect(follow.getByTestId("reply-target")).toContainText("I will check")
  await follow.getByTestId("action-note").locator(".ProseMirror[contenteditable=true]").first().fill("Thanks for checking.")
  await follow.getByTestId("save-action").click()
  await expect(follow.getByTestId("reply-preview").first()).toContainText("I will check")
  await expect(follow.getByTestId("reply-target")).toHaveCount(0)

  await editor.getByTestId("work-details-tab").click()

  // A real competing API write must not overwrite the user's unsaved title.
  const auth = (await updated.request().allHeaders())["auth-token"]
  const url = updated.url()
  const current = await (await page.request.get(url, { headers: { "Auth-Token": auth } })).json()
  const payload = updated.request().postDataJSON()
  const concurrent = await page.request.put(url, { headers: { "Auth-Token": auth }, data: { ...payload, title: "Concurrent synthetic change", expected_revision: current.revision, request_id: crypto.randomUUID(), change_reason: "Another colleague updated the plan" } })
  expect(concurrent.ok(), await concurrent.text()).toBeTruthy()
  await editor.getByTestId("work-edit").click()
  await editor.getByTestId("work-title").locator("input").fill(`${title} retained`)
  await editor.getByTestId("work-change-reason").locator("input").fill("Keep local wording after review")
  await editor.getByTestId("work-save").click()
  await expect(editor.getByTestId("work-error")).toBeVisible()
  await expect(editor.getByTestId("work-title").locator("input")).toHaveValue(`${title} retained`)
  await editor.getByRole("button", { name: labels.compare, exact: true }).click()
  const comparison = page.getByRole("dialog", { name: labels.compare })
  await expect(comparison).toContainText("Concurrent synthetic change")
  await comparison.getByRole("button", { name: labels.keepMine, exact: true }).click()
  await editor.getByTestId("work-save").click()
  await expect(editor.getByTestId("work-error")).toHaveCount(0)
  await expect(editor.locator("[role=status]")).toContainText("saved", { ignoreCase: true })

  // Local input recovery is explicit; it is never mistaken for a saved revision.
  await editor.getByTestId("work-edit").click()
  await editor.getByTestId("work-title").locator("input").fill(`${title} unfinished`)
  page.once("dialog", dialog => dialog.accept())
  await page.reload()
  await editor.getByRole("button", { name: labels.restore, exact: true }).click()
  await expect(editor.getByTestId("work-title").locator("input")).toHaveValue(`${title} unfinished`)
  await editor.getByTestId("work-change-reason").locator("input").fill("Recovered local draft")
  await editor.getByTestId("work-save").click()
  await expect(editor.getByTestId("work-error")).toHaveCount(0)
  await expect(editor.locator("[role=status]")).toContainText("saved", { ignoreCase: true })
  await expect(editor.getByTestId("work-edit")).toBeEnabled()
  await page.locator(".n-drawer-header__close").click()
  await expect(editor).toHaveCount(0)

  for (const mode of ["list", "board", "plan"]) {
    await page.locator(".n-radio-group").getByText(mode === "plan" ? messages.page.workPlanning.schedule : labels.views[mode], { exact: true }).click()
    await expect(page.getByTestId("project-work")).toContainText(`${title} unfinished`)
    for (const width of [1440, 390]) {
      await page.setViewportSize({ width, height: 980 })
      await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
      await page.screenshot({ path: testInfo.outputPath(`work-${mode}-${width}.png`), fullPage: true, animations: "disabled" })
    }
  }
  await page.goto("/home")
  await page.getByTestId("home-attention-panel").getByRole("button", { name: messages.page.home.desk.today, exact: true }).click()
  const panel = page.getByTestId("home-attention-panel")
  await expect(panel.locator("[aria-busy]")).toHaveAttribute("aria-busy", "false")
  const summary = panel.getByTestId("workbench-attention")
  await expect(summary).toBeVisible()
  const assignment = `${title} unfinished`
  const preview = summary.getByRole("link", { name: new RegExp(title) })
  if (await preview.count()) {
    await expect(preview).toContainText(assignment)
    await preview.click()
  }
  else {
    // Reused local fixtures can fill all five slots even with the Today filter.
    await expect(summary.getByRole("link")).toHaveCount(5)
    await panel.getByRole("link", { name: new RegExp(messages.page.home.desk.more) }).click()
    await expect(page).toHaveURL(/focus=today/)
    const projects = page.locator(".todo-filters .n-select").nth(1)
    await projects.click()
    await projects.locator("input").fill(uid)
    await page.locator(".n-base-select-option").filter({ hasText: uid }).click()
    await page.locator("article.todo").getByRole("link", { name: assignment, exact: true }).click()
  }
  await expect(editor).toBeVisible()
  await expect(editor.getByTestId("work-reader")).toContainText(`${title} unfinished`)
  expect(updatedItem.evidence).toHaveLength(1)
})

test("Chinese read-only member can inspect R&D work without write controls", async ({ page }, testInfo) => {
  page.setDefaultTimeout(15000)
  const zh = JSON.parse(readFileSync(new URL("../../../packages/shared/src/locales/langs/zh-cn.json", import.meta.url), "utf8")).page.projectWork
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  await page.goto("/login", { waitUntil: "domcontentloaded", timeout: 45000 })
  await page.getByTestId("login-email").locator("input").fill("dev.viewer@airalogy.dev")
  await page.getByTestId("login-password").locator("input").fill("AiralogyDev123!")
  await page.getByTestId("login-submit").click()
  await expect(page).not.toHaveURL(/\/login/)
  await page.goto("/labs/dev_lab/projects/quickstart/overview")
  await expect(page.getByTestId("work-summary").locator("[role=status]")).toHaveCount(0)
  await expect(page.getByTestId("overview-new-work")).toHaveCount(0)
  await page.goto(`${projectPath}?create=1`)
  await expect(page.getByTestId("project-work").locator(".n-spin-body")).toBeHidden()
  await expect(page.getByTestId("work-editor")).toHaveCount(0)
  // Seed through ordinary authorized endpoints so this test can run alone.
  const authResponse = await page.request.post("/api/signin_by_email", {
    data: { email: "dev.owner@airalogy.dev", password: "AiralogyDev123!" },
  })
  expect(authResponse.ok()).toBeTruthy()
  const headers = { "Auth-Token": (await authResponse.json()).token }
  const projectResponse = await page.request.get("/api/projects/by_uid", {
    headers,
    params: { lab_uid: "dev_lab", project_uid: "quickstart" },
  })
  expect(projectResponse.ok()).toBeTruthy()
  const project = await projectResponse.json()
  const created = await page.request.post("/api/project-work", {
    headers,
    data: { id: crypto.randomUUID(), project_id: project.id, title: `Synthetic prototype reader ${Date.now()}`, deadline_note: "下次会议前" },
  })
  expect(created.ok(), await created.text()).toBeTruthy()
  const item = await created.json()
  await page.goto(`${projectPath}?item=${item.id}`)
  await expect(page.getByRole("heading", { name: zh.title, exact: true })).toBeVisible()
  await expect(page.getByTestId("work-new")).toHaveCount(0)
  const editor = page.getByTestId("work-editor")
  await expect(editor.getByTestId("work-title")).toHaveCount(0)
  await expect(editor).toContainText("Synthetic prototype")
  await expect(editor.getByTestId("work-save")).toHaveCount(0)
  await editor.getByTestId("work-follow-tab").click()
  await expect(editor.getByTestId("work-event").first()).toBeVisible()
  await expect(editor.getByTestId("save-action")).toHaveCount(0)
  await expect(editor.getByTestId("action-note")).toHaveCount(0)
  await editor.getByTestId("work-details-tab").click()
  await expect(page.locator(".n-drawer .n-spin-body")).toBeHidden()
  const reader = editor.getByTestId("work-reader")
  await expect(reader.getByText("时间要求", { exact: true })).toBeVisible()
  await expect(reader).toContainText("下次会议前")
  for (const width of [1440, 390, 320]) {
    await page.setViewportSize({ width, height: 980 })
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
    await expect.poll(() => reader.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1)
    await page.screenshot({ path: testInfo.outputPath(`work-reader-zh-${width}.png`), fullPage: true, animations: "disabled" })
  }
})

test("move a board card by dragging on desktop and choosing a state on a narrow screen", async ({ page }, testInfo) => {
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "en-US", expire: null })))
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto("/login", { waitUntil: "domcontentloaded", timeout: 45000 })
  await page.getByTestId("login-email").locator("input").fill("dev.owner@airalogy.dev")
  await page.getByTestId("login-password").locator("input").fill("AiralogyDev123!")
  const signingIn = page.waitForResponse(r => r.url().endsWith("/api/signin_by_email"))
  await page.getByTestId("login-submit").click()
  const headers = { "Auth-Token": (await (await signingIn).json()).token }
  await expect(page).not.toHaveURL(/\/login/)
  const source = await page.request.get("/api/projects/by_uid", { headers, params: { lab_uid: "dev_lab", project_uid: "quickstart" } })
  const uid = `board_${Date.now()}`
  const project = await page.request.post("/api/projects", { headers, data: { lab_id: (await source.json()).lab_id, uid, name: "Synthetic board", type: 1 } })
  expect(project.ok(), await project.text()).toBeTruthy()
  const id = crypto.randomUUID()
  const create = await page.request.post("/api/project-work", { headers, data: { id, project_id: (await project.json()).id, title: "Synthetic board card" } })
  expect(create.ok(), await create.text()).toBeTruthy()
  await page.goto(`/labs/dev_lab/projects/${uid}/work`)
  const openBoard = () => page.locator(".n-radio-group").getByText(labels.views.board, { exact: true }).click()
  const column = (key: string) => page.locator(`[data-work-state="${key}"]`)
  const card = page.locator(`[data-work-card="${id}"]`)
  const changed = () => page.waitForResponse(r => r.url().endsWith(`/project-work/${id}/state`) && r.request().method() === "PATCH")
  await openBoard()
  const firstMove = changed()
  await card.locator(".board-card-main").dragTo(column("in_progress"))
  expect((await firstMove).ok()).toBeTruthy()
  await expect(column("in_progress")).toContainText("Synthetic board card")
  await page.screenshot({ path: testInfo.outputPath("desktop-board.png") })
  await page.setViewportSize({ width: 390, height: 844 })
  await card.getByRole("combobox", { name: /move/i }).selectOption("blocked")
  const dialog = page.getByRole("dialog")
  const confirm = dialog.getByRole("button", { name: messages.common.confirm, exact: true })
  await expect(confirm).toBeDisabled()
  await dialog.locator("textarea").fill("Waiting for a synthetic fixture")
  const secondMove = changed()
  await confirm.click()
  expect((await secondMove).ok()).toBeTruthy()
  await expect(column("blocked")).toContainText("Synthetic board card")
  await page.reload()
  await openBoard()
  await expect(column("blocked")).toContainText("Synthetic board card")
  await card.scrollIntoViewIfNeeded()
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
  await page.screenshot({ path: testInfo.outputPath("mobile-board.png") })
  const latest = await (await page.request.get(`/api/project-work/${id}`, { headers })).json()
  const external = await page.request.patch(`/api/project-work/${id}/state`, { headers, data: {
    state: "pending",
    expected_revision: latest.revision,
    request_id: crypto.randomUUID(),
    change_reason: "Synthetic concurrent update",
  } })
  expect(external.ok(), await external.text()).toBeTruthy()
  const conflict = changed()
  await card.getByRole("combobox", { name: /move/i }).selectOption("in_progress")
  expect((await conflict).status()).toBe(409)
  await expect(dialog.getByRole("alert")).toContainText(labels.staleMove)
  await expect(confirm).toBeDisabled()
  await dialog.getByRole("button", { name: messages.common.cancel, exact: true }).click()
  await expect(column("pending")).toContainText("Synthetic board card")
})
