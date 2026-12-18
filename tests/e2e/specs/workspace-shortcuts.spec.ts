import { randomUUID } from "node:crypto"
import { expect, test } from "@playwright/test"
import { mockAIEnabled } from "./fixtures"

test("the sidebar reopens the exact draft, keeps its focus and never deletes hidden work", async ({ page, browser }, testInfo) => {
  test.setTimeout(120000)
  await page.setViewportSize({ width: 1440, height: 960 })
  const root = process.env.E2E_DEPLOYMENT_MODE?.startsWith("single") ? "/projects/quickstart" : "/labs/dev_lab/projects/quickstart"
  const add = `${root}/protocols/drug_response_ic50_en/add?newRecord=true`
  const marker = randomUUID().slice(0, 6)
  const field = page.locator('#form-research_variable-study_id [data-rec-focus-key="var:study_id"]')
  const pin = page.getByTestId("pin-current")
  const pinned = page.getByTestId("sidebar-pinned")
  const resume = page.getByTestId("sidebar-resume")
  const keys: string[] = []
  for (const value of ["A", "B"]) {
    await page.goto(add)
    await expect(page.getByTestId("record-save-draft")).toBeEnabled()
    const key = new URL(page.url()).searchParams.get("draft")!
    expect(key).toBeTruthy()
    keys.push(key)
    await field.fill(marker + value)
    await page.getByTestId("record-save-draft").click()
    await expect(pin).toBeEnabled()
    await expect(resume.locator(`a[href*="${key}"]`)).toBeVisible()
    if (value === "A") {
      await pin.click()
      await expect(pin).toHaveAttribute("aria-pressed", "true")
      await expect(resume.locator(`a[href*="${key}"]`)).toHaveCount(0)
    }
  }
  const first = `a[href*="${keys[0]}"]`
  const second = `a[href*="${keys[1]}"]`
  await page.goto(`${root}/overview`)
  await expect(pinned.locator(first)).toBeVisible()
  await expect(resume.locator(second)).toBeVisible()
  await page.screenshot({ path: testInfo.outputPath("sidebar-desktop.png"), animations: "disabled" })
  await pinned.locator(first).click()
  await expect(field).toHaveValue(`${marker}A`)
  // The recorder can display the same field in both the text and the form.
  await expect(page.locator('[data-rec-focus-key="var:study_id"]:focus')).toHaveValue(`${marker}A`)
  await resume.locator(second).click()
  await expect(field).toHaveValue(`${marker}B`)
  const link = await resume.locator(second).getAttribute("href")
  const row = resume.locator(".shortcut").filter({ has: page.locator(second) })
  await row.hover()
  await row.getByRole("button").last().click()
  await expect(resume.locator(second)).toHaveCount(0)
  await page.reload()
  await expect(pinned.locator(first)).toBeVisible()
  await expect(resume.locator(second)).toHaveCount(0)
  await page.goto(link!)
  await expect(field).toHaveValue(`${marker}B`)
  await page.getByTestId("collapse-sidebar").click()
  await expect(pinned).toBeHidden()
  await page.reload()
  await expect(page.getByTestId("workspace-menu-trigger")).toBeVisible()
  await page.getByTestId("workspace-menu-trigger").click()
  await expect(pinned.locator(first)).toBeVisible()
  const storageState = await page.context().storageState()
  for (const origin of storageState.origins)
    origin.localStorage = origin.localStorage.filter(e => ["token", "userInfo", "lang"].includes(e.name))
  const other = await browser.newContext({ storageState, viewport: { width: 390, height: 844 } })
  try {
    const mobile = await other.newPage()
    await mobile.goto(new URL(`${root}/overview`, page.url()).href)
    await mobile.getByTestId("workspace-menu-trigger").click()
    await expect(mobile.getByTestId("sidebar-pinned").locator(first)).toBeVisible()
    await mobile.screenshot({ path: testInfo.outputPath("sidebar-phone.png"), animations: "disabled" })
    await mobile.getByTestId("sidebar-pinned").locator(first).click()
    await expect(mobile.getByTestId("workspace-sidebar")).toBeHidden()
    await expect(mobile.locator('[data-rec-focus-key="var:study_id"]').first()).toHaveValue(`${marker}A`)
    await mobile.getByTestId("pin-current").click()
    await expect(mobile.getByTestId("pin-current")).toHaveAttribute("aria-pressed", "false")
    await mobile.reload()
    await expect(mobile.locator('[data-rec-focus-key="var:study_id"]').first()).toHaveValue(`${marker}A`)
  }
  finally {
    await other.close()
  }
})

test("Aira stays beside New when scrolling or collapsing and toggles the same project draft", async ({ page }) => {
  await mockAIEnabled(page, () => true, { 2: "qwen3.5-plus" })
  await page.route("**/api/aira/skills?*", route => route.fulfill({ json: { "project-question": {} } }))
  await page.setViewportSize({ width: 1440, height: 600 })
  const root = process.env.E2E_DEPLOYMENT_MODE?.startsWith("single") ? "/projects/quickstart" : "/labs/dev_lab/projects/quickstart"
  await page.goto(`${root}/overview`)
  await expect(page.getByTestId("project-header")).toBeVisible()
  const sidebar = page.getByTestId("workspace-sidebar")
  const trigger = sidebar.getByTestId("header-aira")
  await expect(trigger).toBeVisible()
  const position = await trigger.boundingBox()
  await sidebar.locator(".sidebar-scroll").evaluate(el => el.scrollTop = el.scrollHeight)
  await expect(trigger).toBeInViewport({ ratio: 1 })
  expect(await trigger.boundingBox()).toEqual(position)
  await trigger.click()
  const panel = page.getByTestId("project-aira-panel")
  const input = panel.getByRole("textbox")
  await expect(input).toBeVisible()
  await input.fill("Unsent draft")
  await expect(page.locator("[data-aira-docked=true]")).toHaveCount(1)
  await trigger.click()
  await expect(panel).toBeHidden()
  await sidebar.getByTestId("collapse-sidebar").click()
  await expect(trigger).toHaveAccessibleName("Aira")
  await trigger.click()
  await expect(input).toHaveValue("Unsent draft")
  await expect(page.locator("[data-aira-docked=true]")).toHaveCount(1)
  await expect(page).toHaveURL(/\/overview$/)
  await trigger.click()
  await expect(panel).toBeHidden()
})
