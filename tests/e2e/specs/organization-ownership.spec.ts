import { expect, test } from "@playwright/test"

test.skip(process.env.E2E_DEPLOYMENT_MODE !== "single_organization", "Single-organization ownership")

test("the owner proposes and can withdraw a handover from the settings Danger Zone", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  const successor = "01900000-0000-7000-8000-000000000002"
  let pending = false
  await page.route("**/api/instance/ownership**", async (route) => {
    if (route.request().method() === "POST") {
      if (route.request().url().endsWith("/cancel")) {
        pending = false
      }
      else {
        expect(route.request().postDataJSON()).toEqual({ successor_id: successor, password: "Synthetic123!" })
        pending = true
      }
      return route.fulfill({ json: { success: true } })
    }
    return route.fulfill({ json: {
      can_start: true,
      candidates: [{ id: successor, username: "next_admin", name: "接任者" }],
      transfers: pending
        ? [{ id: "handover", previous_owner: "owner", successor: "next_admin", is_recipient: false, status: "pending", recovery: false, expires_at: "2030-01-01T00:00:00Z" }]
        : [],
    } })
  })
  await page.goto("/organization/members")
  await expect(page.getByRole("button", { name: "邀请成员" })).toBeVisible()
  await expect(page.getByText("组织所有权交接", { exact: true })).toHaveCount(0)
  await page.goto("/organization/settings")
  await expect(page.getByRole("heading", { name: "危险区域" })).toBeVisible()
  await expect(page.getByTestId("ownership-successor")).toBeHidden()
  await page.getByText("组织所有权交接", { exact: true }).click()
  await page.getByTestId("ownership-successor").click()
  await page.getByText("接任者 (@next_admin)", { exact: true }).last().click()
  await page.getByTestId("ownership-password").locator("input").fill("Synthetic123!")
  await page.getByRole("button", { name: "发起交接" }).click()
  await expect(page.getByText("由 owner 转交给 next_admin。", { exact: false })).toBeVisible()
  await page.getByRole("button", { name: "撤回交接" }).click()
  await expect.poll(() => pending).toBeFalsy()
})

test("a nominated member can decline recovery without access to settings", async ({ browser }) => {
  const page = await browser.newPage({ storageState: { cookies: [], origins: [] } })
  try {
    await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
    await page.goto("/login")
    await page.getByTestId("login-email").locator("input").fill("dev.viewer@airalogy.dev")
    await page.getByTestId("login-password").locator("input").fill("AiralogyDev123!")
    await page.getByTestId("login-submit").click()
    await expect(page).not.toHaveURL(/\/login/)
    let pending = true
    await page.route("**/api/instance/ownership**", (route) => {
      if (route.request().method() === "POST") {
        expect(route.request().url()).toMatch(/\/recovery-request\/cancel$/)
        pending = false
        return route.fulfill({ json: { success: true } })
      }
      return route.fulfill({ json: {
        can_start: false,
        candidates: [],
        transfers: pending
          ? [{ id: "recovery-request", previous_owner: "owner", successor: "dev_viewer", is_recipient: true, status: "pending", recovery: true, expires_at: "2030-01-01T00:00:00Z" }]
          : [],
      } })
    })
    await page.goto("/organization/members")
    await expect(page.locator(".n-tabs-tab[data-name=\"lab-settings\"]")).toHaveCount(0)
    await expect(page.getByRole("heading", { name: "危险区域" })).toBeVisible()
    await expect(page.getByTestId("ownership-password").locator("input")).toBeVisible()
    await expect(page.getByTestId("ownership-successor")).toHaveCount(0)
    await page.getByRole("button", { name: "拒绝接任" }).click()
    await expect(page.getByRole("heading", { name: "危险区域" })).toHaveCount(0)
  }
  finally {
    await page.close()
  }
})
