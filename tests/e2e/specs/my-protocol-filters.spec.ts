import { expect, test } from "@playwright/test"

test("project and name filter all pages while keeping matching pins first", async ({ page }) => {
  const projects = ["Alpha", "Beta"].map((name, i) => ({
    id: `00000000-0000-4000-8000-00000000000${i}`,
    uid: name.toLowerCase(),
    name,
    lab_name: "Lab",
  }))
  const protocols = Array.from({ length: 23 }, (_, i) => {
    const project = projects[i < 12 ? 0 : 1]!
    return {
      id: `00000000-0000-4000-8001-${String(i).padStart(12, "0")}`,
      uid: `qc_${i}`,
      project_id: project.id,
      project,
      project_uid: project.uid,
      lab: { name: "Lab", uid: "lab" },
      lab_uid: "lab",
      name: `QC sample ${i}`,
      created_at: "2026-01-01T12:00:00Z",
      latest_version: "1.0.0",
    }
  })
  const pinned = protocols[22]!
  await page.route("**/api/pinned_items", route => route.fulfill({ json: {
    items: [{ id: 1, resource_type: 3, resource_id: pinned.id, resource: pinned }],
    total: 1,
  } }))
  await page.route(`**/api/protocols/${pinned.id}`, route => route.fulfill({ json: pinned }))
  await page.route("**/api/users/*/protocols?**", (route) => {
    const q = new URL(route.request().url()).searchParams
    const list = protocols.filter(p => (!q.get("project_id") || p.project_id === q.get("project_id"))
      && p.name.toLowerCase().includes((q.get("name") || "").toLowerCase())
      && !q.getAll("exclude_id").includes(p.id))
    const offset = Number(q.get("offset"))
    return route.fulfill({ json: { projects, protocols: list.slice(offset, offset + 10), total_count: list.length } })
  })
  await page.goto("/protocols/my")
  const rows = page.locator(".protocol-list-item")
  await expect(rows).toHaveCount(10)
  await expect(rows.first()).toContainText(pinned.name)
  await page.locator(".n-pagination-item").getByText("2", { exact: true }).click()
  await expect(rows.first()).toContainText("QC sample 9")
  await page.getByTestId("protocol-project-filter").click()
  await page.locator(".n-base-select-option").getByText("Beta", { exact: true }).click()
  await expect(rows.first()).toContainText(pinned.name)
  await expect(rows.nth(1)).toContainText("QC sample 12")
  const search = page.getByRole("textbox", { name: "Search protocol name" })
  await search.fill("sample 1")
  await expect(rows).toHaveCount(8)
  await expect(rows.first()).toContainText("QC sample 12")
  await page.reload()
  await expect(search).toHaveValue("sample 1")
  await expect(rows).toHaveCount(8)
  await search.fill("missing")
  await expect(page.getByText("No protocols match these filters.")).toBeVisible()
  await expect(rows).toHaveCount(0)
  await page.getByRole("button", { name: "Clear filters" }).click()
  await expect(search).toHaveValue("")
  await expect(page).toHaveURL(/\/protocols\/my$/)
  await expect(rows).toHaveCount(10)
  await expect(rows.first()).toContainText(pinned.name)
  await expect(rows.filter({ hasText: pinned.name })).toHaveCount(1)
  // Results from Alpha return alongside the pinned Beta protocol.
  await expect(rows.nth(1)).toContainText("QC sample 0")
  await page.locator(".n-pagination-item").getByText("2", { exact: true }).click()
  await expect(rows.first()).toContainText("QC sample 9")
  await expect(rows.filter({ hasText: pinned.name })).toHaveCount(0)
})
