import { expect, test } from "@playwright/test"
import { loadFixtures } from "./fixtures"

for (const device of [
  { label: "desktop", width: 1280, height: 900, zone: "UTC", day: "2024-04-01" },
  { label: "phone", width: 390, height: 844, zone: "Asia/Shanghai", day: "2024-04-02" },
]) {
  test.describe(device.label, () => {
    test.use({ viewport: { width: device.width, height: device.height }, timezoneId: device.zone })

    test("shared research activity agrees with selected local day in all three logs", async ({ page }, testInfo) => {
      // Six full page loads across personal, organization and project logs.
      test.setTimeout(150_000)
      await page.addInitScript(() =>
        localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })),
      )
      const { lab, project } = await loadFixtures()
      const login = await page.request.post("/api/signin_by_email", { data: { email: "dev.owner@airalogy.dev", password: "AiralogyDev123!" } })
      expect(login.ok()).toBeTruthy()
      const headers = { "Auth-Token": (await login.json()).token }
      const metadata = await page.request.get("/api/projects/by_uid", { headers, params: { lab_uid: lab.uid, project_uid: project.uid } })
      expect(metadata.ok()).toBeTruthy()
      const projectName = (await metadata.json()).name
      const title = `Synthetic cross-scope log ${crypto.randomUUID()}`
      const saved = await page.request.post("/api/research-log/entries", {
        headers,
        data: { scope_type: "project", project_id: project.id, kind: "progress", title, occurred_at: "2024-04-01T16:30:00Z" },
      })
      expect(saved.ok(), await saved.text()).toBeTruthy()
      for (const path of [
        "/users/dev_owner/records",
        `/labs/${lab.uid}/records`,
        `/labs/${lab.uid}/projects/${project.uid}/records`,
      ]) {
        await page.goto(path)
        const activity = page.getByTestId("research-activity")
        const currentYear = await page.evaluate(() => new Date().getFullYear())
        await expect(activity.locator(`[data-date="${currentYear}-01-01"]`)).toHaveCount(1)
        const newestDay = activity.locator("[data-date]").last()
        await expect(newestDay).toBeInViewport()
        await page.goto(`${path}?day=${device.day}&source=document`)
        const cell = activity.locator(`[data-date="${device.day}"]`)
        await expect(cell).toBeEnabled()
        await activity.getByTestId("activity-clear-date").click()
        await cell.click()
        await expect(activity.getByTestId("activity-list-title")).toContainText(device.day)
        await expect(activity.getByRole("heading", { name: title, exact: true })).toBeVisible()
        const count = Number(await cell.getAttribute("data-count"))
        expect(count).toBeGreaterThan(0)
        await expect(activity.getByTestId("activity-list-title")).toContainText(`(${count})`)
        expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true)
        if (path.startsWith("/users/")) {
          await activity.screenshot({ path: testInfo.outputPath(`personal-${device.label}.png`), animations: "disabled" })
          const projectFilter = page.locator(".record-diary-project-filter")
          await projectFilter.click()
          await projectFilter.locator("input").fill(projectName)
          const filtered = page.waitForResponse(response => response.url().includes("/research-log/summary")
            && new URL(response.url()).searchParams.get("filter_project_uid") === project.uid)
          await page.locator(".n-base-select-menu:visible .n-base-select-option").filter({ hasText: projectName }).first().click()
          expect((await filtered).ok()).toBeTruthy()
          await expect(activity.getByRole("heading", { name: title, exact: true })).toBeVisible()
        }
      }
    })
  })
}

test("another profile keeps its Record-only view and can retry a failed summary", async ({ page }) => {
  const summaryPath = /\/api\/users\/[^/]+\/records\/summary(?:\?|$)/
  await page.route(summaryPath, route => route.fulfill({ status: 503, body: "{}" }))
  await page.goto("/users/dev_viewer/records")
  await expect(page.getByTestId("research-activity")).toHaveCount(0)
  const alert = page.locator(".record-diary-heatmap").getByRole("alert")
  await expect(alert).toBeVisible()
  await page.unroute(summaryPath)
  await alert.getByRole("button").click()
  await expect(page.getByTestId("activity-heatmap")).toBeVisible()
  await expect(alert).toHaveCount(0)
})
