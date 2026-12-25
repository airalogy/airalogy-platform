import { expect, test } from "@playwright/test"
import { loadFixtures } from "./fixtures"

test("my protocols shows each Protocol's Lab and Project", async ({ page }) => {
  // Other specs may import newer Protocols into different Projects.
  const { project } = await loadFixtures()
  await page.goto(`/protocols/my?project=${project.id}`)

  const filters = page.getByRole("search", { name: "Search protocol name" })
  await expect(filters.getByRole("textbox", { name: "Search protocol name" })).toHaveValue("")
  await expect(filters.getByTestId("protocol-project-filter")).toBeVisible()

  const ownershipPaths = page.getByTestId("protocol-ownership-path")
  await expect(ownershipPaths.first()).toBeVisible()
  await expect(ownershipPaths.first()).toContainText("Dev Demo Lab")
  await expect(ownershipPaths.first()).toContainText("Quickstart Protocol Testing")

  const links = ownershipPaths.first().getByRole("link")
  await expect(links.nth(0)).toHaveAttribute("href", "/orgs/dev_lab/projects")
  await expect(links.nth(1)).toHaveAttribute(
    "href",
    "/orgs/dev_lab/projects/quickstart/protocols",
  )
})
