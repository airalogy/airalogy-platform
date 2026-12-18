import type { Page } from "@playwright/test"
import { expect, test } from "@playwright/test"

async function getShellWidths(page: Page) {
  const sidebar = page.getByTestId("workspace-sidebar")
  await expect(page.getByTestId("app-shell-header")).toBeHidden()
  const content = page.getByTestId("app-shell-content")
  await expect(sidebar).toBeVisible()
  await expect(content).toBeVisible()

  const [sidebarBox, contentBox] = await Promise.all([
    sidebar.boundingBox(),
    content.boundingBox(),
  ])
  expect(sidebarBox).not.toBeNull()
  expect(contentBox).not.toBeNull()

  return {
    sidebar: Math.round(sidebarBox!.width),
    content: Math.round(contentBox!.width),
  }
}

test("workspace pages share the same wide application shell", async ({ page }) => {
  await page.setViewportSize({ width: 2000, height: 1000 })

  await page.goto("/home")
  const home = await getShellWidths(page)

  await page.goto("/protocols/my")
  const protocols = await getShellWidths(page)

  expect(protocols).toEqual(home)
  expect(protocols.sidebar).toBe(232)
  expect(protocols.content).toBeGreaterThan(1536)
})
