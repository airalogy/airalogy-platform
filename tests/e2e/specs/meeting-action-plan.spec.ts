import type { Locator } from "@playwright/test"
import { randomUUID } from "node:crypto"
import { expect, test } from "@playwright/test"

test.skip(process.env.E2E_DEPLOYMENT_MODE !== "single_organization", "Single-organization fixtures")

async function expectCenteredInitials(container: Locator) {
  const avatar = container.locator(".person-avatar").filter({ hasText: /\S/ }).first()
  await expect(avatar).toBeVisible()
  const offset = await avatar.evaluate(async (el) => {
    await document.fonts.ready
    const range = document.createRange()
    range.selectNodeContents(el)
    const text = range.getBoundingClientRect()
    const circle = el.getBoundingClientRect()
    return Math.abs((text.left + text.right - circle.left - circle.right) / 2)
  })
  expect(offset).toBeLessThanOrEqual(1)
}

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
    await expectCenteredInitials(list)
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
    await panel.getByTestId("action-note").locator(".ProseMirror[contenteditable=true]").first().fill(note)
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
  await panel.getByTestId("more-actions").click()
  await page.locator(".n-dropdown-option").filter({ hasText: "调整排期" }).click()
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
  await expectCenteredInitials(task)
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
  await expect(panel.getByTestId("more-actions")).toHaveCount(0)
  await expect(panel.getByTestId("attach-activity")).toHaveCount(0)
  await send("仅在个人范围内保留")
  await panel.getByTestId("action-note").locator(".ProseMirror[contenteditable=true]").first().fill("个人复盘完成")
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

test("meeting prerequisites can point forward, unblock two parallel actions and stay visible in My Work", async ({ page, request }, testInfo) => {
  test.setTimeout(120_000)
  const login = await request.post("/api/signin_by_email", { data: {
    email: process.env.E2E_OWNER_EMAIL || "dev.owner@airalogy.dev",
    password: process.env.E2E_OWNER_PASSWORD || "AiralogyDev123!",
  } })
  const { token, user } = await login.json()
  const headers = { "Auth-Token": token }
  const { lab } = await (await request.get("/api/instance")).json()
  const uid = `depends_${randomUUID().slice(0, 8)}`
  const project = await (await request.post("/api/projects", { headers, data: { lab_id: lab.id, uid, name: "项目分工验收" } })).json()
  const meeting = await (await request.post("/api/meetings", { headers, data: {
    id: randomUUID(),
    project_id: project.id,
    title: "需求评审准备（模拟）",
    status: "held",
    occurred_at: new Date().toISOString(),
    visibility: "project",
    body: "分批收集实例，并行开展评审准备。",
    body_format: "md",
  } })).json()
  const base = `/projects/${uid}`
  const url = `${base}/meetings?meeting=${meeting.id}`
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  await page.goto(url)
  const list = page.getByTestId("meeting-work")
  await list.getByTestId("meeting-add-item").click()
  await page.locator(".n-dropdown-option").filter({ hasText: "新建事项" }).click()
  const row = (i: number) => page.getByTestId(`meeting-action-row-${i}`)
  const titles = ["编制需求清单", "核查已有功能", "收集工作实例", "梳理路线图"]
  for (const [i, title] of titles.entries()) {
    if (i)
      await page.getByTestId("meeting-add-action-row").click()
    await row(i).getByTestId("meeting-action-title").locator("input").fill(title)
  }
  const due = row(0).getByLabel("截止日期", { exact: true })
  const owner = row(0).locator(".assignment .n-select")
  for (const width of [1049, 390]) {
    await page.setViewportSize({ width, height: 920 })
    const assigneeBox = await owner.boundingBox()
    const dateBox = await due.boundingBox()
    expect(dateBox!.height).toBe(assigneeBox!.height)
    if (width === 1049)
      expect(dateBox!.y).toBeCloseTo(assigneeBox!.y, 0)
    else
      expect(dateBox!.y).toBeGreaterThan(assigneeBox!.y + assigneeBox!.height)
    expect(await row(0).evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBeTruthy()
  }
  await page.setViewportSize({ width: 1049, height: 920 })
  await due.fill("2030-01-08")
  await due.clear()
  await row(0).getByPlaceholder("例如，下次周会前").fill("下次周会前")
  await row(2).getByLabel("截止日期", { exact: true }).fill("2030-01-07")
  for (const i of [0, 1, 2]) {
    const field = row(i).getByTestId("action-dependencies")
    await field.getByRole("button").click()
    await field.locator(".n-select").click()
    const choices = page.locator(".n-base-select-option:visible")
    if (i === 2) {
      await expect(choices.filter({ hasText: titles[3] })).toBeVisible()
      await expect(choices.filter({ hasText: titles[0] })).toHaveCount(0)
      await expect(choices.filter({ hasText: titles[1] })).toHaveCount(0)
    }
    else {
      await choices.filter({ hasText: titles[2] }).click()
      await expect(field).toContainText(titles[2])
    }
    await row(i).getByTestId("meeting-action-title").locator("input").click()
    await expect(choices).toHaveCount(0)
  }
  const saved = page.waitForResponse(r => r.url().endsWith(`/api/meetings/${meeting.id}/actions/batch`))
  await page.getByTestId("meeting-create-action").click()
  const response = await saved
  expect(response.ok(), await response.text()).toBeTruthy()
  const result = await response.json()
  expect(result.work).toHaveLength(4)
  const noted = result.work.find((link: { item: { title: string } }) => link.item.title === titles[0]).item
  expect(noted).toMatchObject({ planned_end: null, deadline_note: "下次周会前" })
  const source = result.work.find((link: { item: { title: string } }) => link.item.title === titles[2]).item
  expect(source.planned_end).toBe("2030-01-07")
  const extra = await request.post("/api/project-work", { headers, data: {
    id: randomUUID(),
    project_id: project.id,
    title: "复核评审材料",
    assignee_user_id: user.id,
    dependency_ids: [source.id],
  } })
  expect(extra.ok(), await extra.text()).toBeTruthy()
  const review = await extra.json()
  const next = await request.post("/api/project-work", { headers, data: {
    id: randomUUID(),
    project_id: project.id,
    title: "安排下一轮评审",
    dependency_ids: [review.id],
  } })
  expect(next.ok(), await next.text()).toBeTruthy()
  await page.reload()
  const pending = list.getByTestId("prerequisites")
  await expect(pending).toHaveCount(2)
  for (const width of [1440, 390, 320]) {
    await page.setViewportSize({ width, height: 920 })
    await expect(pending.first()).toContainText(titles[2])
    expect(await list.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBeTruthy()
    await list.screenshot({ path: testInfo.outputPath(`dependencies-${width}.png`), animations: "disabled" })
  }
  const mine = `/my-work?view=todos&project=${project.id}`
  await page.goto(mine)
  const todo = page.locator("article").filter({ hasText: "复核评审材料" })
  await expect(todo.getByTestId("prerequisites")).toContainText(titles[2])
  await expect(todo.getByTestId("dependents")).toContainText("安排下一轮评审")
  await todo.getByTestId("prerequisites").getByRole("link").click()
  await expect(page.getByTestId("work-editor").getByTestId("dependents")).toContainText(titles[1])
  const meetingLinks = page.getByTestId("work-meetings")
  await expect(meetingLinks.getByRole("link", { name: meeting.title })).toHaveAttribute("href", url)
  await expect(page.getByTestId("work-reader").getByText(meeting.title, { exact: true })).toHaveCount(1)
  await expect(page.getByTestId("work-reader").getByText(`${meeting.title} · v1`, { exact: true })).toHaveCount(0)
  await expect(meetingLinks).toContainText("来源会议")
  await expect(meetingLinks.getByRole("button")).toHaveCount(0)
  await page.getByTestId("work-links-tab").click()
  await expect(page.getByTestId("work-related")).not.toContainText(meeting.title)
  await page.getByTestId("work-details-tab").click()
  await meetingLinks.getByRole("link", { name: meeting.title }).click()
  await page.getByTestId("meeting-reading").getByRole("button", { name: "修改历史" }).click()
  await expect(page.getByRole("dialog", { name: "修改历史" })).toContainText("分批收集实例，并行开展评审准备。")
  await page.keyboard.press("Escape")
  await page.goto(`${base}/work`)
  await page.getByTestId("issue-view-dependencies").click()
  const graph = page.getByTestId("dependency-graph")
  const card = (title: string) => graph.locator("[data-node]").filter({ hasText: title })
  await expect(graph.locator("[data-node]")).toHaveCount(6)
  await card(titles[2]).click()
  await expect(graph.locator(".counts")).toContainText("影响 4 项")
  await expect(card("安排下一轮评审")).toHaveClass(/impact/)
  await graph.getByTestId("graph-focus").click()
  await expect(graph.locator("[data-node]")).toHaveCount(5)
  await card("复核评审材料").click()
  await expect(graph.locator("[data-node]")).toHaveCount(3)
  await expect(card(titles[0])).toHaveCount(0)
  await graph.getByTestId("graph-open").click()
  await expect(page.getByTestId("work-editor")).toContainText("复核评审材料")
  await page.goto(url)
  await list.getByRole("button", { name: `跟进 · ${titles[0]}` }).click()
  const panel = page.getByTestId("action-panel")
  await expect(panel.getByTestId("prerequisites")).toContainText("可先开展工作")
  await panel.getByTestId("choose-action").click()
  await expect(page.locator(".n-dropdown-option-body").filter({ hasText: "完成并关闭" })).toHaveClass(/disabled/)
  await page.locator(".n-dropdown-option").filter({ hasText: "开始处理" }).click()
  await panel.getByTestId("action-note").locator(".ProseMirror[contenteditable=true]").fill("已收到部分实例，先整理第一批。")
  await panel.getByTestId("save-action").click()
  await expect(panel.locator("ol")).toContainText("已收到部分实例")
  await page.keyboard.press("Escape")
  await expect(panel).toBeHidden()
  await page.setViewportSize({ width: 1440, height: 920 })
  const switchView = list.getByTestId("meeting-view-dependencies")
  await switchView.scrollIntoViewIfNeeded()
  const position = () => list.evaluate(el => [Math.round(el.getBoundingClientRect().x), Math.round(el.getBoundingClientRect().y)])
  const original = await position()
  await switchView.click()
  await expect(graph.locator("[data-node]")).toHaveCount(4)
  await expect.poll(position).toEqual(original)
  expect(original[0]).toBeGreaterThan(720)
  await expect(card(titles[0])).toContainText("进行中")
  await expect(card("复核评审材料")).toHaveCount(0)
  await card(titles[2]).click()
  await expect(graph.locator(".counts")).toContainText("影响 2 项")
  for (const width of [1440, 390, 320]) {
    await page.setViewportSize({ width, height: 920 })
    await expect(graph.locator(".graph-body")).toHaveAttribute("data-direction", "vertical")
    const expand = graph.getByTestId("expand-dependencies")
    await expand.scrollIntoViewIfNeeded()
    const beforeExpand = await position()
    await expand.click()
    const dialog = page.getByRole("dialog", { name: "依赖关系" })
    await expect(dialog.locator(".graph-body")).toHaveAttribute("data-direction", width > 600 ? "horizontal" : "vertical")
    await expect(dialog.locator(".connections > path.impact")).toHaveCount(2)
    await page.keyboard.press("Escape")
    await expect(dialog).toBeHidden()
    await expect.poll(position).toEqual(beforeExpand)
    await expect(list.locator(".graph-body")).toHaveAttribute("data-direction", "vertical")
    await expect(card(titles[2])).toHaveAttribute("aria-pressed", "true")
    await expect(graph.locator(".connections > path.impact")).toHaveCount(2)
    expect(await graph.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBeTruthy()
    await graph.screenshot({ path: testInfo.outputPath(`graph-${width}.png`), animations: "disabled" })
  }
  await graph.getByRole("button", { name: "跟进", exact: true }).click()
  await panel.getByTestId("choose-action").click()
  await page.locator(".n-dropdown-option").filter({ hasText: "完成并关闭" }).click()
  await panel.getByTestId("action-acceptance").locator("input").fill("实例全部提交")
  await panel.getByTestId("save-action").click()
  await expect(card(titles[0])).toContainText("前置已完成")
  await expect(card(titles[0])).toContainText("进行中")
  await expect(card(titles[1])).toContainText("前置已完成")
  await expect(card(titles[1])).toContainText("待开始")
  await page.keyboard.press("Escape")
  await expect(panel).toBeHidden()
  await list.getByTestId("meeting-view-list").click()
  await expect(pending).toHaveText([/前置事项已完成/, /前置事项已完成/])
  // Navigate in-app so that the meeting reader's styles remain loaded.
  await list.getByRole("link", { name: titles[0], exact: true }).click()
  const sourceTitle = meetingLinks.getByText(meeting.title, { exact: true })
  await expect(sourceTitle).toHaveCSS("font-size", "14px")
  await expect(sourceTitle).toHaveCSS("font-weight", "400")
  await page.goto(mine)
  await expect(todo.getByTestId("prerequisites")).toContainText("前置事项已完成")
})
