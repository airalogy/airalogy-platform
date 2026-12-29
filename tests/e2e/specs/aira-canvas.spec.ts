import { expect, test } from "@playwright/test"
import { mockAIEnabled } from "./fixtures"

test("review a passage across breakpoints, undo privately and return to the same conversation", async ({ page }) => {
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  await page.setViewportSize({ width: 1340, height: 860 })
  const body = "## Progress\n\nReview the remaining observations."
  const writes: string[] = []
  const requests: number[][] = []
  const meta = (id: string, revision: number) => ({
    id,
    revision,
    kind: "document",
    versions: [{ revision, at: new Date().toISOString() }],
    updated_at: new Date().toISOString(),
    expires_at: new Date(Date.now() + 86400000).toISOString(),
  })
  await page.route("**/api/aira/survey-notes/preview", async (route) => {
    const id = route.request().postDataJSON().draft_id
    await route.fulfill({ json: { title: "Update", body, private_draft: meta(id, 1) } })
  })
  await page.route("**/api/aira/drafts/*", async (route) => {
    if (route.request().method() !== "PATCH")
      return route.fallback()
    const data = route.request().postDataJSON()
    writes.push(data.body)
    await route.fulfill({ json: meta(route.request().url().split("/").pop()!, data.revision + 1) })
  })
  await page.route("**/api/aira/document-writing/drafts/*", async (route) => {
    const data = route.request().postDataJSON()
    requests.push(data.selection)
    await route.fulfill({ json: { action: "replace", replacement: "Check", message: "Suggested verb" } })
  })
  await page.goto("/research-documents?tab=documents")
  await page.getByTestId("header-aira").click()
  const panel = page.getByTestId("home-aira-panel")
  await panel.getByTestId("chat-input").locator("[contenteditable=true]").fill("Write a weekly report based on the review.")
  await panel.getByTestId("chat-submit").click()
  await panel.getByTestId("open-canvas").click()
  const canvas = page.getByTestId("aira-canvas")
  const editor = canvas.getByTestId("survey-body").locator(".milkdown-editor-content")
  await expect(editor).toContainText("Review the remaining")
  const paragraph = editor.locator("p").filter({ hasText: "Review" })
  await paragraph.click()
  await expect(editor).toBeFocused()
  // Use a real drag so that the browser and Milkdown agree on the selection.
  const [x, y, endX] = await paragraph.evaluate((p) => {
    const range = document.createRange()
    range.setStart(p.firstChild!, 0)
    range.setEnd(p.firstChild!, 6)
    const rect = range.getBoundingClientRect()
    return [rect.left + 1, rect.top + rect.height / 2, rect.right - 1]
  })
  await page.mouse.move(x, y)
  await page.mouse.down()
  await page.mouse.move(endX, y, { steps: 10 })
  await page.mouse.up()
  await expect(canvas.locator(".selection")).toContainText("Review")
  await page.setViewportSize({ width: 390, height: 844 })
  await canvas.getByTestId("canvas-chat").click()
  await canvas.getByTestId("canvas-input").fill("Replace with Check")
  await canvas.getByTestId("canvas-send").click()
  const review = canvas.getByTestId("canvas-review")
  await expect(review).toContainText("Check")
  expect(requests).toEqual([[body.indexOf("Review"), body.indexOf("Review") + 6]])
  expect(writes).toEqual([])
  await review.getByRole("button", { name: "Accept changes" }).click()
  await expect.poll(() => writes.at(-1)).toBe(body.replace("Review", "Check"))
  await canvas.getByTestId("canvas-undo").click()
  await expect.poll(() => writes.at(-1)).toBe(body)
  await canvas.getByTestId("canvas-back").click()
  await expect(panel.getByTestId("open-canvas")).toBeVisible()
  await expect(page.getByTestId("draft-saved")).toHaveCount(0)
})

test("Canvas rewrites are proposals, status is local and section removal is reversible", async ({ page }) => {
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  await page.setViewportSize({ width: 892, height: 1105 })
  const first = "## Summary\n\nLong observation 🙂 [1]\n\n"
  const removed = "## Details\n\nSee the second report. [2]\n\n"
  const last = "## Discussion\n\nFollow up. [1]"
  const body = first + removed + last
  const intents: string[] = []
  const writes: string[] = []
  const meta = (id: string, revision: number) => ({
    id,
    revision,
    kind: "document",
    versions: [{ revision, at: new Date().toISOString() }],
    updated_at: new Date().toISOString(),
    expires_at: new Date(Date.now() + 86400000).toISOString(),
  })
  await page.route("**/api/aira/survey-notes/preview", route => route.fulfill({
    json: { title: "Report", body, private_draft: meta(route.request().postDataJSON().draft_id, 1) },
  }))
  await page.route("**/api/aira/drafts/*", async (route) => {
    if (route.request().method() !== "PATCH")
      return route.fallback()
    const data = route.request().postDataJSON()
    writes.push(data.body)
    await route.fulfill({ json: meta(route.request().url().split("/").pop()!, data.revision + 1) })
  })
  await page.route("**/api/aira/document-writing/drafts/*", async (route) => {
    const { intent, instruction } = route.request().postDataJSON()
    intents.push(intent ?? "auto")
    if (intents.length === 1)
      return route.fulfill({ json: { action: "replace", message: instruction, replacement: body } })
    if (intent === "edit")
      return route.fulfill({ json: { action: "replace", message: "", replacement: body.replace("Long observation", "Note") } })
    if (intent === "answer")
      return route.fulfill({ json: { action: "answer", message: "Need more evidence.", replacement: null } })
    if (instruction.startsWith("Rewrite just")) {
      const start = Array.from(`${first}## Details\n\n`).length
      return route.fulfill({ json: {
        action: "replace",
        message: "",
        replacement: body.replace("See the second", "See the earlier"),
        revised_section: [start, start + "See the second report. [2]".length],
      } })
    }
    await route.fulfill({ json: { action: "replace", message: "Remove Details", replacement: first + last, removed: [Array.from(first).length, Array.from(first + removed).length] } })
  })
  await page.goto("/research-documents?tab=documents")
  await page.getByTestId("header-aira").click()
  const panel = page.getByTestId("home-aira-panel")
  await panel.getByTestId("chat-input").locator("[contenteditable=true]").fill("Write a weekly report based on the review.")
  await panel.getByTestId("chat-submit").click()
  await panel.getByTestId("open-canvas").click()
  const canvas = page.getByTestId("aira-canvas")
  const click = (name: string) => canvas.getByRole("button", { name, exact: true }).click()
  const send = async (text: string) => {
    await canvas.getByTestId("canvas-input").fill(text)
    await canvas.getByTestId("canvas-send").click()
  }
  await click("Polish")
  await expect(canvas.locator(".assistant").last()).toContainText(/unchanged|no changes/i)
  await click("Shorten")
  const review = canvas.getByTestId("canvas-review")
  await expect(review).toContainText("Note")
  await send("Did you apply it?")
  await expect(canvas.locator(".assistant").last()).toContainText("pending")
  await click("Reject")
  await click("Check evidence")
  await expect(canvas.locator(".assistant").last()).toContainText("Need more evidence")
  await send("Rewrite just the Details section")
  await expect(review).toContainText("See the second report. [2]")
  await expect(review).toContainText("See the earlier report. [2]")
  await expect(review).not.toContainText("Discussion")
  await click("Reject")
  await send("Delete the Details section")
  await expect(review).toContainText("## Details")
  await expect(review).not.toContainText("Discussion")
  expect(writes).toEqual([])
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(review.getByText("Accept changes")).toBeInViewport()
  await click("Accept changes")
  await expect.poll(() => writes.at(-1)).toBe(first + last)
  await send("有改好吗")
  await expect(canvas.locator(".assistant").last()).toContainText("applied to your private draft")
  await canvas.getByTestId("canvas-undo").click()
  await expect.poll(() => writes.at(-1)).toBe(body)
  expect(intents).toEqual(["edit", "edit", "answer", "auto", "auto"])
})
