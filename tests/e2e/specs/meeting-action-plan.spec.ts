import { randomUUID } from "node:crypto"
import { expect, test } from "@playwright/test"

test.skip(process.env.E2E_DEPLOYMENT_MODE !== "single_organization", "Single-organization fixtures")

test("the same action can be discussed, deferred, closed and reopened from meetings and my work", async ({ page, request }, testInfo) => {
  test.setTimeout(120_000)
  const login = await request.post("/api/signin_by_email", { data: {
    email: process.env.E2E_OWNER_EMAIL || "dev.owner@airalogy.dev",
    password: process.env.E2E_OWNER_PASSWORD || "AiralogyDev123!",
  } })
  const { token, user } = await login.json()
  async function post(path: string, data: unknown) {
    const result = await request.post(`/api${path}`, { headers: { "Auth-Token": token }, data })
    expect(result.ok(), await result.text()).toBeTruthy()
    return result.json()
  }
  const { lab } = await (await request.get("/api/instance")).json()
  const uid = `actions_${randomUUID().slice(0, 8)}`
  const project = await post("/projects", { lab_id: lab.id, uid, name: "产品研发" })
  const meeting = await post("/meetings", {
    id: randomUUID(),
    project_id: project.id,
    title: "产品研发周会",
    status: "held",
    occurred_at: new Date().toISOString(),
    visibility: "project",
    body: "下次周会复盘移动端体验与反馈。",
    body_format: "md",
  })
  const week = await page.evaluate(() => {
    const date = new Date()
    date.setDate(date.getDate() - (date.getDay() + 6) % 7)
    return [date.getFullYear(), String(date.getMonth() + 1).padStart(2, "0"), String(date.getDate()).padStart(2, "0")].join("-")
  })
  const title = "核对移动端试用反馈"
  const actions = [
    { title, plan_week: week, next_step: "整理高频问题，确认修复顺序" },
    { title: "完善会议纪要导出", state: "in_progress", plan_week: week },
    { title: "整理产品使用指南", long_term: true },
    { title: "安排下一轮用户访谈" },
    { title: "完成首轮体验测试", state: "done", acceptance: "走通核心流程" },
  ].map(row => ({ ...row, id: randomUUID(), assignee_user_id: user.id }))
  await post(`/meetings/${meeting.id}/actions/batch`, { request_id: randomUUID(), expected_revision: meeting.revision, actions })
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  const url = `/projects/${uid}/meetings?meeting=${meeting.id}`
  await page.goto(url)
  const list = page.getByTestId("meeting-work")
  await expect(list.getByTestId("group-this")).toContainText(title)
  for (const width of [1440, 390, 320]) {
    await page.setViewportSize({ width, height: 900 })
    expect(await list.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBeTruthy()
    await list.screenshot({ path: testInfo.outputPath(`list-${width}.png`), animations: "disabled" })
  }
  await list.getByRole("button", { name: /^已关闭/ }).click()
  await expect(list.getByTestId("group-this")).not.toBeVisible()
  await expect(list.getByTestId("group-closed")).toBeVisible()
  await list.getByRole("button", { name: /全部/ }).first().click()
  await page.setViewportSize({ width: 390, height: 844 })
  await list.getByRole("button", { name: `跟进 · ${title}` }).click()
  const panel = page.getByTestId("action-panel")
  async function send(note: string) {
    await panel.getByTestId("action-note").locator("textarea").first().fill(note)
    await panel.getByTestId("save-action").click()
    await expect(panel.locator("ol")).toContainText(note)
  }
  async function state(label: string) {
    await panel.getByTestId("choose-action").click()
    await page.locator(".n-dropdown-option").filter({ hasText: label }).click()
    await expect(panel.getByTestId("save-action")).toContainText(label)
  }
  async function close() {
    await page.keyboard.press("Escape")
    await expect(panel).not.toBeVisible()
  }
  await send("收到了三条反馈，已核对两条。")
  await state("标记受阻")
  await send("等待第三条反馈的截图。")
  await expect(list.getByTestId("group-this")).toContainText("等待第三条反馈的截图。")
  await panel.getByRole("button", { name: "调整排期" }).click()
  const plan = panel.getByRole("radiogroup", { name: "推进计划" })
  await expect(plan.getByTestId("plan-this")).toBeChecked()
  await plan.getByTestId("plan-pick").click()
  await expect(panel.getByLabel("选择该周内任意一天")).toBeVisible()
  await plan.getByTestId("plan-pick").press("ArrowLeft")
  await expect(plan.getByTestId("plan-next")).toBeChecked()
  await expect(panel.getByLabel("选择该周内任意一天")).toHaveCount(0)
  await send("等待第三位用户补充截图，下周复核。")
  await expect(list.getByTestId("group-next")).toContainText(title)
  await expect(panel.locator("ol")).toContainText("三条反馈")
  await expect(panel.locator("ol")).toContainText("→")
  await state("提交审核")
  await send("移动端截图已整理，请复核。")
  await state("完成并关闭")
  await panel.getByTestId("action-acceptance").locator("input").fill("三条反馈均已核实")
  await send("复核完毕，已交付问题清单。")
  await expect(list.getByTestId("group-closed")).toContainText(/已关闭/)
  await expect(list.getByRole("link", { name: title })).toBeHidden()
  await state("重新打开")
  await send("追加验证小屏显示。")
  await close()
  await page.goto(`/my-work?view=todos&focus=next&project=${project.id}`)
  const task = page.locator("article").filter({ hasText: title })
  await expect(task).toBeVisible()
  await page.screenshot({ path: testInfo.outputPath("inbox-390.png"), animations: "disabled" })
  await task.getByRole("button", { name: "跟进" }).click()
  await expect(panel.locator("ol")).toContainText("追加验证小屏")
  await expect(panel.locator("ol")).toContainText("三条反馈")
  for (const width of [390, 1440]) {
    await page.setViewportSize({ width, height: 900 })
    expect(await panel.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBeTruthy()
    await page.screenshot({ path: testInfo.outputPath(`panel-${width}.png`), animations: "disabled" })
  }
  await close()
  await page.goto(`/projects/${uid}/work`)
  await page.locator(".work-entry").filter({ hasText: title }).getByRole("button", { name: "跟进" }).click()
  await expect(panel.locator("ol")).toContainText("追加验证小屏")
  await state("取消任务")
  await send("已由其他测试覆盖。")
  await close()
  await page.goto(url)
  await list.locator(".closed-toggle").click()
  await expect(list.getByTestId("group-closed")).toContainText(title)
  await expect(list).toContainText("已取消 1 项")
  await page.goto(`/my-work?view=todos&focus=closed&project=${project.id}`)
  await expect(task).toContainText("已取消")
  await page.goto(url)
  const privateList = page.locator(".follow-ups")
  await list.getByTestId("meeting-add-item").click()
  await page.locator(".n-dropdown-option").filter({ hasText: "新建事项" }).click()
  await list.getByTestId("item-visibility").selectOption("personal")
  await privateList.getByTestId("meeting-private-title").locator("input").fill("个人复盘")
  await privateList.locator(".task-form").getByTestId("plan-long").click()
  await privateList.getByRole("button", { name: "保存事项" }).click()
  await expect(list.getByText("仅自己可见", { exact: true })).toBeVisible()
  await privateList.getByRole("button", { name: "跟进 · 个人复盘" }).click()
  await send("仅在个人范围内保留")
  await panel.getByTestId("action-note").locator("textarea").first().fill("个人复盘完成")
  await state("完成并关闭")
  await send("个人复盘完成")
  await close()
  await list.locator(".closed-toggle").click()
  await expect(list.getByTestId("group-closed")).toContainText("个人复盘")
  await list.getByTestId("meeting-add-item").click()
  await page.locator(".n-dropdown-option").filter({ hasText: "新建事项" }).click()
  const visibility = list.getByTestId("item-visibility")
  await visibility.selectOption("selected")
  const assignee = privateList.locator(".task-form .n-select").first()
  await assignee.click()
  await page.locator(".n-base-select-option").filter({ hasText: "Dev Owner" }).first().click()
  await privateList.getByTestId("meeting-private-title").locator("input").fill("核对内部预算")
  await visibility.selectOption("project")
  await visibility.selectOption("selected")
  await expect(assignee).toContainText("Dev Owner")
  await privateList.getByRole("button", { name: "保存事项" }).click()
  await expect(list.locator("li").filter({ hasText: "核对内部预算" })).toContainText("指定人员可见")
  await list.getByTestId("meeting-add-item").click()
  await page.locator(".n-dropdown-option").filter({ hasText: "新建事项" }).click()
  const row = list.getByTestId("meeting-action-row-0")
  await row.getByTestId("meeting-action-title").locator("input").fill("规划第二轮试用")
  await row.getByTestId("plan-long").click()
  await list.getByTestId("meeting-create-action").click()
  await expect(list.getByTestId("group-long")).toContainText("规划第二轮试用")
  await list.locator(".owner-filter").click()
  await page.locator(".n-base-select-option").filter({ hasText: "Dev Owner" }).first().click()
  await expect(list.getByTestId("group-long")).not.toContainText("规划第二轮试用")
  await page.reload()
  await expect(list.getByTestId("group-long")).toContainText("规划第二轮试用")
})
