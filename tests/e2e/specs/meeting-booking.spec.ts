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
    await expect(card).toContainText("预约信息")
    const edit = page.getByRole("button", { name: "修改", exact: true }).first()
    await edit.click()
    await box.locator("input[type=\"datetime-local\"]").first().fill("2032-04-02T09:00")
    await box.locator("input[type=\"datetime-local\"]").first().press("Tab")
    await page.getByRole("button", { name: "保存", exact: true }).first().click()
    await expect(card).toContainText("2032")
    await edit.click()
    if (project) {
      await page.getByTestId("meeting-status").click()
      await page.locator(".n-base-select-option").filter({ hasText: "已取消" }).click()
    }
    else {
      await page.locator("select").filter({ has: page.locator("option[value=cancelled]") }).selectOption("cancelled")
    }
    await page.getByRole("button", { name: "保存", exact: true }).first().click()
    await expect(card).toContainText("已取消")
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
