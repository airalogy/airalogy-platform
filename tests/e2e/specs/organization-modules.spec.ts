import { expect, test } from "@playwright/test"

test.skip(!process.env.E2E_DEPLOYMENT_MODE?.startsWith("single"), "Single-organization navigation")

test("module availability follows the organization without overwriting personal pins", async ({ page }) => {
  test.setTimeout(150000)
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  const ui = (key: string) => page.getByTestId(key)
  const setting = (key: string) => ui(`module-${key}`).getByRole("switch")
  // Use the actual catalogue, but keep changes isolated from other browser workers.
  const disabled = new Set<string>()
  let revision = 0
  let writes = 0
  let conflict = false
  let catalog: { items: { key: string, enabled: boolean, requested: boolean, missing: string[] }[] }
  await page.route("**/api/workspace/navigation", async (route) => {
    expect(route.request().method()).toBe("GET")
    await route.fulfill({ json: { pinned: ["work-reports", "my-meetings", "purchases"] } })
  })
  await page.route(/\/api\/organizations\/[^?]+\/modules(\/[^?]+)?$/, async (route) => {
    const request = route.request()
    if (request.method() === "GET") {
      const response = await route.fetch()
      expect(response.ok()).toBeTruthy()
      catalog = await response.json()
    }
    else {
      expect(request.method()).toBe("PUT")
      const key = new URL(request.url()).pathname.split("/").pop()!
      const data = request.postDataJSON()
      expect(data.revision).toBe(revision)
      revision++
      if (conflict) {
        conflict = false
        await route.fulfill({ status: 409, json: { detail: "stale" } })
        return
      }
      writes++
      if (data.enabled)
        disabled.delete(key)
      else
        disabled.add(key)
    }
    const copy = structuredClone(catalog)
    for (const item of copy.items) {
      if (disabled.has(item.key))
        item.enabled = item.requested = false
      if (item.key === "feishu" && disabled.has("meetings")) {
        item.missing = ["meetings"]
        item.enabled = false
      }
    }
    await route.fulfill({ json: { ...copy, revision } })
  })
  const path = "/organization/settings?panel=modules"
  const confirm = () => page.getByRole("button", { name: "确认关闭", exact: true }).click()
  await page.goto(path)
  await expect(ui("module-workspace")).toContainText("始终启用")
  await expect(ui("nav-entry-work-reports")).toBeVisible()
  await setting("reports").click()
  await page.getByRole("dialog").getByRole("button", { name: "取消", exact: true }).click()
  expect(writes).toBe(0)
  await setting("reports").click()
  await confirm()
  await expect(ui("module-reports")).toContainText("已关闭")
  await expect(ui("nav-entry-work-reports")).toHaveCount(0)
  await expect(ui("nav-entry-my-meetings")).toBeVisible()
  await page.goto("/my-work?view=reports")
  await expect(ui("module-unavailable")).toBeVisible()
  await expect(ui("work-tab-reports")).toHaveCount(0)
  await expect(ui("work-tab-review")).toBeVisible()
  await page.goto(path)
  await expect(ui("module-reports")).toContainText("已关闭")
  await setting("reports").click()
  await expect(ui("nav-entry-work-reports")).toBeVisible()
  await setting("meetings").click()
  await confirm()
  await expect(ui("module-feishu")).toContainText("需先启用会议管理")
  await expect(ui("nav-entry-my-meetings")).toHaveCount(0)
  await expect(ui("nav-entry-purchases")).toBeVisible()
  await setting("inventory").click()
  await confirm()
  await expect(ui("module-inventory")).toContainText("已关闭")
  await ui("nav-entry-purchases").click()
  await expect(ui("procurement")).toBeVisible()
  await expect(ui("resource-tab-inventory")).toHaveCount(0)
  await expect(ui("procurement")).not.toContainText("请登记库存")
  await page.setViewportSize({ width: 375, height: 812 })
  await ui("procurement").getByRole("button", { name: "新请购" }).click()
  await expect(ui("procurement").locator("form")).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1)
  await page.goto(path)
  await expect(ui("module-meetings")).toContainText("已关闭")
  conflict = true
  await setting("meetings").click()
  await expect(page.getByText(/设置已由其他管理员更新/)).toBeVisible()
  await expect(ui("module-meetings")).toContainText("已关闭")
  await setting("meetings").click()
  await expect(ui("module-meetings")).toContainText("已启用")
  await ui("module-finance").getByRole("button").click()
  await expect(ui("finance-settings")).toBeInViewport()
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1)
  expect(writes).toBe(5)
})
