import { expect, test } from "@playwright/test"

test("document center filters multiple projects and requires a single destination", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "en-US", expire: null })))
  const scopes = [
    { scope_type: "personal", name: "", can_write: true },
    { scope_type: "lab", lab_id: "team", name: "Sample team", can_write: true },
    ...["Alpha", "Beta", "Gamma"].map(name => ({
      scope_type: "project",
      lab_id: "team",
      project_id: name,
      name: `Sample team / ${name}`,
      can_write: true,
    })),
  ]
  await page.route("**/api/document-templates/scopes", route => route.fulfill({ json: { items: scopes } }))
  await page.route(/\/api\/research-documents\?/, async (route) => {
    const params = new URL(route.request().url()).searchParams
    const range = params.get("scope_type")
    const ids = params.getAll("project_ids")
    const items = scopes.filter(s => range === "all" || (range === "projects"
      ? "project_id" in s && (!ids.length || ids.includes(s.project_id))
      : s.scope_type === range && (!("project_id" in s) || s.project_id === params.get("project_id"))))
      .map(s => ({
        id: s.name || "personal",
        scope_type: s.scope_type,
        scope_name: s.name,
        project_document_url: "project_id" in s ? `/projects/${s.project_id}/documents?read=sample&standalone=1` : null,
        title: "Research notes",
        kind: "document",
        state: "draft",
        tags: [],
        occurred_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      }))
    await route.fulfill({ json: { items, total_count: items.length, can_write: range === "personal" || range === "project" } })
  })
  const ui = (id: string) => page.getByTestId(id)
  await page.goto("/research-documents?tab=documents&range=all")
  await expect(ui("document-origin")).toHaveCount(5)
  await expect(ui("document-origin").first()).toContainText("Only you")
  await expect(ui("document-origin").nth(1)).toContainText("Sample team")
  await expect(ui("document-origin").first()).not.toHaveAttribute("href")
  await expect(ui("document-origin").nth(1)).not.toHaveAttribute("href")
  await expect(ui("document-origin").nth(2)).toHaveAttribute("href", "/projects/Alpha/documents?read=sample&standalone=1")
  await expect(ui("document-origin").nth(2)).not.toHaveAttribute("target", "_blank")
  await expect(ui("document-list-more")).toHaveCount(0)
  await expect(ui("document-import")).toHaveCount(0)
  await ui("documents-location-project").click()
  await expect(ui("document-origin")).toHaveCount(3)
  await ui("documents-scope").click()
  const options = page.locator(".n-base-select-option:visible")
  await options.filter({ hasText: "Alpha" }).click()
  await expect(page).toHaveURL(/project_id=Alpha/)
  await expect(ui("research-document-link")).toHaveCount(1)
  await expect(ui("document-import")).toBeVisible()
  if (!await options.count())
    await ui("documents-scope").click()
  await options.filter({ hasText: "Beta" }).click()
  await expect(ui("document-range-hint")).toHaveText("2 projects selected")
  await page.keyboard.press("Escape")
  await page.reload()
  await expect(ui("document-origin")).toHaveCount(2)
  await expect(ui("document-origin").first()).toContainText("Alpha")
  await expect(ui("document-origin").last()).toContainText("Beta")
  await ui("new-research-document").click()
  await expect(ui("create-document-confirm")).toBeDisabled()
  await ui("document-destination").click()
  await expect(options).toHaveCount(2)
  await options.filter({ hasText: "Beta" }).click()
  await expect(ui("create-document-confirm")).toBeEnabled()
  await expect(page.getByRole("dialog").getByTestId("document-audience")).toContainText("Beta")
})

test("document and template creation share the primary button and fit narrow screens", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "en-US", expire: null })))
  await page.setViewportSize({ width: 320, height: 850 })
  await page.goto("/research-documents?tab=documents")
  const button = page.getByTestId("new-research-document")
  await expect(button).toHaveCSS("background-color", "rgb(23, 101, 214)")
  await expect(page.getByTestId("document-import")).toBeVisible()
  const title = page.getByTestId("document-list-toolbar").getByRole("heading")
  expect(await title.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true)
  const templateTab = page.locator("#research-templates-tab")
  await templateTab.click()
  const create = page.getByTestId("new-document-template")
  await expect(create).toHaveCSS("background-color", "rgb(23, 101, 214)")
  await expect(create).toHaveCSS("color", "rgb(255, 255, 255)")
  await expect(create).toHaveCSS("border-radius", "8px")
  await create.hover()
  await expect(create).toHaveCSS("background-color", "rgb(18, 88, 191)")
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true)
})
