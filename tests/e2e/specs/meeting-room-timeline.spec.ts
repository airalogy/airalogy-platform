import { expect, test } from "@playwright/test"

test.use({ timezoneId: "Asia/Shanghai" })

test("reselect a highlighted room interval and reject drags that overlap a reservation", async ({ page }, info) => {
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  await page.setViewportSize({ width: 848, height: 985 })
  const longName = `三号会议室 · ${"跨学科项目联合讨论区".repeat(6)}`
  await page.route("**/meeting-rooms/availability?**", (route) => {
    const midnight = Date.parse(new URL(route.request().url()).searchParams.get("start")!)
    const at = (hour: number) => new Date(midnight + hour * 3600000).toISOString()
    const rooms = ["一号会议室", "二号会议室", longName].map((name, i) => ({
      id: String(i + 1),
      name,
      address: "",
      capacity: 6,
      active: true,
      occupied: i === 1 ? [{ start: at(12), end: at(13) }] : [],
    }))
    return route.fulfill({ json: rooms })
  })
  await page.goto("/my-work?room=new&booking=1")
  const org = page.getByRole("combobox", { name: "所属组织", exact: true })
  if (await org.isVisible())
    await org.selectOption({ index: 1 })
  await page.getByRole("button", { name: "查看空闲时间" }).click()
  const picker = page.getByTestId("room-availability")
  await picker.getByRole("button", { name: "后一天" }).click()
  await picker.getByRole("checkbox", { name: "显示全天" }).uncheck()
  const timeline = picker.getByTestId("room-timeline")
  const selection = picker.locator("footer")
  const apply = picker.getByRole("button", { name: "使用此时段" })
  const busy = timeline.getByLabel("已占用 · 12:00–13:00", { exact: true })
  await expect(busy).toBeVisible()
  const roomLabel = timeline.getByRole("rowheader", { name: longName })
  await expect(roomLabel.getByTitle(longName)).toBeVisible()
  expect((await roomLabel.boundingBox())!.width).toBeLessThan(240)
  expect(await picker.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true)
  await expect(apply).toBeInViewport({ ratio: 1 })
  // Use visible hour and room labels so gestures also work in a horizontally scrolled timeline.
  async function drag(room: string, from: number, to: number, whileHeld?: (moveTo: (hour: number) => Promise<void>) => Promise<void>) {
    const row = timeline.getByRole("rowheader", { name: room })
    const coordinate = async (hour: number) => {
      const label = timeline.locator(".ec-header .ec-slot").filter({ has: page.getByText(`${String(Math.floor(hour)).padStart(2, "0")}:00`, { exact: true }) })
      const rect = (await label.boundingBox())!
      return rect.x + rect.width * (hour % 1 + 0.25)
    }
    await row.scrollIntoViewIfNeeded()
    const bounds = (await row.boundingBox())!
    const y = bounds.y + bounds.height / 2
    const start = await coordinate(from)
    const end = await coordinate(to)
    await page.mouse.move(start, y)
    await page.mouse.down()
    await page.mouse.move(end, y, { steps: 10 })
    await whileHeld?.(async hour => page.mouse.move(await coordinate(hour), y, { steps: 8 }))
    await page.mouse.up()
  }
  const band = timeline.locator(".ec-preview")
  async function inspectBand(room: string, interval: string, minutes: number, status: string) {
    await expect(band).toBeVisible()
    const row = (await timeline.getByRole("rowheader", { name: room }).boundingBox())!
    const box = (await band.boundingBox())!
    expect(box.height).toBeGreaterThan(row.height * 0.7)
    expect(Math.abs((box.y + box.height / 2) - (row.y + row.height / 2))).toBeLessThan(3)
    expect(box.width).toBeCloseTo(minutes, 0) // Each half hour occupies 30 CSS pixels.
    await expect(selection).toContainText(room)
    await expect(selection).toContainText(interval)
    await expect(selection).toContainText(`${minutes} 分钟`)
    await expect(selection).toContainText(status)
    await expect(apply).toBeDisabled()
  }
  await drag("一号会议室", 11, 11.5, async () => {
    await picker.screenshot({ path: info.outputPath("room-drag-in-progress.png"), animations: "disabled" })
    await inspectBand("一号会议室", "11:00–12:00", 60, "正在选择")
  })
  await expect(selection).toContainText("一号会议室 11:00–12:00")
  await drag("一号会议室", 11, 12.5)
  await expect(selection).toContainText("一号会议室 11:00–13:00")
  await expect(timeline.getByLabel("已选时段 · 11:00–13:00", { exact: true })).toBeVisible()
  await drag(longName, 12.5, 11, () => inspectBand(longName, "11:00–13:00", 120, "正在选择"))
  await expect(selection).toContainText(`${longName} 11:00–13:00`)

  // Crossing and leaving a reservation must update the same gesture before pointer-up.
  await drag("二号会议室", 11, 11.5, async (moveTo) => {
    await inspectBand("二号会议室", "11:00–12:00", 60, "正在选择")
    await moveTo(12)
    await inspectBand("二号会议室", "11:00–12:30", 90, "不可预约")
    await expect(band).toHaveCSS("border-top-style", "dashed")
    await moveTo(11)
    await inspectBand("二号会议室", "11:00–11:30", 30, "正在选择")
    await expect(band).toHaveCSS("border-top-style", "solid")
  })
  await expect(selection).toContainText("二号会议室 11:00–11:30")
  await expect(apply).toBeEnabled()
  // A cancelled pointer leaves the previous selection untouched.
  await drag("一号会议室", 14, 15, async () => {
    await expect(selection).toContainText("正在选择")
    await page.evaluate(() => window.dispatchEvent(new PointerEvent("pointercancel", { isPrimary: true })))
    await expect(band).toHaveCount(0)
    await expect(selection).toContainText("二号会议室 11:00–11:30")
    await expect(apply).toBeEnabled()
  })

  for (const [from, to] of [[12, 13], [11.5, 12], [12.5, 12.5]]) {
    await drag("二号会议室", from, to, from === 11.5
      ? async () => {
        await inspectBand("二号会议室", "11:30–12:30", 60, "不可预约")
        await picker.screenshot({ path: info.outputPath("room-drag-overlap.png"), animations: "disabled" })
      }
      : undefined)
    await expect(selection).toContainText("二号会议室")
    await expect(selection).toContainText("12:00–13:00 已占用")
    await expect(apply).toBeDisabled()
    await expect(timeline.getByText("已选时段", { exact: true })).toHaveCount(0)
    await expect(timeline.locator(".ec-preview")).toHaveCount(0)
    await expect(busy).toBeVisible()
  }
  await picker.screenshot({ path: info.outputPath("room-drag-conflict.png"), animations: "disabled" })
  await drag("二号会议室", 13, 13.5)
  await expect(selection).toContainText("二号会议室 13:00–14:00")
  await picker.screenshot({ path: info.outputPath("room-drag-selected.png"), animations: "disabled" })
  await apply.click()
  const fields = page.getByTestId("booking-fields")
  await expect(fields.getByTestId("meeting-location").locator("input")).toHaveValue("二号会议室")
  await expect(fields.locator("input[type=datetime-local]").first()).toHaveValue(/T13:00$/)
  await expect(fields.locator("input[type=datetime-local]").last()).toHaveValue(/T14:00$/)
})
