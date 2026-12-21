import { expect, test } from "@playwright/test"
import { loadFixtures } from "./fixtures"

test("project responsibility and access remain independent across branches", async ({ request, page }, testInfo) => {
  test.skip(!process.env.E2E_DEPLOYMENT_MODE?.startsWith("single"), "Single-organization workspace")
  test.setTimeout(120000)
  const { lab } = await loadFixtures()
  const base = process.env.E2E_API_URL || "http://127.0.0.1:4100"
  async function signIn(account: string) {
    const session = await request.post(`${base}/signin_by_email`, { data: { email: `dev.${account}@airalogy.dev`, password: "AiralogyDev123!" } })
    expect(session.ok()).toBeTruthy()
    return { "Auth-Token": (await session.json()).token }
  }
  const headers = await signIn("owner")
  const viewer = await signIn("viewer")
  const token = Date.now().toString(36)
  async function create(path: string, data: Record<string, unknown>) {
    const response = await request.post(base + path, { headers, data })
    expect(response.ok(), await response.text()).toBeTruthy()
    return response.json()
  }
  const units = "/access/organizational-units"
  const branch: number[] = []
  for (const name of ["College", "Department", "Lab", "Team"]) {
    const node = await create(units, { name, lab_id: lab.id, uid: `unit_${name.toLowerCase()}_${token}`, type_label: name, parent_unit_id: branch.at(-1) })
    expect(node.type_label).toBe(name)
    branch.push(node.id)
  }
  const root = branch[0]
  const leaf = branch[3]
  const sibling = await create(units, { lab_id: lab.id, uid: `other_${token}`, name: "Other lab" })
  const loop = await request.put(`${base}${units}/${root}`, { headers, data: { parent_unit_id: leaf, update_parent: true } })
  expect(loop.status()).toBe(409)
  const projects = []
  for (let level = 0; level < 3; ++level) {
    const project = await create("/projects", { lab_id: lab.id, uid: `unit_${token}_${level}`, name: `Study ${level + 1}`, type: 1, responsible_unit_id: leaf, parent_project_id: projects.at(-1)?.id })
    expect(project.depth).toBe(level)
    projects.push(project)
  }
  expect((await request.post(`${base}/projects`, { headers, data: { lab_id: lab.id, name: "Fourth level", uid: `deep_${token}`, type: 1, parent_project_id: projects[2].id } })).status()).toBe(400)
  expect((await request.delete(`${base}${units}/${leaf}`, { headers })).status()).toBe(409)
  async function count(unit: number, descendants = true, credentials = headers) {
    const res = await request.get(`${base}/projects`, { headers: credentials, params: { lab_id: lab.id, unit_id: unit, include_descendants: descendants } })
    expect(res.ok(), await res.text()).toBeTruthy()
    return (await res.json()).total_count
  }
  expect(await count(root)).toBe(3)
  expect(await count(root, false)).toBe(0)
  expect(await count(root, true, viewer)).toBe(0)
  expect(await count(sibling.id)).toBe(0)
  const url = `${base}/projects/${projects[0].id}`
  expect((await request.put(url, { headers: viewer, data: { responsible_unit_id: sibling.id } })).ok()).toBeFalsy()
  expect((await request.put(url, { headers, data: { responsible_unit_id: 2147483647 } })).status()).toBe(422)
  const procurement = `/organization-procurement/${lab.id}`
  await create(procurement, { id: crypto.randomUUID(), item: "Lab supplies", quantity: "2 boxes", responsible_unit_id: leaf })
  async function read(path: string, params: Record<string, string | number | boolean>, credentials = headers) {
    const response = await request.get(base + path, { headers: credentials, params })
    expect(response.ok(), await response.text()).toBeTruthy()
    return response.json()
  }
  expect((await read(procurement, { unit_id: root })).items).toHaveLength(1)
  expect((await read(procurement, { unit_id: root, include_descendants: false })).items).toHaveLength(0)
  expect((await read(procurement, { unit_id: sibling.id })).items).toHaveLength(0)
  await create("/access/grants", {
    lab_id: lab.id,
    subject_type: "org_unit",
    org_unit_id: sibling.id,
    scope_type: "project",
    project_id: projects[0].id,
    role_key: "viewer",
    inherit_to_children: false,
  })
  const shared = { unit_id: sibling.id, include_shared: true, lab_id: lab.id }
  expect((await read("/projects", shared)).total_count).toBe(1)
  expect((await read("/projects", shared, viewer)).total_count).toBe(0)
  expect((await read("/my-work", { unit_id: root, unit_lab_id: lab.id, scope: "visible", view: "projects" })).projects).toHaveLength(3)
  expect((await read("/my-work", { unit_id: root, unit_lab_id: lab.id, scope: "visible", view: "meetings" })).items).toHaveLength(0)
  const knowledge = `/access/labs/${lab.id}/unit-knowledge`
  const note = { scope_type: "project", lab_id: lab.id, project_id: projects[0].id, kind: "note", visibility: "project", title: "Planning note", body: "Team follow-up" }
  const item = await create("/knowledge/items", note)
  await create("/knowledge/items", { ...note, body: "Other context" })
  expect((await read(knowledge, { unit_id: leaf })).items).toHaveLength(2)
  expect((await read(knowledge, { unit_id: sibling.id })).items).toHaveLength(0)
  expect((await read(knowledge, { unit_id: sibling.id, include_shared: true })).items).toHaveLength(2)
  expect((await read(knowledge, { unit_id: leaf }, viewer)).items).toHaveLength(0)
  expect((await read(`/labs/${lab.id}/resource-library/inventory/balances`, { unit_id: leaf })).items).toHaveLength(0)
  const review = "/aira/skills/activity-review"
  const period = { lab_id: lab.id, unit_id: root, time_zone: "UTC", date_from: "2026-01-01", date_to: "2026-12-31" }
  const overview = await create(`${review}/unit-overview`, period)
  expect(overview.total.projects).toBe(3)
  expect(overview.rows[0].projects).toBe(3)
  expect(overview.total.finance).toBeNull()
  expect((await create(`${review}/unit-overview`, { ...period, unit_id: sibling.id })).total.projects).toBe(0)
  expect((await create(`${review}/unit-overview`, { ...period, include_descendants: false })).total.projects).toBe(0)
  expect((await create(`${review}/scope`, period)).projects).toHaveLength(3)
  expect((await request.post(`${base}${review}/scope`, { headers, data: { ...period, unit_id: sibling.id, project_id: projects[0].id } })).status()).toBe(404)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto(`/projects/my?unit=${leaf}`)
  await expect(page.getByTestId("unit-filter")).toContainText("Team · Lab")
  await expect(page.getByRole("link", { name: "Study 3", exact: true }).first()).toBeVisible()
  const rows = page.getByTestId("project-row")
  await expect(rows).toHaveCount(3)
  const firstBranch = rows.nth(0).locator("button[aria-expanded]")
  const secondBranch = rows.nth(1).locator("button[aria-expanded]")
  await expect(secondBranch).toHaveAccessibleName(/Study 2.*1 subproject/)
  await secondBranch.press("Enter")
  await expect(rows.nth(2)).toBeHidden()
  await expect(rows.nth(1)).toContainText("1 subproject")
  await firstBranch.click()
  await expect(rows.nth(1)).toBeHidden()
  await firstBranch.press("Space")
  await expect(secondBranch).toHaveAttribute("aria-expanded", "false")
  await secondBranch.click()
  await expect(rows.nth(2).getByRole("link", { name: "Study 3" })).toBeVisible()
  const pin = rows.nth(2).getByRole("button", { name: /Study 3/ })
  await pin.click()
  await expect(pin).toHaveAttribute("aria-pressed", "true")
  await pin.click()
  await expect(pin).toHaveAttribute("aria-pressed", "false")
  await page.goto(`/projects/my?unit=${root}`)
  for (const width of [1360, 820, 320, 390]) {
    await page.setViewportSize({ width, height: 844 })
    await expect(page.getByTestId("unit-filter")).toContainText("College")
    await expect(page.getByRole("link", { name: "Study 3", exact: true }).first()).toBeVisible()
    await expect(page.locator(".n-pagination")).toHaveCount(0)
    const positions = await rows.evaluateAll(items => items.map((row) => {
      const title = row.querySelector("a")!.getBoundingClientRect()
      const pin = row.querySelector("button[aria-pressed]")!.getBoundingClientRect()
      const badge = row.querySelector(".aira-type-status")!.getBoundingClientRect()
      return { indent: title.x, pin: pin.right, badge: badge.right, overflows: row.scrollWidth > row.clientWidth + 1 }
    }))
    expect(positions[2].indent).toBeGreaterThan(positions[1].indent)
    expect(positions[1].indent).toBeGreaterThan(positions[0].indent)
    expect(positions.every(row => !row.overflows && row.pin === positions[0].pin)).toBe(true)
    if (width >= 820)
      expect(positions.every(row => row.badge === positions[0].badge)).toBe(true)
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1)
    await expect(page.getByRole("contentinfo")).toHaveCount(0)
    await page.screenshot({ path: testInfo.outputPath(`units-${width}.png`), animations: "disabled" })
  }
  await page.getByTestId("unit-view").selectOption("report")
  await expect(page.getByTestId("metric-projects")).toHaveText("3")
  await expect(page.getByTestId("unit-finance")).toHaveCount(0)
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1)
  await page.screenshot({ path: testInfo.outputPath("unit-report-390.png"), animations: "disabled" })
  await page.getByTestId("unit-report-panel").getByRole("button", { name: /Department/ }).click()
  await expect(page.getByTestId("unit-filter")).toContainText("Department")
  await expect(page.getByTestId("metric-projects")).toHaveText("3")
  await page.getByTestId("unit-view").selectOption("review")
  await expect(page.getByTestId("unit-review-panel").locator("table")).toBeVisible()
  await page.screenshot({ path: testInfo.outputPath("unit-review-390.png"), animations: "disabled" })
  await page.getByTestId("unit-view").selectOption("purchase")
  await expect(page.getByTestId("procurement")).toContainText("Lab supplies")
  await page.setViewportSize({ width: 1360, height: 844 })
  await page.getByTestId("unit-knowledge").click()
  await page.locator(`a[href*="item=${item.id}"]`).click()
  await expect(page.locator(".knowledge-card")).toHaveCount(1)
  await expect(page.locator(".knowledge-card")).toContainText("Team follow-up")
  await page.getByTestId("scope-switch").selectOption(String(sibling.id))
  await expect(page.getByTestId("unit-filter")).toContainText("Other lab")
  await expect(page.getByTestId("procurement")).toHaveCount(0)
  await expect(page.getByRole("link", { name: "Study 3", exact: true })).toHaveCount(0)
  await page.goto("/projects/my")
  const switcher = page.getByTestId("scope-switch")
  await expect(switcher).toHaveValue("")
  await switcher.selectOption(String(sibling.id))
  await expect(page).toHaveURL(new RegExp(`[?&]unit=${sibling.id}$`))
  await expect(page.getByTestId("unit-filter")).toContainText("Other lab")
  await page.goBack()
  await expect(page).toHaveURL(/\/projects\/my$/)
  await expect(switcher).toHaveValue("")
  await expect(page.getByTestId("unit-filter")).not.toContainText("Other lab")
  await page.goForward()
  await expect(switcher).toHaveValue(String(sibling.id))
  await expect(page.getByTestId("unit-filter")).toContainText("Other lab")
  expect((await request.put(url, { headers, data: { responsible_unit_id: sibling.id } })).ok()).toBeTruthy()
  expect(await count(root)).toBe(2)
  expect(await count(sibling.id)).toBe(1)
  expect(await count(sibling.id, true, viewer)).toBe(0)
  expect((await request.put(url, { headers, data: { responsible_unit_id: null } })).ok()).toBeTruthy()
  expect(await count(sibling.id)).toBe(0)
})

test("find a unit, create a child in place and keep the parent selected on blocked deletion", async ({ page, request }) => {
  test.skip(process.env.E2E_DEPLOYMENT_MODE !== "single_organization", "Uses the structured organization UI")
  test.setTimeout(120000)
  const { lab } = await loadFixtures()
  const base = process.env.E2E_API_URL || "http://127.0.0.1:4100"
  const session = await request.post(`${base}/signin_by_email`, { data: { email: "dev.owner@airalogy.dev", password: "AiralogyDev123!" } })
  const headers = { "Auth-Token": (await session.json()).token }
  const uid = `lab_${Date.now().toString(36)}`
  const parent = await request.post(`${base}/access/organizational-units`, {
    headers,
    data: { lab_id: lab.id, name: "细胞影像实验室", type_label: "实验室", uid },
  })
  expect(parent.ok()).toBeTruthy()
  const parentId = (await parent.json()).id
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  await page.setViewportSize({ width: 390, height: 720 })
  await page.goto("/organization/organization")
  const tree = page.locator("#unit-directory")
  await tree.getByRole("textbox").fill(uid)
  await expect(tree.locator(".n-tree-node")).toHaveCount(1)
  await tree.getByText("细胞影像实验室", { exact: true }).click()
  await expect(tree).toBeHidden()
  await page.getByTestId("add-subunit").click()
  const dialog = page.getByRole("dialog")
  await expect(dialog.getByTestId("unit-parent")).toContainText("细胞影像实验室")
  await dialog.getByTestId("unit-name").locator("input").fill("图像分析组")
  await dialog.getByTestId("unit-uid").locator("input").fill(`team_${uid}`)
  const submit = dialog.getByRole("button", { name: "确认" })
  await expect(submit).toBeInViewport()
  const created = page.waitForResponse(res => res.url().endsWith("/access/organizational-units") && res.request().method() === "POST")
  await submit.click()
  const child = await created
  expect(child.ok()).toBeTruthy()
  expect((await child.json()).parent_unit_id).toBe(parentId)
  const details = page.locator(".organization-detail-pane")
  await expect(details.getByRole("heading", { name: "图像分析组" })).toBeVisible()
  await details.getByRole("button", { name: "细胞影像实验室" }).click()
  await expect(details.getByRole("heading", { name: "细胞影像实验室" })).toBeVisible()
  await details.getByRole("button", { name: "删除", exact: true }).click()
  await page.locator(".n-popconfirm").getByRole("button").last().click()
  await expect(details.getByText(/无法删除/)).toBeVisible()
  await expect(details.getByRole("heading", { name: "细胞影像实验室" })).toBeVisible()
  await page.getByRole("button", { name: "展开架构" }).click()
  await expect(tree.getByRole("textbox")).toHaveValue("")
  await expect(tree.getByText(/图像分析组/).first()).toBeVisible()
  await page.setViewportSize({ width: 820, height: 900 })
  await expect(tree).toBeVisible()
  await details.getByRole("link", { name: "查看单位项目" }).click()
  await expect(page.getByTestId("unit-filter")).toContainText("细胞影像实验室")
  expect(new URL(page.url()).searchParams.get("unit")).toBe(String(parentId))
})
