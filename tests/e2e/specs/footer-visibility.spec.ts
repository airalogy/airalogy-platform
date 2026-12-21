import type { Locator } from "@playwright/test"
import { expect, test } from "@playwright/test"
import { loadFixtures, openWorkspaceLog } from "./fixtures"

async function expectConfiguredCompliance(footer: Locator) {
  if (process.env.VITE_CHINA_COMPLIANCE_FOOTER !== "Y")
    return
  if (process.env.VITE_ICP_RECORD_NUMBER) {
    await expect(footer.getByRole("link", { name: process.env.VITE_ICP_RECORD_NUMBER, exact: true }))
      .toHaveAttribute("href", process.env.VITE_ICP_RECORD_URL || "https://beian.miit.gov.cn/")
  }
  if (process.env.VITE_POLICE_RECORD_NUMBER)
    await expect(footer).toContainText(process.env.VITE_POLICE_RECORD_NUMBER)
}

for (const width of [390, 1440]) {
  test(`cached preferences leave the signed-in workspace footer-free at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 })
    await page.addInitScript(() => {
      localStorage.setItem("themeSettings", JSON.stringify({ data: { footer: { visible: true, fixed: true, height: 400, right: true } }, expire: null }))
      localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null }))
    })
    for (const path of ["/home", "/protocols/my"]) {
      await page.goto(path)
      const menu = page.getByTestId("workspace-menu-trigger")
      if (width === 390)
        await menu.click()
      const about = page.getByTestId("workspace-about")
      await expect(about).toBeInViewport()
      await expect(page.getByRole("contentinfo")).toHaveCount(0)
      await about.click()
      const dialog = page.getByRole("dialog", { name: "关于 Airalogy" })
      await expect(dialog).toContainText("杭州渊楠科技有限公司 版权所有")
      await expectConfiguredCompliance(dialog)
      await expect(dialog).not.toContainText(/合作伙伴|AiraXiv/)
      await expect(dialog.getByRole("link", { name: "产品官网" })).toHaveAttribute("href", "https://airalogy.com/")
      await page.reload()
      await expect(width === 390 ? menu : about).toBeVisible()
      await expect(page.getByRole("contentinfo")).toHaveCount(0)
    }
  })
}

test("About and help remain reachable in the expanded sidebar, rail and mobile drawer", async ({ page }, testInfo) => {
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "en-US", expire: null })))
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto("/protocols/my")
  const header = page.getByRole("banner")
  const sidebar = page.getByTestId("workspace-sidebar")
  const about = sidebar.getByRole("button", { name: "About Airalogy" })
  const dialog = page.getByRole("dialog", { name: "About Airalogy" })
  for (const width of [1440, 820, 755, 390, 320]) {
    await page.setViewportSize({ width, height: width === 320 ? 480 : 800 })
    if (width <= 800) {
      await expect(header).toHaveCSS("background-color", "rgb(246, 249, 255)")
      await header.getByTestId("workspace-menu-trigger").click()
    }
    else {
      await expect(header).toBeHidden()
    }
    await expect(about).toBeInViewport({ ratio: 1 })
    if (width === 820)
      await expect(about).toHaveText("")
    else
      await expect(about).toContainText("About Airalogy")
    await expect(page.getByRole("contentinfo")).toHaveCount(0)
    await page.screenshot({ path: testInfo.outputPath(`sidebar-${width}.png`), animations: "disabled" })
    await about.click()
    await expect(dialog).toBeVisible()
    await expect(dialog).toContainText("Hangzhou Airalogy Technology Co., Ltd.")
    await expect(dialog).not.toContainText(/Partners|AiraXiv/)
    await expect(dialog.getByRole("link", { name: "Product website" })).toHaveAttribute("href", "https://airalogy.com/en/")
    await expect(dialog).toBeInViewport({ ratio: 0.99 })
    await expectConfiguredCompliance(dialog)
    await page.screenshot({ path: testInfo.outputPath(`about-${width}.png`), animations: "disabled" })
    expect(await dialog.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1)
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1)
    if (width === 320) {
      const copyright = dialog.getByText(/Hangzhou Airalogy Technology/)
      await copyright.scrollIntoViewIfNeeded()
      await expect(copyright).toBeInViewport()
      const close = dialog.getByRole("button", { name: "Close", exact: true })
      await expect(close).toBeInViewport({ ratio: 1 })
      await close.click()
    }
    else {
      await page.keyboard.press("Escape")
    }
    await expect(dialog).toBeHidden()
    await expect(width <= 800 ? header.getByTestId("workspace-menu-trigger") : about).toBeFocused()
  }

  await header.getByTestId("workspace-menu-trigger").click()
  await about.click()
  await dialog.getByRole("link", { name: "Help Center" }).click()
  await expect(page).toHaveURL(/\/help$/)
  await expect(page.getByRole("heading", { name: "Help Center" })).toBeVisible()
  await expect(dialog).toBeHidden()
})

test("About stays usable without a version endpoint", async ({ page }) => {
  await page.route("**/api/system/version", route => route.fulfill({ status: 404, json: { detail: "Not Found" } }))
  await page.goto("/home")
  await page.getByTestId("workspace-about").click()
  const dialog = page.getByTestId("workspace-about-dialog")
  await expect(dialog).toContainText(/版本暂不可用|Version unavailable/i)
  await expect(dialog.getByTestId("platform-version-details").getByRole("button")).toHaveCount(0)
  await expect(dialog.getByRole("link", { name: /产品官网|Product website/ })).toBeVisible()
})

test("leaving a Record report keeps the workspace footer-free", async ({ page }) => {
  const fixtures = await loadFixtures()
  const record = fixtures.schema_governance
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "en-US", expire: null })))
  const root = process.env.E2E_DEPLOYMENT_MODE?.startsWith("single") ? "" : `/labs/${fixtures.lab.uid}`
  await page.goto(`${root}/projects/${fixtures.project.uid}/protocols/${record.protocol_uid}/v${record.source_version}/record/${record.record_id}/v${record.record_version}`)
  await expect(page.getByRole("button", { name: "Revise", exact: true })).toBeVisible()
  await expect(page.getByRole("contentinfo")).toHaveCount(0)
  await openWorkspaceLog(page, "Log")
  await expect(page.getByTestId("workspace-about")).toBeVisible()
  await expect(page.getByRole("contentinfo")).toHaveCount(0)
})

test.describe("anonymous landing page", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test("authentication pages use a compact footer without partner or brand links", async ({ page }) => {
    const paths = process.env.E2E_DEPLOYMENT_MODE?.startsWith("single") ? ["/login"] : ["/login", "/sign-up"]
    for (const path of paths) {
      await page.goto(path)
      const footer = page.getByRole("contentinfo")
      await expect(footer.getByTestId("platform-version")).toBeVisible()
      await expect(footer.getByRole("link", { name: /Airalogy|AiraXiv/ })).toHaveCount(0)
      await expectConfiguredCompliance(footer)
    }
  })

  test("a fixed public footer reserves its actual height after wrapping", async ({ page }) => {
    test.skip(process.env.E2E_DEPLOYMENT_MODE?.startsWith("single") === true, "Single-organization landing redirects to sign-in")
    await page.addInitScript(() => {
      localStorage.setItem("themeSettings", JSON.stringify({ data: { footer: { visible: true, fixed: true, height: 400, right: true } }, expire: null }))
    })
    await page.goto("/")
    const footer = page.getByRole("contentinfo")
    await expect(footer).toHaveCSS("position", "absolute")
    await expect(footer.getByRole("link", { name: "Airalogy", exact: true })).toBeVisible()
    await expect(footer).not.toContainText(/合作伙伴|Partners|AiraXiv/)
    for (const width of [1440, 820, 320]) {
      await page.setViewportSize({ width, height: 900 })
      await expect.poll(() => footer.evaluate((el) => {
        const spacer = el.nextElementSibling
        return spacer ? Math.abs(el.getBoundingClientRect().height - spacer.getBoundingClientRect().height) : Infinity
      })).toBeLessThanOrEqual(1)
      await footer.scrollIntoViewIfNeeded()
      await expect(footer.getByTestId("platform-version")).toBeInViewport({ ratio: 0.99 })
      expect(await footer.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1)
    }
  })

  test("company and configured compliance footer survive stale theme storage", async ({ page }, testInfo) => {
    await page.setViewportSize({ width: 390, height: 844 })
    await page.addInitScript(() => {
      localStorage.setItem("themeSettings", JSON.stringify({ data: { footer: { visible: false } }, expire: null }))
      localStorage.setItem("lang", JSON.stringify({ data: "en-US", expire: null }))
    })
    await page.goto("/")
    const footer = page.getByRole("contentinfo")
    await expect(footer).toContainText("Hangzhou Airalogy Technology Co., Ltd.")
    await expectConfiguredCompliance(footer)
    await footer.scrollIntoViewIfNeeded()
    await expect(footer).toBeInViewport()
    await page.screenshot({ path: testInfo.outputPath("landing-footer.png") })
  })
})
