import { expect, test } from "@playwright/test"

test("reports can be pinned individually and never trigger a model on navigation", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 920 })
  const ui = (id: string) => page.getByTestId(id)
  let pinned: string[] = []
  let requests = 0
  await page.route("**/api/workspace/navigation", async (route) => {
    if (route.request().method() === "PUT") {
      const body = route.request().postDataJSON()
      expect(body.entry).toBe("work-reports")
      pinned = body.pinned ? [body.entry] : []
    }
    await route.fulfill({ json: { pinned } })
  })
  await page.route("**/api/aira/skills/activity-review/analyze", async (route) => {
    requests++
    await route.abort()
  })
  await page.route("**/api/research-documents?*", async (route) => {
    const params = new URL(route.request().url()).searchParams
    if (!params.has("work_reports"))
      return route.fallback()
    expect(params.get("scope_type")).toBe("personal")
    expect(params.get("work_reports")).toBe("true")
    await route.fulfill({ json: { items: [], total_count: 0, can_write: true } })
  })
  await page.goto("/my-work?view=todos&scope=mine&period=all")
  await expect(ui("work-tab-todos")).toHaveAttribute("aria-current", "page")
  await expect(ui("nav-entry-work-reports")).toHaveCount(0)
  await ui("work-tab-reports").click()
  await expect(ui("work-reports").locator(".empty")).toBeVisible()
  await expect(ui("nav-entry-my-work")).toHaveAttribute("aria-current", "page")
  await ui("workspace-more").click()
  await ui("nav-pin-work-reports").click()
  await expect(ui("nav-pin-work-reports")).toHaveAttribute("aria-pressed", "true")
  await page.keyboard.press("Escape")
  await expect(ui("nav-entry-work-reports")).toHaveAttribute("aria-current", "page")
  await ui("nav-entry-my-work").click()
  await expect(ui("work-tab-todos")).toHaveAttribute("aria-current", "page")
  await ui("nav-entry-work-reports").click()
  await expect(ui("work-tab-reports")).toHaveAttribute("aria-current", "page")
  await page.setViewportSize({ width: 360, height: 810 })
  await ui("write-week").click()
  await expect(page).toHaveURL(/activity-review\?report=week/)
  await expect(ui("work-tab-review")).toHaveAttribute("aria-current", "page")
  const picker = ui("review-report-draft")
  // Multi-organization accounts may need to choose an organization first.
  await expect(picker.or(page.locator("#review-filters:visible"))).toBeVisible()
  if (await picker.isVisible()) {
    await ui("report-manual").click()
    await expect(ui("report-body").locator(".ProseMirror")).not.toHaveText("")
    await page.keyboard.press("Escape")
  }
  await ui("work-tab-reports").click()
  await ui("write-custom").click()
  await expect(page).toHaveURL(/activity-review\?report=custom/)
  await expect(ui("work-tab-review")).toHaveAttribute("aria-current", "page")
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1)
  expect(requests).toBe(0)
})
