import { readFileSync } from "node:fs"
import { expect, test } from "@playwright/test"

const en = JSON.parse(readFileSync(new URL("../../../packages/shared/src/locales/langs/en-us.json", import.meta.url), "utf8"))
const zh = JSON.parse(readFileSync(new URL("../../../packages/shared/src/locales/langs/zh-cn.json", import.meta.url), "utf8"))

const uninitializedOrganization = {
  deployment_mode: "single_organization",
  single_lab: true,
  single_organization: true,
  initialized: false,
  signup_mode: "invite_only",
  bootstrap_token_required: false,
  site_url: "http://localhost",
  lab_structure_mode: "flat",
  organization_structure_mode: "flat",
  documentation_profile: "customer_managed",
  documentation_url: "/docs/",
  support_url: "",
  ai_enabled: false,
  sms_login_enabled: false,
  sms_signup_required: false,
  enabled_chat_models: [],
  lab: null,
  organization: null,
  default_organization_uid: "synthetic_company",
  default_organization_name: "Synthetic Company",
  default_organization_type: "company",
}

// Mock only an uninitialized instance; never reset or bootstrap the running instance.
test.use({ storageState: { cookies: [], origins: [] } })

test.beforeEach(async ({ page }) => {
  await page.route("**/api/check_user_uid?**", route => route.fulfill({ json: { result: true } }))
})

for (const [locale, messages] of [["zh-CN", zh], ["en-US", en]] as const) {
  test(`setup confirms deployment identity without allowing a rename (${locale})`, async ({ page }, testInfo) => {
    await page.addInitScript(lang => localStorage.setItem("lang", JSON.stringify({ data: lang, expire: null })), locale)
    await page.route("**/api/instance", route => route.fulfill({
      json: uninitializedOrganization,
    }))
    await page.route("**/api/instance/bootstrap", route => route.fulfill({
      status: 409,
      json: { detail: "The configured organization identifier has changed. Reload setup and confirm it before continuing." },
    }))
    await page.goto("/setup")
    const labels = messages.page.instance
    const organization = page.getByRole("group", { name: messages.page.organization.setupSection, exact: true })
    const firstProject = page.getByRole("group", { name: labels.firstProject, exact: true })
    const projectName = page.getByTestId("setup-project-name").locator("input")
    await expect(firstProject).toContainText(labels.firstProjectHint.replace("{name}", labels.defaultProjectName))
    await expect(projectName).toHaveValue("")
    await expect(projectName).toHaveAttribute("placeholder", labels.defaultProjectName)
    await expect(projectName).toHaveAttribute("maxlength", "64")
    const administrator = page.getByRole("group", { name: labels.administratorAccount, exact: true })
    await expect(organization.getByTestId("setup-organization-name")).toBeVisible()
    await expect(administrator).toContainText(labels.administratorAccountHint)
    await expect(administrator).toContainText(labels.personalUsername)
    await expect(administrator.getByTestId("setup-organization-name")).toHaveCount(0)
    const identifier = page.getByTestId("setup-organization-uid").locator("input")
    await expect(identifier).toHaveValue("synthetic_company")
    await expect(identifier).toHaveAttribute("readonly")
    await expect(page.locator("#setup-organization-uid-hint")).toHaveText(messages.page.organization.setupUidHint)
    for (const width of [1440, 390]) {
      await page.setViewportSize({ width, height: 980 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
      await page.screenshot({ path: testInfo.outputPath(`setup-${locale}-${width}.png`), fullPage: true })
    }
    await page.getByTestId("setup-organization-name").locator("input").fill("  研  ")
    await page.getByPlaceholder(labels.administratorNamePlaceholder, { exact: true }).fill("Synthetic Owner")
    const username = page.getByPlaceholder(labels.personalUsernamePlaceholder, { exact: true })
    await username.fill("synthetic_company")
    await username.press("Tab")
    await expect(administrator.getByText(labels.personalUsernameDistinct, { exact: true })).toBeVisible()
    await username.fill("synthetic_owner")
    await expect(administrator).toContainText(messages.page.login.common.optionalEmail)
    if (locale === "en-US")
      await page.getByPlaceholder(labels.email, { exact: true }).fill("owner@example.org")
    await page.getByPlaceholder(labels.password, { exact: true }).fill("Synthetic123!")
    await page.getByPlaceholder(labels.confirmPassword, { exact: true }).fill("Synthetic123!")
    let submissions = 0
    page.on("request", (request) => {
      if (request.url().endsWith("/api/instance/bootstrap"))
        submissions++
    })
    const nameInput = page.getByTestId("setup-organization-name").locator("input")
    await nameInput.fill("   ")
    await page.getByRole("button", { name: labels.completeSetup, exact: true }).click()
    await expect(organization.locator(".n-form-item-feedback__line")).toBeVisible()
    expect(submissions).toBe(0)
    await nameInput.fill("  研  ")
    await projectName.fill("AB")
    await page.getByRole("button", { name: labels.completeSetup, exact: true }).click()
    await expect(firstProject.getByText(labels.firstProjectNameLength)).toBeVisible()
    expect(submissions).toBe(0)
    await projectName.fill(locale === "zh-CN" ? "  眼镜研发  " : "   ")
    const submission = page.waitForRequest(r => r.url().endsWith("/api/instance/bootstrap"))
    await page.getByRole("button", { name: labels.completeSetup, exact: true }).click()
    const request = await submission
    expect(request.postDataJSON().email).toBe(locale === "en-US" ? "owner@example.org" : undefined)
    expect(request.postDataJSON()).toMatchObject({
      organization_uid: "synthetic_company",
      organization_name: "研",
      organization_type: "company",
      project_name: locale === "zh-CN" ? "眼镜研发" : "General",
      name: "Synthetic Owner",
      username: "synthetic_owner",
    })
    await expect(page).toHaveURL(/\/setup$/)
    await expect(identifier).toHaveValue("synthetic_company")
    await expect(page.getByTestId("setup-organization-name").locator("input")).toHaveValue("  研  ")
  })
}

test("setup language switch explains the code and preserves entered values", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 390, height: 980 })
  await page.route("**/api/instance", route => route.fulfill({
    json: { ...uninitializedOrganization, bootstrap_token_required: true },
  }))
  let submissions = 0
  await page.route("**/api/instance/bootstrap", (route) => {
    submissions++
    return route.fulfill({ status: 409, json: { detail: "Synthetic setup must not create an account" } })
  })
  await page.goto("/setup")
  const code = page.getByPlaceholder(en.page.instance.setupCodePlaceholder, { exact: true })
  await code.fill("synthetic-setup-code")
  const projectName = page.getByTestId("setup-project-name").locator("input")
  await projectName.fill("Synthetic optics")
  await page.getByPlaceholder(en.page.instance.administratorNamePlaceholder, { exact: true }).fill("Synthetic Owner")
  await page.getByPlaceholder(en.page.instance.password, { exact: true }).fill("Synthetic123!")
  await expect(page.locator("#setup-code-hint")).toHaveText(en.page.instance.setupCodeHint)
  await expect(code).toHaveAttribute("aria-describedby", "setup-code-hint")

  await page.getByRole("button", { name: "中文", exact: true }).click()
  await expect(page.getByRole("button", { name: "中文", exact: true })).toHaveAttribute("aria-pressed", "true")
  await expect(page.getByRole("button", { name: "English", exact: true })).toHaveAttribute("aria-pressed", "false")
  await expect(page.getByRole("heading", { name: zh.page.organization.labels.page_instance_setupTitle })).toBeVisible()
  await expect(page.getByRole("group", { name: zh.page.instance.deploymentVerification, exact: true })).toBeVisible()
  await expect(page.locator("#setup-code-hint")).toHaveText(zh.page.instance.setupCodeHint)
  await expect(projectName).toHaveValue("Synthetic optics")
  await expect(projectName).toHaveAttribute("placeholder", "通用项目")
  await expect(page.getByPlaceholder(zh.page.instance.setupCodePlaceholder, { exact: true })).toHaveValue("synthetic-setup-code")
  await expect(page.getByPlaceholder(zh.page.instance.administratorNamePlaceholder, { exact: true })).toHaveValue("Synthetic Owner")
  await expect(page.getByPlaceholder(zh.page.instance.password, { exact: true })).toHaveValue("Synthetic123!")
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
  const username = page.getByPlaceholder(zh.page.instance.personalUsernamePlaceholder, { exact: true })
  await username.fill("synthetic_company")
  await username.press("Tab")
  await expect(page.getByText(zh.page.instance.personalUsernameDistinct, { exact: true })).toBeVisible()
  expect(submissions).toBe(0)
  await page.screenshot({ path: testInfo.outputPath("setup-code-zh-mobile.png"), fullPage: true })

  await page.reload()
  await expect(page.getByRole("heading", { name: zh.page.organization.labels.page_instance_setupTitle })).toBeVisible()
  await page.setViewportSize({ width: 1440, height: 980 })
  await page.getByRole("button", { name: "English", exact: true }).press("Enter")
  await expect(page.getByRole("heading", { name: en.page.organization.labels.page_instance_setupTitle })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
  expect(submissions).toBe(0)
})

test("blank Chinese first project uses the localized default in legacy laboratory setup", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  await page.route("**/api/instance", route => route.fulfill({ json: { ...uninitializedOrganization, deployment_mode: "single_lab", single_organization: false } }))
  await page.route("**/api/instance/bootstrap", route => route.fulfill({ status: 409, json: { detail: "Synthetic preview only" } }))
  await page.goto("/setup")
  const labels = zh.page.instance
  await expect(page.getByTestId("setup-project-name").locator("input")).toHaveValue("")
  await page.getByPlaceholder(labels.administratorNamePlaceholder, { exact: true }).fill("Synthetic Owner")
  await page.getByPlaceholder(labels.personalUsernamePlaceholder, { exact: true }).fill("synthetic_owner")
  await page.getByPlaceholder(labels.email, { exact: true }).fill("owner@example.org")
  await page.getByPlaceholder(labels.password, { exact: true }).fill("Synthetic123!")
  await page.getByPlaceholder(labels.confirmPassword, { exact: true }).fill("Synthetic123!")
  const submitted = page.waitForRequest(r => r.url().endsWith("/api/instance/bootstrap"))
  await page.getByRole("button", { name: labels.completeSetup, exact: true }).click()
  const payload = (await submitted).postDataJSON()
  expect(payload.project_name).toBe("通用项目")
  expect(payload.organization_name).toBeUndefined()
})

test("single-organization login submits a username without email validation", async ({ page }) => {
  await page.route("**/api/instance", route => route.fulfill({
    json: { ...uninitializedOrganization, initialized: true },
  }))
  await page.route("**/api/signin_by_password", route => route.fulfill({
    status: 400,
    json: { detail: "Synthetic login" },
  }))
  await page.goto("/login")
  await page.getByTestId("login-email").locator("input").fill("synthetic_owner")
  await page.getByTestId("login-password").locator("input").fill("Synthetic123!")
  const submitted = page.waitForRequest(r => r.url().endsWith("/api/signin_by_password"))
  await page.getByTestId("login-submit").click()
  expect((await submitted).postDataJSON()).toEqual({ identifier: "synthetic_owner", password: "Synthetic123!" })
})
