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
