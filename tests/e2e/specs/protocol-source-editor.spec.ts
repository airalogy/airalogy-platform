import { Buffer } from "node:buffer"
import { createRequire } from "node:module"
import { expect, test } from "@playwright/test"
import { loadFixtures } from "./fixtures"

const { zipSync, strToU8 } = createRequire(new URL("../../../apps/web/package.json", import.meta.url))("fflate")
const archive = Buffer.from(zipSync({
  "protocol/protocol.aimd": strToU8("# Versioned source\n\n{{var|sample_label: str}}\n"),
  "protocol/protocol.toml": strToU8('[airalogy_protocol]\nid = "editor_sample"\nversion = "1.0.0"\n'),
}))

async function protocolPath() {
  const { lab, project, schema_governance: protocol } = await loadFixtures()
  return `/orgs/${lab.uid}/projects/${project.uid}/${protocol.protocol_uid}/editor/v`
}

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "en-US", expire: null })))
})

test("release history compares both directions and opens an independent historical draft", async ({ page }) => {
  const { lab, project, schema_governance: protocol } = await loadFixtures()
  const downloads: string[] = []
  const usageRequests: string[] = []
  page.on("request", (request) => {
    if (new URL(request.url()).pathname.endsWith("/releases/files"))
      usageRequests.push(request.url())
  })
  await page.route("**/download_package?**", async (route) => {
    downloads.push(new URL(route.request().url()).searchParams.get("version") || "")
    await route.fulfill({ contentType: "application/zip", body: archive })
  })
  await page.goto(`/orgs/${lab.uid}/projects/${project.uid}/protocols/${protocol.protocol_uid}/protocol`)
  await page.getByText("Version history", { exact: true }).first().click()
  const panel = page.getByTestId("protocol-releases")
  const compare = panel.getByRole("button", { name: "Compare versions", exact: true })
  await expect(compare).toBeVisible()
  await expect(page.getByTestId("protocol-storage")).toHaveCount(0)
  expect(usageRequests).toHaveLength(0)
  await panel.getByRole("button", { name: "More version actions" }).click()
  await page.getByText("Storage details", { exact: true }).click()
  const storage = page.getByTestId("protocol-storage")
  await expect(storage.locator("summary").first()).toBeVisible()
  expect(usageRequests).toHaveLength(1)
  await storage.locator("summary").first().click()
  await expect(storage.locator("code").first()).not.toBeVisible()
  await storage.getByText(/Show checksum/).first().click()
  await expect(storage.locator("code").first()).toBeVisible()
  await page.keyboard.press("Escape")
  await expect(storage).not.toBeVisible()
  const assertComparison = async (base: string, target: string, action: () => Promise<void>) => {
    const request = page.waitForResponse((response) => {
      const url = new URL(response.url())
      return url.pathname.endsWith("/releases/compare") && url.searchParams.get("base") === base && url.searchParams.get("target") === target
    })
    await action()
    expect((await request).ok()).toBeTruthy()
    await expect(panel.getByText("Impact on data entry")).toBeVisible()
  }
  await assertComparison(protocol.source_version, protocol.target_version, () => compare.click())
  await page.setViewportSize({ width: 390, height: 844 })
  await assertComparison(protocol.target_version, protocol.source_version, () => panel.getByRole("button", { name: "Swap versions" }).click())
  expect(await panel.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBeTruthy()
  await panel.getByRole("button", { name: "Version history" }).click()
  await panel.locator("button.main").filter({ hasText: `v${protocol.source_version}` }).click()
  await panel.getByRole("button", { name: "Create draft from version" }).click()
  await expect(page).toHaveURL(/package_id=/)
  const editor = page.getByTestId("protocol-source-editor")
  await expect(editor).toContainText("sample_label")
  const toggle = page.getByTestId("editor-preview-toggle")
  const preview = page.getByTestId("editor-preview-pane")
  await expect(preview).toBeHidden()
  await toggle.click()
  await expect(preview).toBeVisible()
  await expect(editor).toBeHidden()
  await toggle.click()
  await expect(editor).toContainText("sample_label")
  await page.reload()
  await expect(editor).toContainText("sample_label")
  expect(downloads).toEqual([protocol.source_version])
  await page.setViewportSize({ width: 1280, height: 900 })
  await expect(toggle).toBeHidden()
  await expect(editor).toBeVisible()
  await expect(preview).toBeVisible()
})

test("versionless edit resolves the version, and the source survives copying and reopening", async ({ page }) => {
  const metadata = page.waitForResponse(response => response.url().includes("/api/protocols/by_uid"))
  let downloadedVersion = ""
  await page.route("**/download_package?**", async (route) => {
    const params = new URL(route.request().url()).searchParams
    expect(params.get("download")).toBe("true")
    downloadedVersion = params.get("version") || ""
    await route.fulfill({ contentType: "application/zip", body: archive })
  })
  await page.goto(await protocolPath())
  const protocol = await (await metadata).json()
  const source = page.getByTestId("protocol-source-editor").locator(".view-lines").first()
  await expect(source).toContainText("sample_label")
  expect(downloadedVersion).toBe(protocol.metadata.version)
  await expect(page.getByTestId("template-protocol-create")).toHaveCount(0)
  await page.getByRole("button", { name: "Edit", exact: true }).click()
  await page.getByRole("button", { name: "Create Copy", exact: true }).click()
  await expect(page).toHaveURL(/package_id=/)
  await expect(page.getByRole("button", { name: "Save", exact: true })).toBeVisible()
  await expect(source).toContainText("sample_label")
  await page.reload()
  await expect(source).toContainText("sample_label")
})

test("the published Protocol editor folds embedded images in both editing modes", async ({ page, context }) => {
  const uri = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9ZdfcAAAAASUVORK5CYII="
  const aimd = ["# Reference", "", `![Image](${uri})`, "", "```fig", "id: reference", `src: ${uri}`, "caption: Reference", "```"].join("\n")
  const content = Buffer.from(zipSync({ "protocol.aimd": strToU8(aimd) }))
  await page.route("**/download_package?**", route => route.fulfill({ contentType: "application/zip", body: content }))
  await page.goto(await protocolPath())
  await context.grantPermissions(["clipboard-read", "clipboard-write"], { origin: new URL(page.url()).origin })
  const editor = page.getByTestId("protocol-source-editor")
  await expect(editor.locator(".aimd-source-image-line")).toHaveCount(2)
  const pane = page.getByTestId("editor-preview-pane")
  await expect(pane.getByRole("heading", { name: "Reference", exact: true })).toBeVisible()
  await expect(pane.getByText("Form preview", { exact: true })).toHaveCount(0)
  await editor.getByRole("button", { name: "Visual", exact: true }).click()
  const figure = page.getByTestId("protocol-visual-editor").locator(".ProseMirror pre").filter({ hasText: "caption: Reference" })
  await figure.getByRole("button", { name: "Expand" }).click()
  await expect(figure.getByRole("button", { name: "Collapse" })).toHaveAttribute("aria-expanded", "true")
  await figure.getByRole("button", { name: "Collapse" }).click()
  await figure.getByRole("button", { name: "Copy data URL" }).click()
  await expect.poll(() => page.evaluate(() => navigator.clipboard.readText())).toBe(uri)
})

test("a failed archive retains this version's AIMD and retries the same package", async ({ page }) => {
  const { schema_governance: protocol } = await loadFixtures()
  const version = protocol.source_version
  const requested: string[] = []
  let repaired = false
  await page.route("**/download_package?**", async (route) => {
    requested.push(new URL(route.request().url()).searchParams.get("version") || "")
    await route.fulfill({ contentType: "application/zip", body: repaired ? archive : Buffer.from("unreadable archive") })
  })
  const metadata = page.waitForResponse(response => response.url().includes("/api/protocols/by_uid"))
  await page.goto(await protocolPath() + version)
  const published = await (await metadata).json()
  expect(published.aimd).toBeTruthy()
  await expect(page.getByTestId("protocol-source-error")).toBeVisible()
  expect(await page.getByTestId("protocol-saved-source").textContent()).toBe(published.aimd)
  await expect(page.getByRole("button", { name: "Edit", exact: true })).toBeDisabled()
  await expect(page.getByTestId("template-protocol-create")).toHaveCount(0)
  repaired = true
  await page.getByRole("button", { name: "Retry", exact: true }).click()
  await expect(page.getByTestId("protocol-source-editor")).toContainText("sample_label")
  expect(requested).toEqual([version, version])
  await expect(page.getByRole("button", { name: "Edit", exact: true })).toBeEnabled()
})

test("retrying a versionless link stays on the version originally resolved", async ({ page }) => {
  const metadataRequests: (string | null)[] = []
  await page.route("**/api/protocols/by_uid?**", async (route) => {
    metadataRequests.push(new URL(route.request().url()).searchParams.get("version"))
    await route.continue()
  })
  const requested: string[] = []
  await page.route("**/download_package?**", async (route) => {
    requested.push(new URL(route.request().url()).searchParams.get("version") || "")
    await route.fulfill({ contentType: "application/zip", body: requested.length === 1 ? Buffer.from("unavailable") : archive })
  })
  await page.goto(await protocolPath())
  await page.getByRole("button", { name: "Retry", exact: true }).click()
  await expect(page.getByTestId("protocol-source-editor")).toContainText("sample_label")
  expect(requested[0]).toBeTruthy()
  expect(requested).toEqual([requested[0], requested[0]])
  expect(metadataRequests).toEqual([null, requested[0]])
})

test("an unavailable explicit version stays on that version with no draft actions", async ({ page }) => {
  const requested: (string | null)[] = []
  await page.route("**/api/protocols/by_uid?**", async (route) => {
    requested.push(new URL(route.request().url()).searchParams.get("version"))
    await route.fulfill({ status: 404, json: { detail: "Protocol version not found" } })
  })
  await page.goto(`${await protocolPath()}999.999.999`)
  await expect(page.getByTestId("protocol-source-error")).toBeVisible()
  await expect(page.getByTestId("template-protocol-create")).toHaveCount(0)
  await expect(page.getByTestId("protocol-saved-source")).toHaveCount(0)
  await expect(page).toHaveURL(/editor\/v999\.999\.999$/)
  expect(requested.length).toBeGreaterThan(0)
  expect(requested.every(version => version === "999.999.999")).toBe(true)
})

test("a new Protocol can still start from the template chooser", async ({ page }) => {
  const { lab, project } = await loadFixtures()
  await page.goto(`/orgs/${lab.uid}/projects/${project.uid}/new/editor/v?show_template=true`)
  await expect(page.getByTestId("template-protocol-create")).toBeAttached()
  await expect(page.getByTestId("protocol-source-error")).toHaveCount(0)
  await expect(page.getByRole("dialog")).toBeVisible()
})
