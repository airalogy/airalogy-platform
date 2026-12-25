import type { Locator, Page } from "@playwright/test"
import { expect, test } from "@playwright/test"
import { localDate } from "./meetings-test-date"

test.use({ hasTouch: true })

async function createSchedule(page: Page) {
  const api = page.request
  const login = await api.post("/api/signin_by_email", { data: { email: "dev.owner@airalogy.dev", password: "AiralogyDev123!" } })
  expect(login.ok()).toBeTruthy()
  const headers = { "Auth-Token": (await login.json()).token }
  const source = await api.get("/api/projects/by_uid", { headers, params: { lab_uid: "dev_lab", project_uid: "quickstart" } })
  const uid = `gantt_${crypto.randomUUID().slice(0, 8)}`
  const project = await api.post("/api/projects", { headers, data: { lab_id: (await source.json()).lab_id, uid, name: "Synthetic Gantt", type: 1 } })
  expect(project.ok(), await project.text()).toBeTruthy()
  const projectId = (await project.json()).id
  const today = new Date()
  function day(offset: number) {
    const date = new Date(today)
    date.setDate(today.getDate() + offset)
    return localDate(date)
  }
  async function create(title: string, start: number | null, end: number | null, parents: string[] = [], kind = "task") {
    const id = crypto.randomUUID()
    const response = await api.post("/api/project-work", {
      headers,
      data: { project_id: projectId, id, title, kind, dependency_ids: parents, planned_start: start === null ? null : day(start), planned_end: end === null ? null : day(end) },
    })
    expect(response.ok(), await response.text()).toBeTruthy()
    return id
  }
  return { uid, api, headers, day, create }
}

test("Gantt previews both grips and moves, then persists only confirmed changes", async ({ page }, info) => {
  const { uid, api, headers, day, create } = await createSchedule(page)
  const first = await create("Prepare", 1, 4)
  const second = await create("Review", 5, 5, [first])
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "en-US", expire: null })))
  await page.setViewportSize({ width: 906, height: 1000 })
  const writes: string[] = []
  page.on("request", (r) => {
    if (r.method() === "PATCH" && r.url().endsWith("/schedule"))
      writes.push(r.postData()!)
  })
  await page.goto(`/labs/dev_lab/projects/${uid}/work?view=plan`)
  const plan = page.getByTestId("work-plan")
  const preview = plan.getByTestId("schedule-preview")
  const scroller = plan.locator(".gantt-container")
  const group = plan.locator(`.bar-wrapper[data-id="${first}"]`)
  const bar = group.locator("rect.bar")
  const successor = plan.locator(`.bar-wrapper[data-id="${second}"] rect.bar`)
  const geometry = () => bar.evaluate((el: SVGRectElement) => [el.x.baseVal.value, el.width.baseVal.value])
  await expect(bar).toBeVisible({ timeout: 25000 })
  const [initial, width] = await geometry()
  expect(width).toBeCloseTo(80)
  const step = width / 4
  const nextX = await successor.getAttribute("x")
  await scroller.evaluate(el => el.scrollIntoView({ block: "center", behavior: "instant" }))
  await scroller.evaluate((el, left) => el.scrollTo({ left, behavior: "instant" }), initial - 60)

  async function drag(side: "left" | "right" | "move", offset: number, expected: number[]) {
    const target = side === "move" ? bar : group.locator(`.work-grip[data-side="${side}"]`)
    const rect = (await target.boundingBox())!
    const x = rect.x + rect.width / 2
    const y = rect.y + rect.height / 2
    await page.mouse.move(x, y)
    await page.mouse.down()
    await page.mouse.move(x + step * offset, y, { steps: 5 })
    await expect(plan.locator(".drag-range")).toBeVisible()
    expect(await geometry()).toEqual(expected)
    await page.mouse.up()
    await expect(preview).toBeVisible()
    expect(await geometry()).toEqual(expected)
  }

  const area = (await scroller.boundingBox())!
  const beforePan = await scroller.evaluate(el => el.scrollLeft)
  await page.mouse.move(area.x + 240, area.y + 12)
  await page.mouse.down()
  await page.mouse.move(area.x + 210, area.y + 12, { steps: 3 })
  await page.mouse.up()
  expect(await scroller.evaluate(el => el.scrollLeft)).toBe(beforePan + 30)
  await expect(preview).toHaveCount(0)
  await drag("left", 1, [initial + step, width - step])
  await expect(preview).toContainText(`${day(2)} – ${day(4)}`)
  await page.keyboard.press("Escape")
  await expect(preview).toHaveCount(0)
  expect(await geometry()).toEqual([initial, width])
  await drag("move", -1, [initial - step, width])
  await expect(preview).toContainText(`${day(0)} – ${day(3)}`)
  await preview.getByRole("button", { name: "Cancel" }).click()
  await drag("right", 1, [initial, width + step])
  await expect(preview).toContainText(`${day(1)} – ${day(5)}`)
  await expect(successor).toHaveAttribute("x", nextX!)
  await preview.getByRole("checkbox").check()
  await expect(successor).toHaveAttribute("x", String(Number(nextX) + step))
  await preview.getByRole("checkbox").uncheck()
  await expect(successor).toHaveAttribute("x", nextX!)
  expect(writes).toHaveLength(0)
  await plan.screenshot({ path: info.outputPath("gantt-preview.png") })
  await preview.getByRole("button", { name: "Confirm schedule" }).click()
  await expect(preview).toHaveCount(0)
  expect(writes).toHaveLength(1)
  expect(JSON.parse(writes[0]).changes).toHaveLength(1)
  await page.reload()
  await expect(bar).toHaveAttribute("width", String(width + step))
  const read = await api.get(`/api/project-work/${first}`, { headers })
  expect(await read.json()).toMatchObject({ planned_start: day(1), planned_end: day(5) })
  await page.setViewportSize({ width: 390, height: 844 })
  for (const name of ["Day", "Month", "Week"]) {
    await plan.getByRole("button", { name, exact: true }).click()
    await expect(group.locator(".work-grip")).toHaveCount(2)
    expect(await scroller.evaluate(el => el.scrollHeight - el.clientHeight)).toBe(0)
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
  }
  await scroller.evaluate(el => el.scrollIntoView({ block: "center", behavior: "instant" }))
  await scroller.evaluate((el, left) => el.scrollTo({ left, behavior: "instant" }), initial - 60)
  await drag("right", -1, [initial, width])
  await drag("left", 1, [initial + step, width - step])
  await preview.getByRole("button", { name: "Cancel" }).click()
  expect(await geometry()).toEqual([initial, width + step])
  expect(writes).toHaveLength(1)

  // A real touch gesture can become a native swipe even after pointer capture.
  const touch = await page.context().newCDPSession(page)
  async function swipe(x: number, y: number, dx: number) {
    await touch.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y }] })
    for (let i = 1; i <= 6; i++)
      await touch.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: x + dx * i / 6, y }] })
    await touch.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] })
  }
  await scroller.evaluate(el => el.scrollIntoView({ block: "center", behavior: "instant" }))
  const grip = (await group.locator('.work-grip[data-side="right"]').boundingBox())!
  await swipe(grip.x + grip.width / 2, grip.y + grip.height / 2, -2 * step)
  await expect(preview).toContainText(`${day(1)} – ${day(3)}`)
  await preview.getByRole("button", { name: "Cancel" }).click()
  const grid = (await scroller.boundingBox())!
  const previous = await scroller.evaluate(el => el.scrollLeft)
  await swipe(grid.x + grid.width * 0.8, grid.y + 15, -70)
  await expect.poll(() => scroller.evaluate(el => el.scrollLeft)).toBeGreaterThan(previous)
  await expect(preview).toHaveCount(0)
  expect(writes).toHaveLength(1)
  await touch.detach()
})

test("partial dates render as editable points without inventing a duration", async ({ page }, info) => {
  const { uid, api, headers, day, create } = await createSchedule(page)
  const prepare = await create("Collect examples", 0, 2)
  const due = await create("Review list", null, 4, [prepare])
  const open = await create("Research", 1, null)
  const gate = await create("Launch", null, 5, [], "milestone")
  const late = await create("Pending follow-up", null, -1)
  await create("Backlog", null, null)
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  await page.setViewportSize({ width: 1100, height: 920 })
  await page.goto(`/labs/dev_lab/projects/${uid}/work?view=plan`)
  const plan = page.getByTestId("work-plan")
  const preview = plan.getByTestId("schedule-preview")
  const group = (id: string) => plan.locator(`.bar-wrapper[data-id="${id}"]`)
  const marker = group(due).locator(".work-point")
  await expect(marker).toBeVisible({ timeout: 25000 })
  await expect(plan.locator(".row-open")).toHaveCount(5)
  await expect(plan.locator("button.schedule-row")).toHaveCount(1)
  await expect(plan.locator("button.schedule-row")).toContainText("Backlog")
  await expect(group(gate)).toHaveClass(/is-milestone/)
  await expect(group(late)).toHaveClass(/is-overdue/)
  await expect(group(open).locator(".work-point")).toBeVisible()
  const line = group(open).locator(".open-line")
  await expect(line).toHaveCSS("stroke-dasharray", "4px, 3px")
  expect(await line.evaluate((path: SVGPathElement) => path.getTotalLength())).toBeGreaterThan(0)
  await expect(plan.locator(`path[data-from="${prepare}"][data-to="${due}"]`)).toHaveCount(1)
  await plan.screenshot({ path: info.outputPath("date-types.png") })
  async function drag(target: Locator, days: number) {
    await plan.locator(".gantt-container").evaluate(el => el.scrollIntoView({ block: "center", behavior: "instant" }))
    await target.hover()
    const b = (await target.boundingBox())!
    const x = b.x + b.width / 2
    const y = b.y + b.height / 2
    await page.mouse.move(x, y)
    await page.mouse.down()
    await page.mouse.move(x + 20 * days, y, { steps: 6 })
    await expect(plan.locator(".drag-range")).toBeVisible()
    await page.mouse.up()
    await expect(preview).toBeVisible()
  }
  async function confirm(id: string, start: string | null, end: string | null) {
    const saved = page.waitForResponse(r => r.request().method() === "PATCH" && r.url().endsWith("/schedule"))
    await preview.getByRole("button", { name: "确认保存排期" }).click()
    const response = await saved
    expect(response.ok(), await response.text()).toBeTruthy()
    expect(response.request().postDataJSON().changes).toMatchObject([{ id, start, end }])
    await expect(preview).toHaveCount(0)
    const read = await api.get(`/api/project-work/${id}`, { headers })
    expect(await read.json()).toMatchObject({ planned_start: start, planned_end: end })
    await page.reload()
    await expect(group(id)).toBeVisible()
  }
  await drag(marker, 1)
  await expect(preview).toContainText(day(5))
  await confirm(due, null, day(5))
  await expect(group(due)).toHaveAttribute("data-shape", "due")
  await drag(group(due).locator('[data-side="left"]'), -2)
  await expect(group(due)).toHaveAttribute("data-shape", "range")
  await confirm(due, day(3), day(5))
  await expect(group(due)).toHaveAttribute("data-shape", "range")
  await drag(group(open).locator(".work-point"), 1)
  await confirm(open, day(2), null)
  await drag(group(open).locator('[data-side="right"]'), 2)
  await expect(group(open)).toHaveAttribute("data-shape", "range")
  await page.keyboard.press("Escape")
  await expect(group(open)).toHaveAttribute("data-shape", "start")
  await group(gate).locator(".work-point").click()
  await expect(page.getByTestId("work-reader")).toContainText("Launch")
})
