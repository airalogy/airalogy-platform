import { randomUUID } from "node:crypto"
import { expect, test } from "@playwright/test"
import { loadFixtures, mockAIEnabled } from "./fixtures"

test("members configure their project navigation, managers edit defaults separately", async ({ page, browser, request }, testInfo) => {
  // Multiple full app loads across navigation modes and viewport changes.
  test.setTimeout(150_000)
  const fixtures = await loadFixtures()
  const api = process.env.E2E_API_URL || "http://127.0.0.1:4100"
  const login = await request.post(`${api}/signin_by_email`, { data: { email: "dev.owner@airalogy.dev", password: "AiralogyDev123!" } })
  const headers = { "Auth-Token": (await login.json()).token }
  const uid = `nav_${randomUUID().slice(0, 8)}`
  const created = await request.post(`${api}/projects`, { headers, data: { lab_id: fixtures.lab.id, uid, name: `Navigation study ${uid}`, type: 1 } })
  expect(created.ok()).toBeTruthy()
  const project = await created.json()
  const endpoint = `${api}/projects/${project.id}/navigation`
  const path = process.env.E2E_DEPLOYMENT_MODE?.startsWith("single") ? `/projects/${uid}` : `/orgs/${fixtures.lab.uid}/projects/${uid}`
  const state = async () => (await request.get(endpoint, { headers })).json()
  const more = page.getByTestId("project-more")
  const dialog = page.getByRole("dialog")
  try {
    await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "en-US", expire: null })))
    await page.goto(`${path}/overview`, { waitUntil: "domcontentloaded" })
    await more.click()
    await page.getByRole("button", { name: "Customize navigation" }).click()
    await expect(dialog).toHaveAccessibleName("My project navigation")
    const pinned = dialog.locator('[data-pinned="true"]')
    const other = dialog.locator('[data-pinned="false"]')
    const row = (key: string) => dialog.locator(`[data-section="project-${key}"]`)
    const grip = (key: string) => row(key).locator(".drag-handle")
    await grip("documents").dragTo(row("overview"), { targetPosition: { x: 40, y: 2 } })
    await expect(pinned.locator("[data-section]").first()).toHaveAttribute("data-section", "project-documents")
    // The operations entry depends on organization settings. Exercise reordering
    // with the always-available log and check operations visibility separately.
    const modules = await request.get(`${api}/organizations/uid/${fixtures.lab.uid}/modules`, { headers })
    expect(modules.ok()).toBeTruthy()
    const catalog = await modules.json()
    const operations = catalog.items.find((item: { key: string }) => item.key === "operations")
    expect(operations).toBeDefined()
    await expect(row("operations")).toHaveCount(operations.enabled && !catalog.unavailable_entries?.includes("project-operations") ? 1 : 0)
    await grip("records").dragTo(row("documents"), { targetPosition: { x: 40, y: 2 } })
    await expect(pinned.locator("[data-section]").first()).toHaveAttribute("data-section", "project-records")
    await grip("records").dragTo(other.locator("[data-section]").first())
    await expect(other.locator('[data-section="project-records"]')).toBeVisible()
    await page.screenshot({ animations: "disabled", path: testInfo.outputPath("personal-navigation.png") })
    await dialog.getByRole("button", { name: "Unpin Documents", exact: true }).click()
    await dialog.getByRole("button", { name: "Save", exact: true }).click()
    await expect.poll(async () => (await state()).personal).not.toContain("project-documents")
    await page.reload()
    await expect(more).toBeVisible()
    await expect(page.locator('.n-tabs-tab[data-name="project-documents"]')).toHaveCount(0)
    await more.click()
    await page.getByRole("button", { name: "Pin Documents", exact: true }).click()
    await expect.poll(async () => (await state()).personal?.[0]).toBe("project-documents")

    await page.goto(`${path}/settings`)
    await page.getByRole("button", { name: "Configure default navigation" }).click()
    await expect(dialog).toHaveAccessibleName("Project default navigation")
    const originalOrder = await pinned.locator("[data-section]").evaluateAll(nodes => nodes.map(node => node.getAttribute("data-section")))
    const documentsIndex = originalOrder.indexOf("project-documents")
    expect(documentsIndex).toBeGreaterThan(0)
    await dialog.getByRole("button", { name: "Move Documents up", exact: true }).click()
    await dialog.getByRole("button", { name: "Save", exact: true }).click()
    await expect.poll(async () => (await state()).default?.indexOf("project-documents")).toBe(documentsIndex - 1)
    expect((await state()).personal[0]).toBe("project-documents")

    await page.setViewportSize({ width: 390, height: 844 })
    await page.goto("/users/dev_owner/settings")
    await page.getByRole("button", { name: "Choose a project" }).click()
    // Older projects may fill the first pages when the fixture is reused.
    const projects = dialog.getByRole("link")
    const targetProject = dialog.getByRole("link", { name: new RegExp(uid) })
    const next = dialog.locator(".n-pagination-item--button").last()
    await expect(projects.first()).toBeVisible()
    while (!await targetProject.count() && await next.count() && !await next.evaluate(el => el.classList.contains("n-pagination-item--disabled"))) {
      const previous = await projects.first().getAttribute("href")
      await next.click()
      await expect(projects.first()).not.toHaveAttribute("href", previous!)
      await expect(projects.first()).toBeVisible()
    }
    await expect(targetProject).toBeVisible()
    await targetProject.click()
    await expect(page).toHaveURL(new RegExp(`${uid}/overview.*navigation=personal`))
    await dialog.getByRole("button", { name: "Use project default" }).click()
    const failedSave = "**/api/projects/*/navigation/personal"
    await page.route(failedSave, route => route.fulfill({ status: 503, json: { detail: "Synthetic unavailable" } }), { times: 1 })
    await dialog.getByRole("button", { name: "Save", exact: true }).click()
    await expect(dialog.getByRole("alert")).toBeVisible()
    await dialog.getByRole("button", { name: "Save", exact: true }).click()
    await expect.poll(async () => (await state()).personal).toBeNull()
    await expect(dialog).toHaveCount(0)
    await more.focus()
    await page.keyboard.press("Enter")
    const documents = page.getByRole("link", { name: "Documents", exact: true })
    await expect(page.getByRole("button", { name: "Customize navigation" })).toBeVisible()
    await expect(page.locator(".more-list")).toBeVisible()
    await page.screenshot({ animations: "disabled", path: testInfo.outputPath("more-mobile.png") })
    await page.keyboard.press("Escape")
    await expect(more).toBeFocused()
    await page.goto(`${path}/scenarios`)
    await expect(page.locator('.n-tabs-tab[data-name="project-scenarios"]')).toHaveClass(/n-tabs-tab--active/)
    await expect(page.locator('.n-tabs-tab[data-name="project-scenarios"] .n-tabs-tab__label')).toBeInViewport({ ratio: 0.99 })
    await expect(documents).toHaveCount(0)
    // The visible tabs depend on font metrics and which tab the strip scrolled into view.
    await more.click()
    const overflow = page.locator(".more-list .more-row")
      .filter({ has: page.getByRole("button", { name: /^Unpin / }) })
      .locator("a:not([aria-current])")
      .first()
    await expect(overflow).toBeVisible()
    const overflowURL = await overflow.getAttribute("href")
    expect(overflowURL).toContain(`/${uid}/`)
    await overflow.click({ timeout: 10_000 })
    await expect(page).toHaveURL(overflowURL!)
    if (!overflowURL!.endsWith("/documents")) {
      const tab = page.locator('.n-tabs-tab[data-name="project-documents"]')
      await expect(tab).toBeVisible()
      const fits = await tab.evaluate((el) => {
        const viewport = el.closest(".n-tabs-nav-scroll-wrapper")!.getBoundingClientRect()
        const bounds = el.getBoundingClientRect()
        return bounds.left >= viewport.left && bounds.right <= viewport.right
      })
      if (fits) {
        await tab.click({ timeout: 10_000 })
      }
      else {
        await more.click()
        await expect(documents).toBeVisible()
        await documents.click({ timeout: 10_000 })
      }
    }
    await expect(page).toHaveURL(new RegExp(`${uid}/documents$`))
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()

    const touch = await browser.newContext({ baseURL: new URL(page.url()).origin, storageState: await page.context().storageState(), viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true })
    try {
      const phone = await touch.newPage()
      await phone.goto(`${path}/overview?navigation=personal`)
      const group = phone.getByRole("dialog").locator('[data-pinned="true"]')
      const handle = group.locator('[data-section="project-overview"] .drag-handle')
      const target = group.locator("[data-section]").nth(1)
      const nextSection = await target.getAttribute("data-section")
      expect(nextSection).toBeTruthy()
      await expect(handle).toBeVisible()
      const cdp = await touch.newCDPSession(phone)
      const scrollArea = (await group.boundingBox())!
      const swipeX = scrollArea.x + scrollArea.width / 2
      const swipeY = scrollArea.y + scrollArea.height - 12
      await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x: swipeX, y: swipeY }] })
      for (let step = 1; step <= 8; step++) {
        await cdp.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: swipeX, y: swipeY - step * 9 }] })
        await phone.waitForTimeout(30)
      }
      await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] })
      await expect.poll(() => group.evaluate(list => list.scrollTop)).toBeGreaterThan(0)
      await expect(group.locator("[data-section]").first()).toHaveAttribute("data-section", "project-overview")
      await handle.scrollIntoViewIfNeeded()
      const sourceBox = (await handle.boundingBox())!
      const targetBox = (await target.boundingBox())!
      const x = sourceBox.x + sourceBox.width / 2
      const y = sourceBox.y + sourceBox.height / 2
      const end = targetBox.y + targetBox.height - 2
      await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y }] })
      // Hold the handle past the touch-only delay, then drag like a finger.
      await phone.waitForTimeout(250)
      for (let step = 1; step <= 8; step++) {
        await cdp.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x, y: y + (end - y) * step / 8 }] })
        await phone.waitForTimeout(30)
      }
      await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] })
      await expect(group.locator("[data-section]").first()).toHaveAttribute("data-section", nextSection!)
      await phone.getByRole("button", { name: "Cancel", exact: true }).click()
      expect((await state()).personal).toBeNull()
    }
    finally {
      await touch.close()
    }

    const empty = await request.put(`${endpoint}/personal`, { headers, data: { previous: null, pinned: [] } })
    expect(empty.ok()).toBeTruthy()
    await page.goto(`${path}/overview?navigation=personal`)
    await expect(pinned.locator("[data-section]")).toHaveCount(0)
    await grip("overview").dragTo(pinned)
    await expect(pinned.locator("[data-section]").first()).toHaveAttribute("data-section", "project-overview")
    await dialog.getByRole("button", { name: "Save", exact: true }).click()
    await expect.poll(async () => (await state()).personal).toEqual(["project-overview"])
  }
  finally {
    await request.delete(`${api}/projects/${project.id}`, { headers })
  }
})

test("narrow project navigation keeps meeting actions and the selected tab accessible", async ({ page }, testInfo) => {
  const { project } = await loadFixtures()
  const single = process.env.E2E_DEPLOYMENT_MODE?.startsWith("single")
  const path = single ? `/projects/${project.uid}` : `/orgs/${project.lab_uid}/projects/${project.uid}`
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto(`${path}/meetings`)
  const more = page.getByTestId("project-more")
  const aira = page.getByTestId("project-aira")
  const nav = page.locator(".project-tabs > .n-tabs-nav")
  const meetingTab = nav.locator(".n-tabs-tab--active[data-name='project-meetings']")
  const selected = meetingTab.locator(".n-tabs-tab__label")
  await expect(aira).toBeVisible()
  for (const width of [390, 320, 733, 1049, 1440, 375]) {
    await page.setViewportSize({ width, height: 844 })
    await expect(more).toBeInViewport({ ratio: 1 })
    await expect(aira).toBeInViewport({ ratio: 1 })
    await expect(selected).toBeVisible()
    await expect(selected).toBeInViewport({ ratio: 0.99 })
    await expect(nav.locator(".workspace-help-trigger")).toBeInViewport({ ratio: 1 })
    if (single)
      await expect(nav.getByRole("button", { name: "分享", exact: true })).toBeInViewport({ ratio: 1 })
    const tab = (await selected.boundingBox())!
    const indicator = (await nav.locator(".n-tabs-bar").boundingBox())!
    const gap = indicator.y - tab.y - tab.height
    expect((await meetingTab.boundingBox())!.height).toBeGreaterThanOrEqual(44)
    expect(gap).toBeGreaterThanOrEqual(4)
    expect(gap).toBeLessThanOrEqual(10)
    const menu = (await more.boundingBox())!
    const action = (await aira.boundingBox())!
    expect(Math.abs(tab.y + tab.height / 2 - menu.y - menu.height / 2)).toBeLessThan(2)
    expect(action.y + action.height <= menu.y).toBe(width <= 733)
    if (width <= 390) {
      const header = page.getByTestId("project-header")
      await expect(header.getByRole("heading")).toBeVisible()
      await expect.poll(() => header.evaluate(el => el.clientWidth - el.querySelector("h2")!.clientWidth)).toBeLessThan(56)
    }
    await expect.poll(() => nav.locator(".n-tabs-tab[data-clipped]:not(.n-tabs-tab--active) .n-tabs-tab__label:visible").count()).toBe(0)
    expect(await nav.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBeTruthy()
    await nav.screenshot({ animations: "disabled", path: testInfo.outputPath(`nav-${width}.png`) })
  }
  await more.focus()
  await page.keyboard.press("Enter")
  await expect(page.locator(".more-list a").first()).toBeFocused()
  await page.keyboard.press("Escape")
  await expect(more).toBeFocused()
  await more.click()
  await page.getByRole("link", { name: "概览", exact: true }).click()
  await expect(nav.locator('.n-tabs-tab--active[data-name="project-overview"] .n-tabs-tab__label')).toBeInViewport({ ratio: 0.99 })
})
