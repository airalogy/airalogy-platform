import { expect, test } from "@playwright/test"
import { loadFixtures, mockAIEnabled } from "./fixtures"

const python = 'if sample < limit:\n    print("<think>sample</think>")'
const plain = "alpha\n  beta"
const first = ["Example", "", "```python", python].join("\n")
const last = ["", "```", "", "```", plain, "```", "", "Use `sample` next."].join("\n")

test("Aira displays streamed fenced code and preserves its indentation and literal tags", async ({ page }) => {
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  await page.route("**/api/aira/skills/select", route => route.fulfill({ json: { skill: null } }))
  await page.addInitScript(({ first, last }) => {
    const fetch = window.fetch.bind(window)
    window.fetch = async (input, init) => {
      const url = input instanceof Request ? input.url : String(input)
      if (!url.includes("/chats/qa/message"))
        return fetch(input, init)
      const encoder = new TextEncoder()
      const message = (content: string) => encoder.encode(`data: ${JSON.stringify({ type: "message", data: { index: 0, message: { role: "assistant", content } } })}\n\n`)
      return new Response(new ReadableStream({
        start(controller) {
          controller.enqueue(message(first))
          window.addEventListener("finish-test-answer", () => {
            controller.enqueue(message(last))
            controller.enqueue(encoder.encode("data: [DONE]\n\n"))
            controller.close()
          }, { once: true })
        },
      }), { headers: { "Content-Type": "text/event-stream" } })
    }
  }, { first, last })
  await page.goto("/chat")
  await page.getByTestId("chat-input").locator("[contenteditable=true]").fill("Show a code sample")
  await page.getByTestId("chat-submit").click()
  const code = page.locator(".chat-markdown-body pre code")
  await expect(code.first()).toContainText(python)
  await page.evaluate(() => window.dispatchEvent(new Event("finish-test-answer")))
  await expect(page.locator(".chat-markdown-body p code", { hasText: "sample" })).toBeVisible()
  await expect(code).toHaveCount(2)
  expect((await code.first().textContent())?.trimEnd()).toBe(python)
  expect((await code.nth(1).textContent())?.trimEnd()).toBe(plain)
})

test("project Aira renders code in both legacy and sectioned replies", async ({ page }) => {
  const { project } = await loadFixtures()
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  await page.route("**/api/aira/skills/select", route => route.fulfill({ json: { skill: null } }))
  await page.route(/\/api\/meetings\/aira\/(answer|draft)$/, (route) => {
    const payload = route.request().postDataJSON()
    const reply = first + last
    return route.fulfill({ json: {
      id: payload.conversation_id,
      project_id: project.id,
      mode: "question",
      meeting_id: null,
      turns: [
        { user: payload.message, reply },
        { user: "A follow-up", reply, sections: [{ kind: "suggestion", text: reply }] },
      ],
    } })
  })
  await page.goto(`/orgs/${project.lab_uid}/projects/${project.uid}/meetings`)
  await page.getByTestId("project-aira").click()
  const panel = page.getByTestId("project-aira-panel")
  await panel.locator("textarea").fill("Show a code sample")
  await panel.locator("button[type=submit]").click()
  const code = panel.locator("pre code")
  await expect(code).toHaveCount(4)
  for (const [index, text] of [python, plain, python, plain].entries())
    expect((await code.nth(index).textContent())?.trimEnd()).toBe(text)
})
