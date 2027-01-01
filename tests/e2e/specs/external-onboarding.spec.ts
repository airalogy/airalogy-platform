import type { APIRequestContext, Page } from "@playwright/test"
import { createHash, randomUUID } from "node:crypto"
import { readFile } from "node:fs/promises"
import { expect, test } from "@playwright/test"
import { loadFixtures, selectVisibleOption } from "./fixtures"

for (const [locale, width] of [["en-US", 390], ["zh-CN", 1440]] as const) {
  async function prepareAccess(page: Page, request: APIRequestContext) {
    const fixtures = await loadFixtures()
    const language = JSON.parse(await readFile(new URL(`../../../packages/shared/src/locales/langs/${locale === "zh-CN" ? "zh-cn" : "en-us"}.json`, import.meta.url), "utf8"))
    const api = process.env.E2E_API_URL || "http://127.0.0.1:4100"
    const signIn = await request.post(`${api}/signin_by_email`, { data: { email: "dev.owner@airalogy.dev", password: "AiralogyDev123!" } })
    expect(signIn.ok()).toBeTruthy()
    const headers = { "Auth-Token": (await signIn.json()).token }
    const policy = await request.get(`${api}/external-access/labs/${fixtures.lab.id}/policy`, { headers })
    const previousPolicy = await policy.json()
    expect((await request.put(`${api}/external-access/labs/${fixtures.lab.id}/policy`, { headers, data: { enabled: true, blocked_fields: [], expected_revision: previousPolicy.revision } })).ok()).toBeTruthy()
    await page.addInitScript(lang => localStorage.setItem("lang", JSON.stringify({ data: lang, expire: null })), locale)
    await page.setViewportSize({ width, height: 900 })
    return { fixtures, language, api, headers }
  }

  test(`project external AI onboarding and connection management (${locale})`, async ({ page, request }, testInfo) => {
    const { fixtures, language, api, headers } = await prepareAccess(page, request)
    const orgPath = process.env.E2E_DEPLOYMENT_MODE?.startsWith("single_") ? "" : `/orgs/${fixtures.lab.uid}`
    const project = `${orgPath}/projects/${fixtures.project.uid}`
    await page.goto(`${project}/protocols`)
    const analysis = page.locator('.n-tabs-tab[data-name="project-analysis"]')
    if (width === 390) {
      await page.getByTestId("project-more").click()
      await page.getByRole("link", { name: language.page.analysis.title, exact: true }).click()
    }
    else {
      await analysis.getByText(language.page.analysis.title, { exact: true }).click()
    }
    await expect(page).toHaveURL(new RegExp(`${project}/analysis$`))
    await expect(analysis.locator(".n-tabs-tab__label")).toBeInViewport({ ratio: 0.99 })
    await page.getByTestId("analysis-external-view").click()
    await expect(page).toHaveURL(new RegExp(`${project}/analysis\\?view=external`))
    await page.getByTestId("external-connect-project").click()
    const setup = page.getByTestId("external-connection-setup")
    await expect(setup.getByRole("link", { name: language.externalAccess.documentation })).toHaveAttribute("href", /external-agent-access/)
    await expect(setup.getByTestId("external-fixed-project")).toContainText("Quickstart Protocol Testing")
    await expect(setup.getByTestId("external-grant-project")).toHaveCount(0)
    await expect(setup.getByTestId("external-selected-scopes")).not.toContainText(language.externalResearch.exportRecords)
    await setup.getByTestId("external-preset-documents").click()
    const newDocument = setup.getByTestId("allow-document-create")
    const updateDocument = setup.getByTestId("allow-document-update")
    await expect(newDocument).not.toBeChecked()
    await expect(updateDocument).not.toBeChecked()
    await updateDocument.click()
    await expect(updateDocument).toBeChecked()
    await expect(newDocument).not.toBeChecked()
    await expect(setup.getByTestId("external-selected-scopes")).toContainText(language.externalAccess.updateProjectDocument)
    await setup.getByTestId("external-preset-author").click()
    await expect(updateDocument).toHaveCount(0)
    const mode = setup.getByTestId("protocol-publish-mode")
    await expect(mode.getByRole("radio").first()).toBeChecked()
    await mode.getByRole("radio", { name: language.externalResearch.directNew }).check()
    await expect(setup.getByTestId("external-selected-scopes")).toContainText(language.externalResearch.directNew)
    await setup.getByTestId("external-preset-project-meetings").click()
    const selectedScopes = setup.getByTestId("external-selected-scopes")
    for (const label of [language.externalAccess.readCollaboration, language.externalAccess.writeCollaboration, language.externalAccess.meetingUpload])
      await expect(selectedScopes).toContainText(label)
    await expect(selectedScopes).not.toContainText(language.externalAccess.readCash)
    await expect(selectedScopes).not.toContainText(language.externalAccess.importRecords)
    await setup.getByTestId("external-preset-analyze").click()
    await expect(setup.getByTestId("external-preset-analyze")).toHaveAttribute("aria-pressed", "true")
    await expect(setup.getByTestId("external-preset-read")).toHaveAttribute("aria-pressed", "false")
    await expect(setup.getByTestId("external-selected-scopes")).toContainText(language.externalResearch.exportRecords)
    await expect(setup.getByTestId("external-selected-scopes")).not.toContainText(language.externalResearch.publish)
    await setup.getByTestId("external-grant-name").locator("input").fill(`Synthetic onboarding ${randomUUID()}`)
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
    await page.screenshot({ animations: "disabled", path: testInfo.outputPath(`onboarding-${locale}.png`) })
    const created = page.waitForResponse(r => r.url().endsWith("/external-access/grants") && r.request().method() === "POST")
    await setup.getByTestId("external-grant-create").click()
    const response = await created
    expect(response.ok()).toBeTruthy()
    const { token, grant } = await response.json()
    try {
      expect(grant.project_id).toBe(fixtures.project.id)
      expect(grant.scopes.sort()).toEqual(["protocols:read", "records:read", "records:export", "analysis:read", "analysis:write"].sort())
      await expect(setup.getByTestId("external-grant-token").locator("input")).toHaveValue(token)
      await setup.getByTestId("external-test-connection").click()
      await expect(setup.getByTestId("external-connection-result")).toContainText(language.externalOnboarding.tokenVerified)
      expect(await page.evaluate(value => JSON.stringify(localStorage).includes(value) || JSON.stringify(sessionStorage).includes(value), token)).toBeFalsy()
      await page.screenshot({ animations: "disabled", path: testInfo.outputPath(`connected-${locale}.png`), mask: [setup.getByTestId("external-grant-token")] })
      await setup.getByRole("button", { name: language.externalAccess.dismissToken, exact: true }).click()
      await expect(page.getByTestId("external-grant-token")).toHaveCount(0)
      await page.goto(`${project}/analysis?view=external`)
      await page.getByTestId("external-manage-connections").click()
      await page.getByTestId(`external-grant-${grant.id}`).getByRole("button", { name: language.externalAccess.revoke, exact: true }).click()
      const revoked = page.waitForResponse(r => r.url().endsWith(`/external-access/grants/${grant.id}`) && r.request().method() === "DELETE")
      await page.locator(".n-popconfirm__action").getByRole("button").last().click()
      expect((await revoked).ok()).toBeTruthy()
      expect((await request.post(`${api}/external-access/tools/access_context`, { headers: { Authorization: `Bearer ${token}` }, data: {} })).status()).toBe(401)
    }
    finally {
      await request.delete(`${api}/external-access/grants/${grant.id}`, { headers })
    }
  })

  test(`project OAuth scopes and meeting access (${locale})`, async ({ page, request, baseURL }) => {
    const { fixtures, language, api, headers } = await prepareAccess(page, request)
    const callback = "http://127.0.0.1:8765/callback"
    const client = await request.post(`${api}/external-access/oauth/clients`, { headers, data: { name: "Synthetic meeting connection", redirect_uris: [callback] } })
    expect(client.ok()).toBeTruthy()
    const clientId = (await client.json()).client_id
    const verifier = "v".repeat(64)
    const resource = `${new URL(baseURL!).origin}/api/mcp`
    const query = new URLSearchParams({ response_type: "code", client_id: clientId, redirect_uri: callback, state: randomUUID(), code_challenge: createHash("sha256").update(verifier).digest("base64url"), code_challenge_method: "S256", resource, scope: "collaboration:read" })
    try {
      await page.route(`${callback}*`, route => route.fulfill({ contentType: "text/plain", body: "Callback received" }))
      await page.goto(`/api/external-access/oauth/authorize?${query}`)
      const meetingPreset = page.getByTestId("oauth-project-meetings")
      await expect(meetingPreset).toBeDisabled()
      await expect(page.getByRole("status").filter({ hasText: language.externalAccess.meetingUpload })).toContainText(language.externalAccess.writeCollaboration)
      query.set("scope", "protocols:read protocols:source protocols:candidate protocols:publish protocols:create:direct")
      await page.goto(`/api/external-access/oauth/authorize?${query}`)
      const authorProject = page.getByTestId("oauth-project")
      if (!(await authorProject.textContent() || "").includes("Quickstart Protocol Testing")) {
        await authorProject.click()
        await selectVisibleOption(page, "Quickstart Protocol Testing")
      }
      await page.getByRole("button", { name: language.accountSettings.allScopes }).click()
      const authorMode = page.getByTestId("protocol-publish-mode")
      await expect(authorMode.getByRole("radio", { name: language.externalResearch.reviewNew })).toBeChecked()
      await authorMode.getByRole("radio", { name: language.externalResearch.directNew }).check()
      await expect(authorMode.getByRole("radio", { name: language.externalResearch.directNew })).toBeChecked()
      query.set("scope", "collaboration:read collaboration:write meetings:upload meetings:upload:direct protocols:read")
      await page.goto(`/api/external-access/oauth/authorize?${query}`)
      const select = page.getByTestId("oauth-project")
      if (!(await select.textContent() || "").includes("Quickstart Protocol Testing")) {
        await select.click()
        await selectVisibleOption(page, "Quickstart Protocol Testing")
      }
      await meetingPreset.click()
      const mode = page.getByTestId("meeting-upload-mode")
      await expect(mode.getByRole("radio", { name: language.externalAccess.reviewEachFile })).toBeChecked()
      if (locale === "zh-CN")
        await mode.getByRole("radio", { name: language.externalAccess.saveDirectly }).check()
      await expect(page.getByRole("checkbox", { name: language.externalAccess.readProtocols, exact: true })).not.toBeChecked()
      await page.getByRole("checkbox", { name: language.externalAccess.authorizationReviewed, exact: true }).check()
      await page.getByRole("button", { name: language.externalAccess.approve, exact: true }).click()
      await expect(page).toHaveURL(/127\.0\.0\.1:8765\/callback\?code=/)
      const code = new URL(page.url()).searchParams.get("code")!
      const exchange = await request.post(`${api}/external-access/oauth/token`, { form: {
        grant_type: "authorization_code",
        client_id: clientId,
        redirect_uri: callback,
        resource,
        code,
        code_verifier: verifier,
      } })
      expect(exchange.ok()).toBeTruthy()
      const credentials = await exchange.json()
      expect(credentials.scope.split(" ").sort()).toEqual(["collaboration:read", "collaboration:write", "meetings:upload", ...(locale === "zh-CN" ? ["meetings:upload:direct"] : [])])
      const context = await request.post(`${api}/mcp`, {
        headers: { Authorization: `Bearer ${credentials.access_token}`, Accept: "application/json, text/event-stream" },
        data: { jsonrpc: "2.0", id: 1, method: "tools/call", params: { name: "access_context", arguments: { task: "project_meetings" } } },
      })
      expect((await context.json()).result.structuredContent.project.id).toBe(fixtures.project.id)
    }
    finally {
      await request.delete(`${api}/external-access/oauth/clients/${clientId}`, { headers })
    }
  })
}

test("selecting multiple projects before the directory loads selects the sole eligible organization", async ({ page }) => {
  let releaseDirectory!: () => void
  const pendingDirectory = new Promise<void>((resolve) => {
    releaseDirectory = resolve
  })
  await page.route("**/external-access/dashboard?*", async (route) => {
    await pendingDirectory
    await route.fulfill({ json: {
      organizations: [{ id: "org-a", name: "Synthetic organization", enabled: true }],
      projects: [{ id: "project-a", name: "Synthetic project", lab_id: "org-a", enabled: true }],
      operations: [],
      grants: [],
      audit: [],
    } })
  })
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "en-US", expire: null })))
  try {
    await page.goto("/users/dev_owner/settings#external-access")
    const form = page.getByTestId("external-connection-setup")
    await form.getByText("One project", { exact: true }).click()
    await page.locator(".n-base-select-option").getByText("Selected projects", { exact: true }).click()
    await expect(form.getByRole("button", { name: /Select all current projects/ })).toBeDisabled()
    releaseDirectory()
    await form.getByRole("button", { name: "Select all current projects (1)" }).click()
    await expect(form.getByText("Synthetic project", { exact: true })).toBeVisible()
  }
  finally {
    releaseDirectory()
  }
})
