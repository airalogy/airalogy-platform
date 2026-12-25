import { Buffer } from "node:buffer"
import { expect, test } from "@playwright/test"

for (const scope of ["project", "organization"] as const) {
  test(`schedule and reopen a ${scope} meeting`, async ({ page }, info) => {
    await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
    const project = scope === "project"
    const single = ["single_lab", "single_organization"].includes(process.env.E2E_DEPLOYMENT_MODE || "")
    const home = project ? single ? "/projects/quickstart/meetings" : "/labs/dev_lab/projects/quickstart/meetings" : "/my-work?view=meetings"
    await page.goto(home)
    await page.getByRole(project ? "button" : "link", { name: "预约会议", exact: true }).click()
    const box = page.getByTestId("booking-fields")
    await expect(box).toBeVisible()
    const title = page.getByTestId("meeting-title").locator("input")
    const subject = `组会 · 研究进展 ${Date.now()}`
    if (project)
      await title.fill(subject)
    else await page.getByRole("textbox", { name: /主题/ }).fill(subject)
    if (!project && await page.getByRole("combobox", { name: "所属组织", exact: true }).isVisible())
      await page.getByRole("combobox", { name: "所属组织", exact: true }).selectOption({ index: 1 })
    await box.getByRole("radio", { name: "使用已有链接" }).check()
    const url = "https://example.test/meet/synthetic"
    await box.locator("input[type=url]").fill(url)
    for (const width of [390, 848, 1440]) {
      await page.setViewportSize({ width, height: 900 })
      await box.scrollIntoViewIfNeeded()
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
      await page.screenshot({ path: info.outputPath(`booking-${scope}-${width}.png`) })
    }
    await page.getByRole("button", { name: "确认预约" }).click()
    const card = page.getByTestId("booking-card")
    await expect(card.getByRole("link", { name: /加入会议/ })).toHaveAttribute("href", url)
    await page.reload()
    const summary = project ? page.getByTestId("meeting-reading").locator(".metadata") : card
    await expect(summary).toContainText(project ? "会前准备" : "预约信息")
    await expect(page.getByTestId("record-prompt")).toHaveCount(0)
    const edit = project ? page.getByTestId("meeting-edit") : page.getByRole("button", { name: "修改", exact: true }).first()
    await edit.click()
    await box.locator("input[type=\"datetime-local\"]").first().fill("2032-04-02T09:00")
    await box.locator("input[type=\"datetime-local\"]").first().press("Tab")
    await page.getByRole("button", { name: "保存", exact: true }).first().click()
    await expect(summary).toContainText("2032")
    await edit.click()
    if (project) {
      await page.getByTestId("meeting-status").click()
      await page.locator(".n-base-select-option").filter({ hasText: "已取消" }).click()
    }
    else {
      await page.locator("select").filter({ has: page.locator("option[value=cancelled]") }).selectOption("cancelled")
    }
    await page.getByRole("button", { name: "保存", exact: true }).first().click()
    await expect(summary).toContainText("已取消")
    await expect(page.getByTestId("record-prompt")).toHaveCount(0)
    await expect(card.getByRole("link")).toHaveCount(0)
  })
}

test("connect Feishu in place and confirm a single reservation", async ({ page, context }, info) => {
  test.skip(process.env.E2E_FEISHU_FIXTURE !== "1", "Run with the local Feishu provider fixture")
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  // The browser and API each have an isolated provider double. No live user signs in.
  const webOrigin = new URL(info.project.use.baseURL!).origin
  await context.route("https://accounts.feishu.cn/**", async (route) => {
    const state = new URL(route.request().url()).searchParams.get("state")
    await route.fulfill({ status: 302, headers: { location: `${webOrigin}/feishu-meeting-callback.html?code=organizer&state=${state}` } })
  })
  await page.goto("/my-work?room=new&booking=1")
  const title = "组会 · 飞书预约验收"
  await page.getByRole("textbox", { name: "会议主题" }).fill(title)
  await page.getByRole("radio", { name: "飞书会议" }).check()
  const connect = page.getByRole("button", { name: "连接我的飞书账号" })
  if (await page.getByRole("button", { name: "断开连接" }).isVisible())
    await page.getByRole("button", { name: "断开连接" }).click()
  await expect(page.getByRole("button", { name: "确认预约" })).toBeDisabled()
  await connect.click()
  await expect(page.getByTestId("feishu-account")).toContainText("Demo organizer")
  await expect(page.getByRole("textbox", { name: "会议主题" })).toHaveValue(title)
  const creates: string[] = []
  page.on("request", (r) => {
    if (r.method() === "PUT" && r.url().includes("/meeting-workspace/rooms/"))
      creates.push(r.url())
  })
  await page.getByRole("button", { name: "确认预约" }).click()
  const receipt = page.getByTestId("feishu-receipt")
  await expect(receipt).toContainText("飞书日程已确认")
  await expect(receipt.getByRole("link", { name: /加入会议/ })).toHaveAttribute("href", /^https:\/\/example\.test\/join\//)
  expect(creates.length).toBe(1)
  for (const width of [390, 1440]) {
    await page.setViewportSize({ width, height: 900 })
    await receipt.scrollIntoViewIfNeeded()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
    await page.screenshot({ path: info.outputPath(`feishu-confirmed-${width}.png`) })
  }
  await page.getByRole("button", { name: "刷新状态" }).click()
  await expect(receipt).toContainText("飞书日程已确认")
  await page.getByRole("button", { name: "修改", exact: true }).first().click()
  await page.locator("select").filter({ has: page.locator("option[value=cancelled]") }).selectOption("cancelled")
  await page.getByRole("button", { name: "保存", exact: true }).first().click()
  await expect(receipt).toContainText("飞书预约已取消")
  await expect(receipt.getByRole("link")).toHaveCount(0)
})

test("reserve an organization room or enter an offsite location", async ({ page }, info) => {
  const single = ["single_lab", "single_organization"].includes(process.env.E2E_DEPLOYMENT_MODE || "")
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  await page.goto(single ? "/organization/settings" : "/orgs/dev_lab/settings")
  const settings = page.getByTestId("meeting-room-settings")
  await settings.getByRole("button", { name: "添加会议室" }).click()
  const name = `讨论室 ${Date.now()}`
  await settings.getByRole("textbox", { name: "会议室名称" }).fill(name)
  await settings.getByRole("textbox", { name: "位置（选填）" }).fill("三楼")
  const created = page.waitForResponse(r => r.request().method() === "POST" && r.url().endsWith("/meeting-rooms") && r.ok())
  await settings.getByRole("button", { name: "保存", exact: true }).click()
  const lab = new URL((await created).url()).pathname.split("/").at(-2)!
  await expect(settings.getByText(name, { exact: true })).toBeVisible()
  await page.goto("/my-work?room=new&booking=1")
  if (single) {
    await expect(page.getByRole("combobox", { name: "所属组织" })).toHaveCount(0)
  }
  else {
    const org = page.getByRole("combobox", { name: "所属组织", exact: true })
    if (await org.isVisible())
      await org.selectOption(lab)
  }
  await page.getByRole("textbox", { name: "会议主题" }).fill("组会 · 讨论研究进度")
  const place = page.getByTestId("meeting-location").locator("input")
  await place.fill(name)
  await page.getByTestId("meeting-room-option").filter({ hasText: name }).filter({ hasText: "空闲" }).click()
  await expect(page.getByTestId("meeting-location")).toContainText("预留这间会议室")
  await page.getByRole("radio", { name: "使用已有链接" }).check()
  await page.locator("input[type=url]").fill("https://example.test/weekly")
  await page.getByRole("button", { name: "确认预约" }).click()
  const card = page.getByTestId("booking-card")
  await expect(card).toContainText(`${name} · 三楼`)
  await expect(card.getByRole("link")).toHaveAttribute("href", "https://example.test/weekly")
  await page.getByRole("button", { name: "修改", exact: true }).first().click()
  await place.fill("合作单位报告厅")
  await expect(page.getByTestId("meeting-location")).toContainText("这是临时地点")
  await page.getByRole("button", { name: "保存", exact: true }).first().click()
  await expect(card).toContainText("合作单位报告厅")
  await page.goto("/my-work?room=new&booking=1")
  if (!single) {
    const org = page.getByRole("combobox", { name: "所属组织", exact: true })
    if (await org.isVisible())
      await org.selectOption(lab)
  }
  await page.setViewportSize({ width: 390, height: 844 })
  await place.fill(name)
  await expect(page.getByTestId("meeting-room-option").filter({ hasText: name }).filter({ hasText: "空闲" })).toBeVisible()
  await place.scrollIntoViewIfNeeded()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
  await page.screenshot({ path: info.outputPath("meeting-rooms-mobile.png"), animations: "disabled" })
})

test("multiple eligible organizations require a choice in the community form", async ({ page }) => {
  // Exercise the deployment presentation with synthetic second membership. API scope has separate DB coverage.
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  await page.route("**/api/instance", async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...await response.json(), deployment_mode: "community", single_lab: false, single_organization: false, lab: null, organization: null } })
  })
  await page.route("**/api/meeting-workspace/organizations", async (route) => {
    const response = await route.fetch()
    const [organization] = await response.json()
    await route.fulfill({ response, json: [organization, { id: "00000000-0000-4000-8000-000000000123", name: "第二测试机构" }] })
  })
  await page.goto("/my-work?room=new&booking=1")
  const scope = page.getByRole("combobox", { name: "所属组织", exact: true })
  await expect(scope).toHaveValue("")
  await page.getByRole("textbox", { name: "会议主题" }).fill("议程")
  const confirm = page.getByRole("button", { name: "确认预约" })
  await expect(confirm).toBeDisabled()
  await scope.selectOption({ index: 1 })
  await expect(confirm).toBeEnabled()
})

test("choose a free room time on desktop and recover from a competing booking on mobile", async ({ page }, info) => {
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  await page.setViewportSize({ width: 1280, height: 850 })
  const orgs = page.waitForResponse(r => r.url().endsWith("/api/meeting-workspace/organizations") && r.ok())
  await page.goto("/my-work?room=new&booking=1")
  const response = await orgs
  const lab = (await response.json())[0].id
  const headers = { "Auth-Token": (await response.request().allHeaders())["auth-token"] }
  const directory = `/api/meeting-workspace/organizations/${lab}/meeting-rooms`
  const details = { name: `研讨室 ${Date.now()}`, address: "三楼", capacity: 8, active: true }
  const created = await page.request.post(directory, { headers, data: details })
  expect(created.ok()).toBeTruthy()
  const { id } = await created.json()
  try {
    const org = page.getByRole("combobox", { name: "所属组织", exact: true })
    if (await org.isVisible())
      await org.selectOption(lab)
    const title = page.getByRole("textbox", { name: "会议主题" })
    await title.fill("组会 · 下周进度")
    const open = page.getByRole("button", { name: "查看空闲时间" })
    await open.click()
    const schedule = page.getByTestId("room-availability")
    await schedule.getByRole("button", { name: "后一天" }).click()
    const rooms = schedule.getByRole("combobox", { name: "会议室", exact: true })
    await rooms.selectOption(id)
    const timeline = page.getByTestId("room-timeline")
    // The all-day grid can start outside the dialog after horizontal scrolling.
    const room = timeline.getByRole("rowheader", { name: details.name })
    const hour = timeline.locator(".ec-header .ec-slot").filter({ has: page.getByText("10:00", { exact: true }) })
    await expect(room).toBeInViewport()
    await expect(hour).toBeInViewport({ ratio: 1 })
    const row = (await room.boundingBox())!
    const slot = (await hour.boundingBox())!
    const y = row.y + row.height / 2
    await page.mouse.move(slot.x + slot.width * 0.25, y)
    await page.mouse.down()
    await page.mouse.move(slot.x + slot.width * 1.75, y, { steps: 8 })
    await page.mouse.up()
    const apply = schedule.getByRole("button", { name: "使用此时段" })
    await expect(apply).toBeEnabled()
    await page.screenshot({ path: info.outputPath("room-timeline-desktop.png"), animations: "disabled" })
    await apply.click()
    await expect(title).toHaveValue("组会 · 下周进度")
    const fields = page.getByTestId("booking-fields")
    const starts = fields.locator("input[type=datetime-local]").first()
    const ends = fields.locator("input[type=datetime-local]").last()
    const start = await starts.inputValue()
    const end = await ends.inputValue()
    const place = fields.getByTestId("meeting-location").locator("input")
    await expect(place).toHaveValue(`${details.name} · 三楼`)
    // A second booking takes the selected slot after the preview, before submission.
    const other = crypto.randomUUID()
    const [from, to] = await page.evaluate(([a, b]) => [new Date(a).toISOString(), new Date(b).toISOString()], [start, end])
    const competing = await page.request.put(`/api/meeting-workspace/rooms/${other}`, { headers, data: {
      id: other,
      lab_id: lab,
      title: "独立预约",
      expected_revision: 0,
      body: "",
      occurred_at: from,
      booking_status: "planned",
      booking: { mode: "onsite", room_id: id, location: "", join_url: "", ends_at: to },
    } })
    expect(competing.ok(), await competing.text()).toBeTruthy()
    await page.getByRole("button", { name: "确认预约" }).click()
    await expect(page.getByRole("alert").filter({ hasText: "这间会议室刚被占用" })).toBeVisible()
    await expect(title).toHaveValue("组会 · 下周进度")
    await open.click()
    await expect(timeline.getByText("已占用", { exact: true })).toBeVisible()
    await page.setViewportSize({ width: 390, height: 844 })
    await expect(timeline).toHaveCount(0)
    await expect(schedule.getByRole("button", { name: start.slice(-5), exact: true })).toHaveCount(0)
    await schedule.getByRole("combobox", { name: "会议时长" }).selectOption("30")
    const free = schedule.locator(".slots button").first()
    await free.click()
    await expect(free).toHaveAttribute("aria-pressed", "true")
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
    await page.screenshot({ path: info.outputPath("room-slots-mobile.png"), animations: "disabled" })
    await apply.click()
    await page.getByRole("button", { name: "确认预约" }).click()
    await expect(page.getByTestId("booking-card")).toContainText(details.name)
  }
  finally {
    await page.request.put(`${directory}/${id}`, { headers, data: { ...details, active: false } })
  }
})

test("project picker handles a failed lookup and an empty directory without changing the draft", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  await page.setViewportSize({ width: 848, height: 700 })
  let reachable = false
  await page.route("**/meeting-rooms/availability?**", (route) => {
    return route.fulfill({ status: reachable ? 200 : 503, json: reachable ? [] : { detail: "Unavailable" } })
  })
  await page.goto("/labs/dev_lab/projects/quickstart/meetings")
  await page.getByRole("button", { name: "预约会议", exact: true }).click()
  const title = page.getByTestId("meeting-title").locator("input")
  await title.fill("预留实验讨论")
  const open = page.getByRole("button", { name: "查看空闲时间" })
  await open.focus()
  await page.keyboard.press("Enter")
  const picker = page.getByTestId("room-availability")
  await expect(picker.getByRole("alert")).toContainText("暂时无法读取")
  reachable = true
  await picker.getByRole("button", { name: /刷新|重试/ }).click()
  await expect(picker).toContainText("机构还没有登记会议室")
  await expect(picker.getByRole("button", { name: "使用此时段" })).toBeDisabled()
  await page.keyboard.press("Escape")
  await expect(picker).toHaveCount(0)
  await expect(open).toBeFocused()
  await expect(title).toHaveValue("预留实验讨论")
})

test("record a past booking from the list and calendar without replacing its agenda or guests", async ({ page, request }, info) => {
  test.skip(process.env.E2E_DEPLOYMENT_MODE !== "single_organization", "Single organization fixture")
  test.setTimeout(100000)
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  const login = await request.post("/api/signin_by_email", { data: {
    email: process.env.E2E_OWNER_EMAIL || "dev.owner@airalogy.dev",
    password: process.env.E2E_OWNER_PASSWORD || "AiralogyDev123!",
  } })
  const { token, user } = await login.json()
  const headers = { "Auth-Token": token }
  const { lab } = await (await request.get("/api/instance")).json()
  const uid = `record_${crypto.randomUUID().slice(0, 8)}`
  const project = await (await request.post("/api/projects", { headers, data: { lab_id: lab.id, uid, name: "会议补录 · 本地验收" } })).json()
  const contact = crypto.randomUUID()
  const createdPerson = await request.post("/api/project-people", { headers, data: {
    id: contact,
    project_id: project.id,
    name: "技术顾问",
    organization: "模拟机构",
  } })
  expect(createdPerson.ok(), await createdPerson.text()).toBeTruthy()
  const id = crypto.randomUUID()
  const start = new Date(Date.now() - 3 * 86400000)
  start.setUTCHours(7, 0, 0, 0)
  const planned = {
    id,
    title: "产品评审周会（模拟）",
    project_id: project.id,
    status: "planned",
    scheduled_at: start.toISOString(),
    booking: { mode: "onsite", ends_at: new Date(+start + 3600000).toISOString() },
    time_precision: "datetime",
    agenda: { body: "核对交付清单" },
    participants: [{ user_id: user.id, attendance: "invited" }, { name: "林舟（模拟）", attendance: "absent" }],
    visibility: "selected",
  }
  const created = await request.post("/api/meetings", { headers, data: planned })
  expect(created.ok(), await created.text()).toBeTruthy()
  const read = async () => (await request.get(`/api/meetings/${id}`, { headers })).json()
  const ui = (name: string) => page.getByTestId(name)
  const base = `/projects/${uid}/meetings`
  await page.goto(base)
  const row = ui("meeting-list-item").filter({ hasText: planned.title })
  await expect(row).toContainText("待确认召开")
  await row.getByRole("link", { name: "补录会议" }).click()
  await expect(ui("meeting-save")).toHaveText("保存并标记为已召开")
  await ui("meeting-cancel").click()
  await expect(ui("record-meeting")).toBeVisible()
  await page.reload()
  await expect(ui("record-prompt")).toBeVisible()
  await ui("record-prompt").getByText("改期").click()
  await expect(ui("booking-fields")).toBeVisible()
  await ui("meeting-cancel").click()
  await ui("record-prompt").getByText("取消会议").click()
  await expect(ui("meeting-save")).toHaveText("确认取消会议")
  await ui("meeting-cancel").click()
  await page.getByRole("button", { name: "放弃修改" }).click()
  await expect(ui("record-meeting")).toBeVisible()
  expect((await read()).status).toBe("planned")
  await expect(page.getByRole("dialog")).toHaveCount(0)
  await ui("record-prompt").scrollIntoViewIfNeeded()
  await page.screenshot({ path: info.outputPath("confirmation.png") })
  const date = await page.evaluate(iso => new Date(iso).toLocaleDateString("sv-SE"), planned.scheduled_at)
  const calendar = `/my-work?view=calendar&mode=day&date=${date}&project=${project.id}`
  for (const width of [1440, 390, 320]) {
    await page.setViewportSize({ width, height: 930 })
    await page.goto(calendar)
    await ui("work-calendar").getByRole("button", { name: /补录会议.*产品评审周会/ }).first().click()
    await expect(ui("meeting-record-time")).toBeVisible()
    await expect(ui("meeting-people")).toContainText("待确认")
    await expect(ui("meeting-people")).not.toContainText("已邀请")
    await expect(ui("attendance-row").getByRole("checkbox")).toHaveCount(2)
    await expect(ui("attendance").locator(".n-select")).toHaveCount(0)
    await expect(ui("meeting-title")).toHaveCount(0)
    await expect(ui("meeting-visibility")).toHaveCount(0)
    await ui("meeting-record-time").scrollIntoViewIfNeeded()
    await page.screenshot({ path: info.outputPath(`record-${width}.png`) })
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
    if (width !== 320)
      await ui("meeting-cancel").click()
  }
  const input = ui("meeting-record-time").locator("input")
  const old = await input.inputValue()
  await input.fill("2099-01-01T12:00")
  await expect(ui("meeting-save")).toBeDisabled()
  await input.fill(`${old.slice(0, -2)}05`)
  const roster = ui("attendance")
  const rows = ui("attendance-row")
  await ui("confirm-invitees").click()
  await expect(rows.first().getByRole("checkbox")).toBeChecked()
  await expect(rows.last()).toContainText("未参会")
  await rows.first().getByRole("checkbox").uncheck()
  await expect(rows.first()).toContainText("未参会")
  await rows.first().getByRole("checkbox").press("Space")
  await expect(rows.first()).toContainText("已参会")
  await rows.last().getByRole("button").click()
  await page.getByText("从名单移除", { exact: true }).click()
  await expect(rows).toHaveCount(1)
  await roster.getByRole("button", { name: "撤销", exact: true }).click()
  await expect(rows.last()).toContainText("未参会")
  await ui("add-walk-in").click()
  const picker = ui("walk-in-picker")
  await picker.locator(".n-select").click()
  await page.locator(".n-base-select-option").filter({ hasText: "技术顾问" }).click()
  await picker.getByRole("button", { name: "添加参会人" }).click()
  await expect(rows.last()).toContainText("技术顾问")
  await expect(rows.last().getByRole("checkbox")).toBeChecked()
  await ui("add-walk-in").click()
  await picker.getByRole("button", { name: "仅本次登记" }).click()
  await picker.getByPlaceholder("姓名（无需账号）").fill("临时访客")
  await picker.getByPlaceholder("单位（可选）").fill("模拟单位")
  await expect(ui("meeting-save")).toBeDisabled()
  await picker.getByRole("button", { name: "添加参会人" }).click()
  await expect(rows.last()).toContainText("临时访客")
  await expect(ui("meeting-people").locator("summary")).toContainText("已参会 3 / 4")
  await expect(rows.last().getByRole("checkbox")).toBeChecked()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
  await roster.screenshot({ path: info.outputPath("checked-mobile.png") })
  await ui("record-sources").locator("summary").click()
  const sources = ui("record-sources")
  await sources.locator("input[accept*='.srt']").setInputFiles({
    name: "minutes.srt",
    mimeType: "text/plain",
    buffer: Buffer.from("1\n00:00:00,000 --> 00:00:02,000\n访客：请核对首批清单。\n"),
  })
  const saveTranscript = sources.getByRole("button", { name: "保存", exact: true })
  await expect(saveTranscript).toBeVisible()
  await expect(ui("meeting-save")).toBeDisabled()
  await saveTranscript.click()
  await expect(sources).toContainText("请核对首批清单。")
  await expect(ui("meeting-save")).toBeEnabled()
  const minutes = "完成首批清单核对。"
  await ui("meeting-minutes").locator("[contenteditable=true]").first().fill(minutes)
  await ui("meeting-save").click()
  await expect(ui("meeting-reading").locator(".metadata")).toContainText("已召开")
  await expect(ui("record-prompt")).toHaveCount(0)
  await expect(ui("meeting-reading").locator(".minutes")).toContainText(minutes)
  const saved = await read()
  expect(saved).toMatchObject({ id, status: "held", revision: 2, visibility: "selected", agenda: planned.agenda })
  expect(new Date(saved.occurred_at).getTime()).toBe(+start + 300000)
  expect(new Date(saved.scheduled_at).getTime()).toBe(+start)
  expect(saved.participants.map((p: { attendance: string }) => p.attendance)).toEqual(["attended", "absent", "attended", "attended"])
  expect(saved.participants[2].person_id).toBe(contact)
  expect(saved.participants[3]).toMatchObject({ name: "临时访客", user_id: null, person_id: null })
  expect(saved.access).toEqual([])
  await page.reload()
  const people = ui("meeting-reading").locator(".attendees")
  await expect(people.locator(".present")).toContainText("技术顾问")
  await expect(people.locator(".present")).toContainText("临时访客")
  await expect(people.locator(".present")).not.toContainText("林舟")
  await expect(people).toContainText("未参会")
  await page.goto(base)
  await expect(ui("meeting-list-item")).toHaveCount(1)
  await expect(row).toContainText("已召开")
  await expect(row).toContainText("临时访客")
  await expect(row).not.toContainText("林舟")

  // The meeting is still in its planned time slot. Saving notes alone
  // must not certify the meeting, and the second save retains those notes.
  const ongoing = {
    ...planned,
    id: crypto.randomUUID(),
    scheduled_at: new Date(Date.now() - 600000).toISOString(),
    booking: { mode: "onsite", ends_at: new Date(Date.now() + 3600000).toISOString() },
  }
  expect((await request.post("/api/meetings", { headers, data: ongoing })).ok()).toBeTruthy()
  await page.goto(`${base}?meeting=${ongoing.id}`)
  await expect(ui("record-meeting")).toHaveText("记录会议")
  await ui("record-meeting").click()
  await ui("meeting-minutes").locator("[contenteditable=true]").first().fill("会中记录")
  const saveNotes = page.getByRole("button", { name: "暂存纪要" })
  await expect(saveNotes).toBeEnabled()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
  await saveNotes.click()
  await expect(ui("record-meeting")).toBeVisible()
  await expect(ui("meeting-reading").locator(".minutes")).toContainText("会中记录")
  await ui("record-meeting").click()
  await ui("meeting-save").click()
  await expect(ui("meeting-reading").locator(".metadata")).toContainText("已召开")
  await expect(ui("meeting-reading").locator(".minutes")).toContainText("会中记录")
  await expect(people).toContainText("待确认")
  await expect(people).not.toContainText("已参会")
  await ui("meeting-edit").click()
  await ui("meeting-people").locator("summary").click()
  await rows.first().getByRole("button").click()
  await page.getByText("标为未参会", { exact: true }).click()
  await ui("meeting-save").click()
  await expect(people).toContainText("未参会")
  await expect(people).not.toContainText("待确认")
})

test("record an organization booking without minutes and add them later", async ({ page }) => {
  test.setTimeout(60000)
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  await page.goto("/my-work?room=new&booking=1")
  const title = `会后补录（模拟）${Date.now()}`
  await page.getByRole("textbox", { name: "会议主题" }).fill(title)
  const org = page.getByRole("combobox", { name: "所属组织", exact: true })
  if (await org.isVisible())
    await org.selectOption({ index: 1 })
  const start = page.getByTestId("booking-fields").locator("input[type=datetime-local]").first()
  await start.fill("2025-01-08T09:00")
  await start.press("Tab")
  await page.getByRole("button", { name: "确认预约" }).click()
  const prompt = page.getByTestId("record-meeting")
  await expect(prompt).toHaveText("补录会议")
  await expect(page).toHaveURL(/room=[0-9a-f-]{36}/)
  const url = page.url()
  await page.goto(`${url}&tab=record`)
  const confirm = page.getByRole("button", { name: "保存并标记为已召开" })
  await expect(confirm).toBeVisible()
  await page.getByRole("button", { name: "取消", exact: true }).click()
  await prompt.click()
  await confirm.click()
  await expect(page.getByTestId("booking-card")).toContainText("已召开")
  await expect(prompt).toHaveCount(0)
  await expect(page).toHaveURL(url)
  await page.getByRole("button", { name: "修改", exact: true }).first().click()
  await page.getByTestId("organization-minutes-body").locator("[contenteditable=true]").first().fill("会后补充纪要")
  await page.getByRole("button", { name: "保存", exact: true }).first().click()
  await expect(page.locator(".meeting-prose")).toContainText("会后补充纪要")
  await expect(page.getByTestId("booking-card")).toContainText("已召开")
})
