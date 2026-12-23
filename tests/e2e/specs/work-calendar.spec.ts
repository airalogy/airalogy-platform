import { randomUUID } from "node:crypto"
import { expect, test } from "@playwright/test"

test("the personal calendar is pinnable, editable and usable on small screens", async ({ page }, testInfo) => {
  test.setTimeout(120000)
  const title = `准备周会材料 ${randomUUID().slice(0, 6)}`
  const ui = (id: string) => page.getByTestId(id)
  const calendar = ui("work-calendar")
  await page.setViewportSize({ width: 1440, height: 960 })
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  await page.goto("/my-work?view=todos")
  await ui("work-tab-calendar").click()
  await expect(calendar).toBeVisible()
  await ui("workspace-more").click()
  const pin = ui("nav-pin-work-calendar")
  const pinned = await pin.getAttribute("aria-pressed")
  if (pinned !== "true")
    await pin.click()
  await expect(pin).toHaveAttribute("aria-pressed", "true")
  await page.keyboard.press("Escape")
  await page.reload()
  await expect(ui("nav-entry-work-calendar")).toHaveAttribute("aria-current", "page")
  if (pinned !== "true") {
    await ui("workspace-more").click()
    await pin.click()
    await expect(pin).toHaveAttribute("aria-pressed", "false")
    await page.keyboard.press("Escape")
  }
  await ui("calendar-create").click()
  const form = ui("personal-form")
  await form.locator("input").first().fill(title)
  await form.locator("textarea").fill("个人备注")
  await form.locator("[type=submit]").click()
  await expect(form).toHaveCount(0)
  await expect(calendar.getByText(title, { exact: true }).first()).toBeVisible()
  for (const m of ["week", "day", "month"]) {
    await ui(`calendar-${m}`).click()
    const event = page.getByText(title, { exact: true }).filter({ visible: true }).first()
    if (m === "month") {
      const overflow = calendar.getByRole("button", { name: /^\+\d+$/ }).first()
      await expect(event.or(overflow).first()).toBeVisible()
      if (!await event.isVisible())
        await overflow.click()
    }
    await expect(event).toBeVisible()
    await page.screenshot({ path: testInfo.outputPath(`desktop-${m}.png`), animations: "disabled" })
  }
  await page.goto("/home")
  await expect(ui("home-agenda")).toContainText(title)
  await ui("home-agenda").getByRole("link", { name: /查看日历/ }).click()
  for (const width of [390, 320]) {
    await page.setViewportSize({ width, height: 860 })
    for (const m of ["week", "month", "day"]) {
      await ui(`calendar-${m}`).click()
      await expect(calendar.getByText(title).first()).toBeVisible()
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
      await page.screenshot({ path: testInfo.outputPath(`mobile-${width}-${m}.png`), animations: "disabled" })
    }
  }
  await calendar.getByText(title).first().click()
  await expect(form.locator("textarea")).toHaveValue("个人备注")
  await form.locator("input").first().fill(`${title} 修改`)
  await form.locator(".n-checkbox").click()
  await expect(form.locator("input[type=date]").first()).toHaveValue(/^\d{4}-\d{2}-\d{2}$/)
  await form.locator("[type=submit]").click()
  await expect(calendar.getByText(`${title} 修改`)).toBeVisible()
  await page.reload()
  await calendar.getByText(`${title} 修改`).click()
  await form.getByRole("button", { name: "删除" }).click()
  await page.locator(".n-popconfirm__action button").last().click()
  await expect(form).toHaveCount(0)
  await expect(calendar.getByText(`${title} 修改`)).toHaveCount(0)
})

test("the all-day row initializes both dates and narrow English controls fit", async ({ page }, testInfo) => {
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "en-US", expire: null })))
  await page.setViewportSize({ width: 1280, height: 900 })
  await page.goto("/my-work?view=calendar&mode=day&date=2030-01-15")
  const calendar = page.getByTestId("work-calendar")
  await calendar.locator(".ec-all-day .ec-day").first().click()
  const form = page.getByTestId("personal-form")
  const dates = form.locator("input[type=date]")
  await expect(dates).toHaveCount(2)
  for (const date of await dates.all())
    await expect(date).toHaveValue("2030-01-15")
  await form.getByRole("button", { name: "Cancel" }).click()
  await page.setViewportSize({ width: 320, height: 800 })
  await expect(calendar.getByRole("button", { name: "New event" })).toBeVisible()
  for (const m of ["day", "week", "month"]) {
    await page.getByTestId(`calendar-${m}`).click()
    await expect(page).toHaveURL(new RegExp(`mode=${m}`))
    await expect(calendar.locator(".ec")).toHaveCount(0)
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
    await page.screenshot({ path: testInfo.outputPath(`en-320-${m}.png`), animations: "disabled" })
  }
})
