import { expect, test } from "@playwright/test"
import { mockAIEnabled } from "./fixtures"

test("the document writer discusses first, applies a selection and respects newer text", async ({ page }) => {
  await mockAIEnabled(page, () => true)
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "en-US", expire: null })))
  const ui = (id: string) => page.getByTestId(id)
  let calls = 0
  const requests: { selection?: number[], history: unknown[] }[] = []
  let resume!: () => void
  const paused = new Promise<void>((resolve) => {
    resume = resolve
  })
  await page.route("**/api/aira/document-writing/*", async (route) => {
    requests.push(route.request().postDataJSON())
    calls++
    if (calls === 1)
      return route.fulfill({ json: { action: "answer", message: "Use a shorter phrase.", replacement: null } })
    if (calls === 3)
      await paused
    await route.fulfill({ json: { action: "replace", message: "", replacement: "draft" } })
  })
  await page.goto("/research-documents")
  await ui("new-research-document").click()
  await ui("create-document-confirm").click()
  const prose = page.locator(".ProseMirror[contenteditable=true]").first()
  await prose.fill("My initial text.")
  await expect(ui("document-save-state")).toHaveText("Saved", { timeout: 15000 })
  await prose.focus()
  await page.keyboard.press("Home")
  for (let i = 0; i < 3; i++)
    await page.keyboard.press("ArrowRight")
  for (let i = 0; i < 7; i++)
    await page.keyboard.press("Shift+ArrowRight")
  await ui("writing-selection-action").click()
  await expect(ui("document-writing")).toContainText("initial")
  expect(calls).toBe(0)
  const send = async (prompt: string) => {
    await ui("writing-input").fill(prompt)
    await ui("writing-send").click()
  }
  await send("What could I improve?")
  await expect(ui("document-writing")).toContainText("Use a shorter phrase.")
  await expect(prose).toContainText("My initial text.")
  expect(requests[0].selection).toEqual([3, 10])
  await send("Replace the selection with draft")
  await expect(prose).toContainText("My draft text.")
  expect(requests[1].history).toHaveLength(2)
  await expect(ui("document-save-state")).toHaveText("Saved")
  await page.setViewportSize({ width: 390, height: 850 })
  await ui("writing-undo").click()
  await expect(prose).toContainText("My initial text.")
  await expect(ui("document-save-state")).toHaveText("Saved")
  await page.setViewportSize({ width: 1440, height: 920 })
  await send("Replace it again")
  await expect.poll(() => calls).toBe(3)
  await prose.fill("Keep my typing.")
  resume()
  await expect(ui("document-writing").getByRole("alert")).toContainText("document changed")
  await expect(prose).toContainText("Keep my typing.")
})
