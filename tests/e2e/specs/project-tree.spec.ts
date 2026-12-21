import { expect, test } from "@playwright/test"
import { loadFixtures } from "./fixtures"

test("projects keep separate branches, long titles and page-local roots", async ({ page }, testInfo) => {
  const { lab } = await loadFixtures()
  const single = process.env.E2E_DEPLOYMENT_MODE?.startsWith("single")
  const path = single ? "/projects/my" : `/orgs/${lab.uid}/projects`
  const longName = "ImageQualityAssessmentProtocol"
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "en-US", expire: null })))
  await page.route("**/api/projects?**", async (route) => {
    const response = await route.fetch()
    const result = await response.json()
    const sample = result.projects[0]
    const project = (id: string, name: string, parentId?: string) => ({
      ...sample,
      id,
      uid: id,
      name,
      parent_project_id: parentId,
      parent_project_name: null,
      description: "",
    })
    // Children can arrive before their parent. A page may also omit the parent entirely.
    const projects = [
      { ...project("detail", longName, "left"), organization_readable: true, organization_reader: true },
      project("root", "Imaging"),
      project("left", "Analysis", "root"),
      project("right", "Review", "root"),
      project("other", "Archive", "right"),
      project("isolated", "Separate project", "previous_page"),
    ]
    await route.fulfill({ response, json: { ...result, projects, total_count: 12 } })
  })
  await page.goto(path)
  const rows = page.getByTestId("project-row")
  await expect(rows).toHaveCount(6)
  await expect(rows.nth(2)).toContainText(longName)
  await expect(rows.nth(5)).toContainText("Separate project")
  await expect(page.locator(".n-pagination").first()).toBeVisible()
  await expect(rows.nth(2).getByRole("button")).toHaveCount(0)
  for (const width of [1360, 320]) {
    await page.setViewportSize({ width, height: 900 })
    if (!single) {
      const filters = page.getByTestId("project-filters")
      await expect.poll(() => filters.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1)
    }
    await expect.poll(() => rows.evaluateAll(items => items.every(row => row.scrollWidth <= row.clientWidth + 1))).toBe(true)
    await page.screenshot({ path: testInfo.outputPath(`branches-${width}.png`), animations: "disabled" })
  }
  await rows.nth(1).getByRole("button", { name: /Collapse.*Analysis/ }).click()
  await expect(rows.nth(2)).toBeHidden()
  await expect(rows.nth(4)).toBeVisible()
  await rows.first().locator("button[aria-expanded]").click()
  await expect(rows.nth(4)).toBeHidden()
  await expect(rows.nth(5)).toBeVisible()
})
