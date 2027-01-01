import type { Page } from "@playwright/test"
import { readFileSync } from "node:fs"
import { expect, test } from "@playwright/test"
import { selectVisibleOption } from "./fixtures"

const zh = JSON.parse(readFileSync(new URL("../../../packages/shared/src/locales/langs/zh-cn.json", import.meta.url), "utf8"))
test.skip(process.env.E2E_DEPLOYMENT_MODE !== "single_organization", "Uses an isolated single-organization deployment")
test.use({ storageState: { cookies: [], origins: [] } })
test.beforeEach(({ page }) => page.setDefaultTimeout(15000))

async function login(page: Page, account: "owner" | "viewer") {
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  await page.goto("/login")
  await page.getByTestId("login-email").locator("input").fill(`dev.${account}@airalogy.dev`)
  await page.getByTestId("login-password").locator("input").fill("AiralogyDev123!")
  await page.getByTestId("login-submit").click()
  await expect(page).not.toHaveURL(/\/login/)
}

for (const width of [1440, 390]) {
  test(`people directory and departments share one management tab and preserve bookmarks at ${width}px`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: 900 })
    await login(page, "owner")
    await page.goto("/organization")
    await expect(page).toHaveURL(/\/organization\/members$/)
    let withTeam = false
    const team = { id: 7, parent_unit_id: null, name: "验收研发组", uid: "qa_research", unit_type: "research_group", members: [] }
    await page.route("**/api/access/labs/*/organizational-units", route => route.fulfill({
      json: { organizational_units: withTeam ? [team] : [] },
    }))
    const active = page.locator(".n-tabs-tab--active")
    await expect(active).toContainText("人员与团队")
    const views = page.getByRole("navigation", { name: "人员与团队" })
    const directory = views.getByRole("link", { name: "人员名单" })
    const teams = views.getByRole("link", { name: "部门与团队" })
    await expect(directory).toHaveAttribute("aria-current", "page")
    await page.getByRole("radiogroup").getByText("外部协作者", { exact: true }).click()
    await page.getByRole("radiogroup").getByText("全部", { exact: true }).click()
    await expect(page.getByRole("button", { name: "邀请成员", exact: true })).toBeVisible()

    await teams.click()
    await expect(page.getByText("还没有部门或团队")).toBeVisible()
    await expect(active).toContainText("人员与团队")
    await expect(teams).toHaveAttribute("aria-current", "page")
    await expect(page.getByText("选择部门或团队以查看成员")).toHaveCount(0)
    await expect(page.getByRole("button", { name: "邀请成员", exact: true })).toHaveCount(0)
    const create = page.getByRole("button", { name: "创建部门或团队", exact: true })
    await expect(create).toBeInViewport()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true)
    await page.screenshot({ path: testInfo.outputPath(`people-teams-${width}.png`), animations: "disabled" })
    await create.click()
    await expect(page.getByRole("dialog")).toContainText("创建部门或团队")
    await page.getByRole("button", { name: "取消", exact: true }).click()
    withTeam = true
    await page.goto("/organization/teams")
    await expect(page).toHaveURL(/\/organization\/organization$/)
    await page.getByText("验收研发组 · 课题组", { exact: true }).click()
    await expect(page.getByRole("heading", { name: "验收研发组" })).toBeVisible()
    await expect(page.getByRole("button", { name: "添加成员", exact: true })).toBeVisible()
    await directory.click()
    // Vue Router must commit this history entry before Back can restore the team view.
    await expect(directory).toHaveAttribute("aria-current", "page")
    await page.goBack()
    await expect(teams).toHaveAttribute("aria-current", "page")
  })
}

test("an ordinary member can browse departments without a create action", async ({ page }) => {
  await login(page, "viewer")
  await page.route("**/api/access/labs/*/organizational-units", route => route.fulfill({ json: { organizational_units: [] } }))
  await page.goto("/organization/organization")
  await expect(page.getByText("还没有部门或团队")).toBeVisible()
  await expect(page.getByRole("button", { name: "创建部门或团队" })).toHaveCount(0)
  await page.getByRole("link", { name: "人员名单", exact: true }).click()
  await expect(page.getByRole("link", { name: "人员名单", exact: true })).toHaveAttribute("aria-current", "page")
  await expect(page.getByRole("button", { name: "邀请成员" })).toHaveCount(0)
})

test("owner can reach management directly and save a one-character name without changing its UID", async ({ page }, testInfo) => {
  await login(page, "owner")
  const status = await (await page.request.get("/api/instance")).json()
  const original = status.organization
  await page.setViewportSize({ width: 1440, height: 980 })
  await page.getByTestId("organization-management-entry").click()
  await expect(page).toHaveURL(/\/organization\/members$/)
  await page.locator('.n-tabs-tab[data-name="lab-settings"]').click()
  const input = page.getByTestId("organization-settings-name").locator("input")
  const uid = page.getByTestId("organization-settings-uid").locator("input")
  await expect(uid).toHaveValue(original.uid)
  await expect(uid).toHaveAttribute("readonly")
  const originalDescription = await page.locator("textarea").first().inputValue()
  let auth: string | undefined
  let updates = 0
  page.on("request", (request) => {
    if (request.method() === "PUT" && request.url().endsWith(`/organizations/${original.id}`))
      updates++
  })
  try {
    await input.fill(" \t ")
    await page.getByRole("button", { name: zh.page.labs.settingsPage.saveAction, exact: true }).click()
    await expect(page.locator(".n-form-item-feedback__line").first()).toBeVisible()
    expect(updates).toBe(0)
    await input.fill("  研  ")
    const saved = page.waitForResponse(response => response.request().method() === "PUT" && response.url().endsWith(`/organizations/${original.id}`))
    await page.getByRole("button", { name: zh.page.labs.settingsPage.saveAction, exact: true }).click()
    const response = await saved
    auth = (await response.request().allHeaders())["auth-token"]
    expect(response.ok(), await response.text()).toBeTruthy()
    expect(response.request().postDataJSON().name).toBe("研")
    await expect(page.getByTestId("single-lab-identity")).toHaveText("研")
    await page.reload()
    await expect(input).toHaveValue("研")
    await expect(uid).toHaveValue(original.uid)
    for (const width of [1440, 820, 390]) {
      await page.setViewportSize({ width, height: 980 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
      await page.screenshot({ path: testInfo.outputPath(`organization-settings-${width}.png`), fullPage: true })
    }
    const header = page.getByTestId("app-shell-header")
    await header.getByTestId("workspace-menu-trigger").click()
    await page.getByTestId("organization-management-entry").click()
    await expect(page).toHaveURL(/\/organization\/members$/)
  }
  finally {
    if (auth) {
      const restored = await page.request.put(`/api/organizations/${original.id}`, { headers: { "Auth-Token": auth }, data: { name: original.name, description: originalDescription } })
      expect(restored.ok(), await restored.text()).toBeTruthy()
    }
  }
})

test("ordinary members see their member directory instead of administrator controls", async ({ page }) => {
  await login(page, "viewer")
  const status = await (await page.request.get("/api/instance")).json()
  await page.setViewportSize({ width: 1440, height: 980 })
  // Wait for the authenticated membership request, not just the initial header render.
  await page.goto(`/labs/${status.lab.uid}/members`)
  await expect(page.locator('.n-tabs-tab[data-name="lab-members"]')).toBeVisible()
  await expect(page.getByTestId("organization-management-entry")).toHaveCount(0)
  await expect(page.locator('.n-tabs-tab[data-name="lab-settings"]')).toHaveCount(0)
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 980 })
    if (width === 390)
      await page.getByTestId("workspace-menu-trigger").click()
    await page.getByRole("button", { name: zh.common.more, exact: true }).click()
    await expect(page.locator(".n-dropdown-menu").getByText("组织管理", { exact: true })).toHaveCount(0)
    await expect(page.getByText(zh.page.singleLabWorkspace.membersAccess, { exact: true }).last()).toBeVisible()
    await page.keyboard.press("Escape")
    await page.goto("/home")
    const workspace = page.getByTestId("home-project-workspaces")
    await expect(workspace.getByRole("link", { name: /全部项目/ })).toBeVisible()
    await expect(workspace.getByRole("link", { name: "研发总览" })).toHaveCount(0)
    await workspace.getByRole("link", { name: /全部项目/ }).click()
    await expect(page.locator('.n-tabs-tab[data-name="project-dashboard"]')).toBeVisible()
    await expect(page.locator('.n-tabs-tab[data-name="projects-research-overview"]')).toHaveCount(0)
    await page.goto("/organization/research-overview")
    await expect(page).toHaveURL(/\/projects\/research-overview$/)
    await expect(page.getByRole("alert")).toContainText(zh.route["403"])
    await expect(page.getByTestId("org-research-overview")).toHaveCount(0)
    if (width === 1440)
      await page.goto("/organization/members")
  }
})

test("members can select an organization model without changing defaults or seeing keys", async ({ page, browser }) => {
  await login(page, "owner")
  await page.goto("/organization/settings")
  const card = page.getByTestId("organization-ai-settings")
  const toggle = card.getByRole("switch")
  const field = card.locator('input[type="password"]')
  const save = card.getByRole("button", { name: zh.page.organization.ai.save })
  const testKey = card.getByRole("button", { name: zh.page.organization.ai.test })
  await expect(toggle).toBeVisible()
  if (await toggle.isDisabled()) {
    await expect(card.getByText(zh.page.organization.ai.blocked)).toBeVisible()
    await expect(save).toBeDisabled()
    return
  }
  await card.getByRole("button", { name: zh.page.organization.ai.addService }).click()
  // Only the upstream chat probe is simulated. Saving and read-back use the real API.
  await page.route("**/ai-settings/catalog/test", route => route.fulfill({ json: { status: "ok" } }))
  await field.fill("synthetic-browser-config-only")
  await testKey.click()
  await expect(card.getByRole("status")).toHaveText(zh.page.organization.ai.ok)
  await card.getByRole("button", { name: zh.page.organization.ai.addService }).click()
  await card.getByTestId("ai-model-ids").locator("textarea").fill("gpt-member-test")
  await field.fill("synthetic-second-provider")
  if (!await toggle.isChecked())
    await toggle.click()
  await save.click()
  await expect(card.getByRole("status")).toHaveText(zh.page.organization.ai.saved)
  const member = await browser.newPage()
  try {
    await login(member, "viewer")
    await member.goto("/chat")
    const selector = member.getByTestId("chat-model")
    await expect(selector).toContainText("qwen3.8-flash")
    await selector.click()
    await member.locator(".n-dropdown-option").filter({ hasText: "gpt-member-test" }).click()
    await expect(selector).toContainText("gpt-member-test")
  }
  finally {
    await member.close()
  }
  await page.reload()
  await expect(card.getByTestId("ai-default-model")).toContainText("qwen3.8-flash")
  await expect(toggle).toBeChecked()
  await expect(field).toHaveValue("")
  await expect(field).toHaveAttribute("placeholder", zh.page.organization.ai.keepKey)
  await toggle.click()
  await card.getByRole("checkbox").click()
  await save.click()
  await expect(card.getByRole("status")).toHaveText(zh.page.organization.ai.saved)
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(toggle).not.toBeChecked()
  await expect(field).toHaveAttribute("placeholder", zh.page.organization.ai.enterKey)
})

test("switch an administrator invitation to a member invitation and join with only a username", async ({ page, browser }) => {
  await login(page, "owner")
  await page.goto("/organization/members")
  await page.getByRole("button", { name: zh.page.instance.inviteMember }).click()
  const modal = page.locator(".n-modal")
  const username = `invite_${crypto.randomUUID().replaceAll("-", "").slice(0, 12)}`
  const displayName = `合成成员_${username.slice(-6)}`
  const privateNote = "Synthetic admin-only note"
  await modal.getByPlaceholder(zh.common.labAliasPlaceholder).fill(displayName)
  const roles = modal.locator(".n-base-selection")
  for (const field of await roles.all()) {
    await field.click()
    await selectVisibleOption(page, zh.role.manager)
  }
  await expect(modal.getByText(zh.page.instance.privilegedInviteEmail)).toBeVisible()
  await modal.getByRole("button", { name: zh.page.instance.inviteWithoutEmail }).click()
  await expect(roles.nth(0)).toHaveText(zh.role.member)
  await expect(roles.nth(1)).toHaveText(zh.role.recorder)
  await expect(modal.getByPlaceholder(zh.common.labAliasPlaceholder)).toHaveValue(displayName)
  const note = modal.getByRole("textbox", { name: zh.page.instance.inviteNote })
  await expect(note).toBeHidden()
  await modal.getByText(zh.page.instance.inviteNote, { exact: true }).click()
  await note.fill(privateNote)
  const createResponse = page.waitForResponse(r => r.request().method() === "POST" && r.url().endsWith("/instance/invitations"))
  await modal.getByRole("button", { name: zh.page.instance.createInvite }).click()
  const created = await createResponse
  expect(created.ok(), await created.text()).toBeTruthy()
  const invite = await created.json()
  expect(invite.email).toBe("")
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } })
  try {
    const recipient = await context.newPage()
    await recipient.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
    await recipient.goto(invite.url)
    await expect(recipient.getByRole("button", { name: zh.page.instance.signInToJoin })).toBeVisible()
    await recipient.getByRole("button", { name: zh.page.login.register.confirm }).click()
    const common = zh.page.login.common
    await expect(recipient.getByPlaceholder(common.optionalEmail)).toHaveValue("")
    await expect(recipient.getByText(zh.common.invitedMemberName, { exact: true })).toBeVisible()
    await expect(recipient.getByPlaceholder(zh.common.accountFullName)).toHaveCount(0)
    await recipient.getByPlaceholder(common.usernamePlaceholder).fill(username)
    await recipient.getByPlaceholder(common.passwordPlaceholder, { exact: true }).fill("MemberPass123!")
    await recipient.getByPlaceholder(common.confirmPasswordPlaceholder, { exact: true }).fill("MemberPass123!")
    const signup = recipient.waitForResponse(r => r.url().endsWith("/signup") && r.request().method() === "POST")
    await recipient.getByRole("button", { name: zh.page.login.register.confirm }).click()
    const saved = await signup
    expect(saved.ok(), await saved.text()).toBeTruthy()
    await recipient.goto(invite.url)
    await expect(recipient.getByText(zh.page.instance.invitationInvalid)).toBeVisible()
    await modal.getByText(zh.page.instance.inviteHistory, { exact: true }).click()
    const entry = modal.getByRole("listitem").filter({ hasText: username })
    await expect(entry).toContainText(zh.page.instance.inviteStates.claimed)
    await expect(entry.locator("strong")).toHaveText(displayName)
    await expect(entry).toContainText(zh.page.instance.invitationClaimant.replace("{account}", username))
    await expect(entry).toContainText(privateNote)
    await modal.getByRole("button", { name: zh.common.close, exact: true }).last().click()
    await page.reload()
    const newMember = page.locator(".member-list__item").filter({ hasText: displayName })
    await expect(newMember).toContainText(`@${username}`)
    await expect(newMember).not.toContainText(privateNote)
    await newMember.getByRole("button", { name: zh.common.actions }).click()
    await page.getByText(zh.common.changeRole, { exact: true }).click()
    const dialog = page.getByRole("dialog")
    await dialog.getByRole("radio", { name: zh.role.manager }).click()
    await dialog.getByRole("button", { name: zh.common.save, exact: true }).click()
    await expect(newMember).toContainText(zh.role.manager)
  }
  finally {
    await context.close()
  }
})

test("invitation preview preserves the link and administrators can revoke it", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await login(page, "owner")
  await page.goto("/organization/members")
  await page.getByRole("button", { name: zh.page.instance.inviteMember }).click()
  const modal = page.locator(".n-modal")
  const displayName = `撤销验收_${crypto.randomUUID().slice(0, 8)}`
  await modal.getByPlaceholder(zh.common.labAliasPlaceholder).fill(displayName)
  const creation = page.waitForResponse(r => r.request().method() === "POST" && r.url().endsWith("/instance/invitations"))
  await modal.getByRole("button", { name: zh.page.instance.createInvite }).click()
  const invite = await (await creation).json()
  await page.goto(invite.url)
  await expect(page.getByRole("button", { name: /dev_owner/ })).toBeVisible()
  await page.reload()
  await expect(page.getByRole("button", { name: /dev_owner/ })).toBeVisible()
  await page.goto("/organization/members")
  await page.getByRole("button", { name: zh.page.instance.inviteMember }).click()
  await modal.getByText(zh.page.instance.inviteHistory, { exact: true }).click()
  const entry = modal.getByRole("listitem").filter({ hasText: displayName })
  await expect(entry).toContainText(zh.page.instance.inviteStates.pending)
  await entry.getByRole("button", { name: zh.page.instance.revokeInvite }).click()
  await page.locator(".n-popconfirm__action").getByRole("button").last().click()
  await expect(entry).toContainText(zh.page.instance.inviteStates.revoked)
  await page.goto(invite.url)
  await expect(page.getByText(zh.page.instance.invitationInvalid)).toBeVisible()
})

for (const width of [1440, 390]) {
  test(`invite consecutive people from the same panel at ${width}px`, async ({ page, context }) => {
    await page.setViewportSize({ width, height: 844 })
    await login(page, "owner")
    await page.goto("/organization/members")
    await context.grantPermissions(["clipboard-read", "clipboard-write"], { origin: new URL(page.url()).origin })
    await page.getByRole("button", { name: zh.page.instance.inviteMember }).click()
    const modal = page.locator(".n-modal")
    const form = modal.locator("form")
    const name = form.getByPlaceholder(zh.common.labAliasPlaceholder)
    const create = modal.getByRole("button", { name: zh.page.instance.createInvite, exact: true })
    await name.fill("   ")
    await create.click()
    await expect(form.locator(".n-form-item-feedback__line").first()).toHaveText(zh.common.labAliasPlaceholder)
    const role = form.locator(".n-base-selection")
    await expect(role).toHaveCount(2)
    const defaultRoles = await role.allTextContents()
    const first = `连续邀请_${crypto.randomUUID().slice(0, 8)}`
    const second = `${first}_2`
    const email = `${crypto.randomUUID()}@example.org`
    await name.fill(first)
    await form.getByText(zh.page.instance.inviteNote, { exact: true }).click()
    await form.getByRole("textbox", { name: zh.page.instance.inviteNote }).fill("First only")
    for (const field of await role.all()) {
      await field.click()
      await selectVisibleOption(page, zh.role.manager)
    }
    await form.getByRole("textbox").nth(1).fill(email)
    const link = modal.locator("textarea")
    await create.click()
    await expect(link).toBeVisible()
    const firstUrl = await link.inputValue()
    await expect(modal.getByText(email, { exact: true })).toBeVisible()
    await modal.getByRole("button", { name: zh.page.instance.copyInviteLink }).click()
    expect(await page.evaluate(() => navigator.clipboard.readText()) === firstUrl).toBe(true)
    const next = modal.getByRole("button", { name: zh.page.instance.inviteNext })
    await expect(next).toBeInViewport()
    await next.click()
    await expect(name).toBeFocused()
    await expect(name).toHaveValue("")
    await expect(form.getByRole("textbox", { name: zh.page.instance.inviteNote })).toBeHidden()
    await expect(role).toHaveText(defaultRoles)
    await expect(form.getByRole("checkbox")).not.toBeChecked()
    await expect(link).toHaveCount(0)
    await name.fill(second)
    await create.click()
    await expect(link).toBeVisible()
    const secondUrl = await link.inputValue()
    expect(secondUrl !== firstUrl).toBe(true)
    for (const url of [firstUrl, secondUrl]) {
      const preview = await page.request.get(`/api/instance/invitations/${new URL(url).searchParams.get("token")}`)
      expect(preview.status()).toBe(200)
      expect((await preview.json()).email).toBe(url === firstUrl ? email : "")
    }
    await modal.getByText(zh.page.instance.inviteHistory, { exact: true }).click()
    for (const person of [first, second]) {
      const row = modal.getByRole("listitem").filter({ has: page.getByText(person, { exact: true }) })
      await expect(row).toContainText(zh.page.instance.inviteStates.pending)
      if (person === first)
        await expect(row).toContainText("First only")
      else
        await expect(row).not.toContainText("First only")
    }
  })
}
