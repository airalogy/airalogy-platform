import { expect, test } from "@playwright/test"

const path = "**/api/aira/skills/activity-review/"

test("review shares the workspace assistant, sends on demand and scopes follow-ups to visible references", async ({ page }) => {
  const ui = (id: string) => page.getByTestId(id)
  const panel = ui("review-aira-panel")
  const input = ui("review-aira-input")
  const calls: Record<string, unknown>[] = []
  let release!: () => void
  const deferred = new Promise<void>((resolve) => {
    release = resolve
  })
  let enabled = true
  await page.route(`${path}organizations`, route => route.fulfill({ json: [{ id: "org", name: "Example", uid: "demo" }] }))
  await page.route(`${path}scope`, route => route.fulfill({ json: {
    can_review_team: true,
    ai_enabled: enabled,
    projects: [],
    members: [
      { id: "1", name: "Alex", username: "first" },
      { id: "2", name: "Alex", username: "second" },
    ],
  } }))
  await page.route(`${path}heatmap`, route => route.fulfill({ json: [] }))
  await page.route(`${path}detail`, route => route.fulfill({ json: { items: [], has_more: false } }))
  await page.route(`${path}interpret`, route => route.fulfill({ status: 422, json: { detail: "Select a member" } }))
  await page.route(`${path}analyze`, async (route) => {
    const body = route.request().postDataJSON()
    calls.push(body)
    if (body.question === "Late reply")
      await deferred
    if (body.question === "Recheck permissions")
      return route.fulfill({ status: 403, json: { detail: "Member unavailable" } })
    const source = {
      kind: "work",
      identity: "sample",
      member_id: "1",
      member: "Alex",
      day: body.date_from,
      title: "Check source",
      href: "/my-work",
      project: "Team",
      project_id: "p1",
    }
    return route.fulfill({ json: { reviewed: 1, total: 1, findings: [{ category: "progress", text: "Ready for review.", sources: [source] }] } })
  })
  const url = "/activity-review?lab=org&team=1"
  await page.goto(url)
  await ui("review-aira-open").click()
  await expect(page.locator("main.review textarea")).toHaveCount(0)
  await expect(ui("review-aira-scope")).toContainText("Example")
  await ui("review-askProgress").click()
  await expect(input).not.toHaveValue("")
  const question = await input.inputValue()
  await ui("context-aira-close").click()
  await ui("header-aira").click()
  await expect(input).toHaveValue(question)
  expect(calls).toHaveLength(0)
  await ui("review-aira-send").click()
  await expect(panel.locator(".turn")).toHaveCount(1)
  await input.fill("What should I follow up on?")
  await input.press("Enter")
  await expect(panel.locator(".turn")).toHaveCount(2)
  expect(calls[1].previous).toEqual([{ question, references: [["work/sample/1"]] }])
  await input.fill("Late reply")
  await ui("review-aira-send").click()
  try {
    await expect.poll(() => calls.length).toBe(3)
    await page.locator("main.review [data-period=month]").click()
  }
  finally {
    release()
  }
  await expect(panel.locator(".turn")).toHaveCount(0)
  await input.fill("Review Alex")
  await ui("review-aira-detect").click()
  await expect(panel.getByRole("alert")).toHaveCount(0)
  await ui("review-aira-send").click()
  await expect(panel.getByRole("alert")).toBeVisible()
  await expect(ui("activity-review-members")).toBeVisible()
  await expect(panel.getByRole("checkbox")).not.toBeChecked()
  await ui("context-aira-close").click()
  await page.setViewportSize({ width: 390, height: 844 })
  await page.locator("button.cell").first().click()
  await page.locator(".day-detail .detail-head button").click()
  await expect(input).not.toHaveValue("")
  await expect(ui("review-aira-scope")).toContainText("Alex · @first")
  expect(calls).toHaveLength(3)
  await ui("review-aira-send").click()
  await expect(panel.locator(".turn")).toHaveCount(1)
  expect(calls[3]).toMatchObject({ members: ["1"], previous: [] })
  await input.fill("Recheck permissions")
  await ui("review-aira-send").click()
  await expect(panel.getByRole("alert")).toBeVisible()
  await expect(panel.locator(".turn")).toHaveCount(0)
  await ui("review-askProgress").click()
  await ui("review-aira-send").click()
  await panel.getByRole("link", { name: "Check source" }).click()
  await expect(page).toHaveURL(/\/my-work/)
  enabled = false
  await page.goto(url)
  await expect(page.locator("button.cell").first()).toBeVisible()
  await expect(ui("review-aira-open")).toHaveCount(0)
  expect(calls).toHaveLength(6)
})
