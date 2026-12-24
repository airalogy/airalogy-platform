import { expect, test } from "@playwright/test"

for (const scope of ["project", "organization"] as const) {
  test(`schedule and reopen a ${scope} meeting`, async ({ page }, info) => {
    await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
    const project = scope === "project"
    const home = project ? "/labs/dev_lab/projects/quickstart/meetings" : "/my-work?view=meetings"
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
    const edit = page.getByRole("button", { name: "修改", exact: true }).first()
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
