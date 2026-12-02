import { Buffer } from "node:buffer"
import { randomUUID } from "node:crypto"
import { expect, test } from "@playwright/test"
import { loadFixtures, mockAIEnabled } from "./fixtures"

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "en-US", expire: null })))
})

test("the copied workspace URL opens the displayed revision without chat state", async ({ page, context }) => {
  const { lab, project, schema_governance: p } = await loadFixtures()
  const path = `/orgs/${lab.uid}/projects/${project.uid}/protocols/${p.protocol_uid}/protocol`
  await page.setViewportSize({ width: 390, height: 844 })
  await context.grantPermissions(["clipboard-read", "clipboard-write"])
  await page.goto(`${path}?version=${p.source_version}&unrelated=omit`)
  await expect(page.getByText("Legacy sample record.", { exact: true })).toBeVisible()
  await page.getByTestId("record-open-fields").click()
  const panel = page.getByTestId("record-fields-drawer")
  const link = panel.locator(".protocol-info-card a").filter({ hasText: "/protocol?version=" })
  const href = await link.getAttribute("href")
  expect(href).toBe(new URL(`${path}?version=${p.source_version}`, page.url()).href)
  await panel.getByRole("button", { name: "Copy link", exact: true }).click()
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(href)
  await panel.getByRole("button", { name: "Copy protocol ID" }).click()
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(`airalogy.id.lab.${lab.uid}.project.${project.uid}.protocol.${p.protocol_uid}.v.${p.source_version}`)
  await page.goto(href!)
  await expect(page.getByText("Legacy sample record.", { exact: true })).toBeVisible()
})

test("current-protocol evidence stays compact while another version and legacy search sources remain accessible", async ({ page }) => {
  const { lab, project, schema_governance: p } = await loadFixtures()
  await mockAIEnabled(page, () => true)
  const older = `airalogy.id.lab.${lab.uid}.project.${project.uid}.protocol.${p.protocol_uid}.v.${p.source_version}`
  const current = { id: `airalogy.id.protocol.${p.protocol_id}`, markdown: "# Current document\n\nHidden duplicate text" }
  const evidence = { airalogy_protocols: [current, current, { id: older, markdown: "# Earlier revision\n\nEarlier text" }], search_results: ["<a href='https://example.org/reference'>Archive</a>", "Archived excerpt ".repeat(200)] }
  await page.route("**/chats/qa/message", route => route.fulfill({ contentType: "text/event-stream", body: `${[
    { role: "tool", content: JSON.stringify(evidence) },
    { role: "assistant", content: "Synthetic response with sources." },
  ].map((message, index) => `data: ${JSON.stringify({ type: "message", data: { index, message } })}\n\n`).join("")}data: [DONE]\n\n` }))
  await page.goto(`/orgs/${lab.uid}/projects/${project.uid}/protocols/${p.protocol_uid}/protocol`)
  await page.getByTestId("protocol-ask-aira").click()
  const input = page.getByTestId("context-aira").getByTestId("chat-input").locator("[contenteditable=true]")
  await input.fill("Which sources did you use?")
  await input.press("Enter")
  const sources = page.getByRole("complementary", { name: "Answer sources" })
  await expect(sources.getByText("Source · Current protocol")).toHaveCount(1)
  await expect(sources).not.toContainText("Hidden duplicate text")
  await sources.getByText("View sources (3)").click()
  await expect(sources.getByRole("link", { name: /Earlier revision/ })).toHaveAttribute("href", new RegExp(`version=${p.source_version}$`))
  await expect(sources.getByRole("link", { name: /Archive/ })).toHaveAttribute("href", "https://example.org/reference")
  await page.setViewportSize({ width: 390, height: 844 })
  await sources.getByText("Source 3", { exact: true }).click()
  expect(await sources.locator("ul").evaluate(el => el.clientHeight)).toBeLessThanOrEqual(192)
})

test("saved report resolves a real uploaded PNG, shows denial and retries a broken image", async ({ page, request }) => {
  const { lab, project, schema_governance: p } = await loadFixtures()
  const api = process.env.E2E_API_URL || "http://127.0.0.1:4100"
  const login = await request.post(`${api}/signin_by_email`, { data: { email: "dev.owner@airalogy.dev", password: "AiralogyDev123!" } })
  const headers = { "Auth-Token": (await login.json()).token }
  const missing = await request.get(`${api}/airalogy_files/${randomUUID()}`, { headers })
  expect(missing.status()).toBe(404)
  const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/l9sAAAAASUVORK5CYII=", "base64")
  const upload = await request.post(`${api}/airalogy_files`, { headers, multipart: { protocol_id: p.protocol_id, file: { name: "inspection.png", mimeType: "image/png", buffer: png } } })
  expect(upload.ok()).toBe(true)
  const file = await upload.json()
  await page.route("**/api/protocols/by_uid?**", async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...await response.json(), aimd: "# Inspection\n\n{{var|photo: FileIdPNG}}\n\n{{var|legacy_photo: FileIdPNG}}" } })
  })
  await page.route(`**/api/protocols/${p.protocol_id}/records/${p.record_id}?**`, async (route) => {
    const response = await route.fetch()
    const body = await response.json()
    body.data.var = { photo: file.airalogy_file_id, legacy_photo: "airalogy.id.file.invalid.png" }
    await route.fulfill({ response, json: body })
  })
  let failure = "denied"
  await page.route(`**/api/airalogy_files/${file.id}`, async (route) => {
    if (failure === "denied")
      await route.fulfill({ status: 403, json: { detail: "Permission denied" } })
    else if (failure === "image")
      await route.fulfill({ json: { ...file, url: "/synthetic-unavailable.png" } })
    else
      await route.continue()
  })
  await page.route("**/synthetic-unavailable.png", route => route.fulfill({ status: 404, body: "" }))
  await page.setViewportSize({ width: 663, height: 990 })
  await page.goto(`/orgs/${lab.uid}/projects/${project.uid}/protocols/${p.protocol_uid}/v${p.source_version}/record/${p.record_id}/v${p.record_version}`)
  const report = page.getByTestId("record-main-content")
  await expect(report).toContainText("Attachment unavailable or access denied.")
  await expect(report.locator('[title="airalogy.id.file.invalid.png"]')).toHaveText("Attachment unavailable or access denied.")
  failure = "image"
  await report.getByRole("button", { name: "Try again" }).click()
  await expect(report).toContainText("Couldn’t load the attachment.")
  failure = ""
  await report.getByRole("button", { name: "Try again" }).click()
  const image = report.getByRole("img", { name: "inspection.png" })
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 })
    await image.scrollIntoViewIfNeeded()
    await expect(image).toBeInViewport()
    await expect.poll(() => image.evaluate(el => (el as HTMLImageElement).naturalWidth)).toBe(1)
  }
  await page.route("**/api/protocols/*/records?**", async (route) => {
    const response = await route.fetch()
    const body = await response.json()
    for (const record of body.records) {
      delete record.metadata.protocol_version
      record.data.var = { photo: file.airalogy_file_id }
    }
    await route.fulfill({ response, json: body })
  })
  await page.goto(`/orgs/${lab.uid}/projects/${project.uid}/protocols/${p.protocol_uid}/records`)
  await page.locator(".aimd-record-table-view__record-link").first().click()
  const drawerImage = page.locator(".record-report-drawer").getByRole("img", { name: "inspection.png" })
  await expect.poll(() => drawerImage.evaluate(el => (el as HTMLImageElement).naturalWidth)).toBe(1)
})
