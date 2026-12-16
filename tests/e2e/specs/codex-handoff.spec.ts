import { randomUUID } from "node:crypto"
import { expect, test } from "@playwright/test"
import { loadFixtures } from "./fixtures"

for (const [locale, width] of [["zh-CN", 1440], ["en-US", 390]] as const) {
  test(`Codex handoff for saved meetings and work (${locale})`, async ({ page, request, context }, info) => {
    const { lab, project } = await loadFixtures()
    const api = process.env.E2E_API_URL || "http://127.0.0.1:4100"
    const login = await request.post(`${api}/signin_by_email`, { data: { email: "dev.owner@airalogy.dev", password: "AiralogyDev123!" } })
    const headers = { "Auth-Token": (await login.json()).token }
    const policy = `${api}/external-access/labs/${lab.id}/policy`
    const previous = await (await request.get(policy, { headers })).json()
    if (!previous.enabled)
      expect((await request.put(policy, { headers, data: { enabled: true, blocked_fields: previous.blocked_fields, expected_revision: previous.revision } })).ok()).toBeTruthy()
    const grants = `${api}/external-access/grants`
    const grant = await request.post(grants, { headers, data: { name: "Synthetic handoff", project_id: project.id, scopes: ["collaboration:read", "collaboration:write"] } })
    expect(grant.ok(), await grant.text()).toBeTruthy()
    const { grant: connection, token } = await grant.json()
    try {
      await context.grantPermissions(["clipboard-read", "clipboard-write"])
      await page.addInitScript(lang => localStorage.setItem("lang", JSON.stringify({ data: lang, expire: null })), locale)
      await page.setViewportSize({ width, height: 880 })
      const base = process.env.E2E_DEPLOYMENT_MODE?.startsWith("single_") ? "" : `/orgs/${lab.uid}`
      const projectPath = `${base}/projects/${project.uid}`
      const repo = "https://git.example.org/team/demo.git"
      for (const kind of ["meeting", "work"] as const) {
        const meeting = kind === "meeting"
        const id = randomUUID()
        const title = meeting ? "项目周会 · 移动端体验复盘" : "修复移动端会议纪要横向溢出"
        const content = meeting ? { occurred_at: "2026-11-11T04:00:00Z", body: "仅供小组成员讨论的纪要", body_format: "md" } : { acceptance: "窄屏可完整阅读纪要" }
        const saved = await request.post(`${api}/${meeting ? "meetings" : "project-work"}`, { headers, data: { ...content, id, project_id: project.id, title } })
        expect(saved.ok(), await saved.text()).toBeTruthy()
        await page.goto(`${projectPath}/${meeting ? "meetings?meeting" : "work?item"}=${id}`)
        const trigger = page.getByTestId("codex-handoff")
        await expect(trigger).toBeVisible()
        await expect(page.getByTestId("codex-launch")).toHaveCount(0)
        await page.screenshot({ path: info.outputPath(`${kind}-${locale}.png`), animations: "disabled" })
        // Inspect the native link without opening a real desktop chat.
        const direct = await trigger.getAttribute("href")
        expect(direct).toMatch(/^codex:\/\/threads\/new\?prompt=/)
        await page.getByTestId("codex-options").click()
        const dialog = page.getByTestId("codex-handoff-dialog")
        await expect(dialog).toContainText(title)
        const link = dialog.getByTestId("codex-launch")
        const url = new URL((await link.getAttribute("href"))!)
        expect(url.href).toBe(direct)
        await expect(dialog.getByRole("tab")).toHaveCount(0)
        expect(url.searchParams.get("originUrl")).toBe(meeting ? null : repo)
        const prompt = url.searchParams.get("prompt")!
        expect(prompt).toContain(project.id)
        expect(prompt).toContain(`${meeting ? "get_meeting" : "get_project_work"}(id="${id}")`)
        for (const excluded of [title, "仅供小组", "窄屏可完整", connection.id, "http://", "apl_"])
          expect(prompt).not.toContain(excluded)
        expect(prompt).not.toContain(token)
        await expect.poll(() => dialog.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBeTruthy()
        await page.screenshot({ path: info.outputPath(`${kind}-handoff-${locale}.png`), animations: "disabled" })
        await dialog.getByTestId("codex-copy").click()
        expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(prompt)
        if (!meeting) {
          expect(prompt).toContain("list_project_work_activity")
          expect(prompt).toContain("set_project_work_review_state")
          expect(prompt).toContain("add_project_work_note")
        }
        if (meeting) {
          await dialog.locator("summary").last().click()
          const input = dialog.getByTestId("codex-origin").locator("input")
          await input.fill("https://user:secret@git.example.org/team/demo.git")
          await expect(link).not.toHaveAttribute("href", /.+/)
          await input.fill(repo)
          await expect(link).toHaveAttribute("href", /originUrl=/)
          // Exercise persistence but never launch an installed desktop app from CI.
          await link.evaluate(el => el.addEventListener("click", event => event.preventDefault(), { once: true }))
          await link.click()
        }
        await page.keyboard.press("Escape")
        await expect(dialog).toHaveCount(0)
        if (!meeting) {
          const result = await request.post(`${api}/mcp`, {
            headers: { Authorization: `Bearer ${token}`, Accept: "application/json, text/event-stream" },
            data: { jsonrpc: "2.0", id: 1, method: "tools/call", params: {
              name: "add_project_work_note",
              arguments: { id, kind: "comment", request_id: randomUUID(), expected_revision: (await saved.json()).revision, body: "Discussed layout. Review together next week." },
            } },
          })
          expect(result.ok(), await result.text()).toBeTruthy()
          const receipt = (await result.json()).result.structuredContent
          expect(receipt.saved).toBe(true)
          const move = await request.post(`${api}/mcp`, {
            headers: { Authorization: `Bearer ${token}`, Accept: "application/json, text/event-stream" },
            data: { jsonrpc: "2.0", id: 2, method: "tools/call", params: {
              name: "set_project_work_review_state",
              arguments: { id, state: "done", request_id: randomUUID(), expected_revision: receipt.revision, change_reason: "Both views verified by the owner." },
            } },
          })
          const moved = (await move.json()).result.structuredContent
          expect(moved.state).toBe("done")
          expect(moved.acceptance).toBe(content.acceptance)
          await page.reload()
          await page.getByTestId("work-activity-tab").click()
          await expect(page.getByTestId("work-editor")).toContainText("Discussed layout. Review together next week.")
          await expect(page.getByTestId("work-editor")).toContainText("Both views verified by the owner.")
          await page.screenshot({ path: info.outputPath(`feedback-${locale}.png`), animations: "disabled" })
        }
      }
    }
    finally {
      await request.delete(`${grants}/${connection.id}`, { headers })
      if (!previous.enabled) {
        const current = await (await request.get(policy, { headers })).json()
        await request.put(policy, { headers, data: { enabled: false, blocked_fields: previous.blocked_fields, expected_revision: current.revision } })
      }
    }
  })
}
