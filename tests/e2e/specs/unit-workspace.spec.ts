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
  await page.goto(`/projects/my?unit=${root}`)
  for (const width of [1360, 390]) {
    await page.setViewportSize({ width, height: 844 })
    await expect(page.getByTestId("unit-filter")).toContainText("College")
    await expect(page.getByRole("link", { name: "Study 3", exact: true }).first()).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1)
    await page.screenshot({ path: testInfo.outputPath(`units-${width}.png`), animations: "disabled" })
  }
  expect((await request.put(url, { headers, data: { responsible_unit_id: sibling.id } })).ok()).toBeTruthy()
  expect(await count(root)).toBe(2)
  expect(await count(sibling.id)).toBe(1)
  expect(await count(sibling.id, true, viewer)).toBe(0)
  expect((await request.put(url, { headers, data: { responsible_unit_id: null } })).ok()).toBeTruthy()
  expect(await count(sibling.id)).toBe(0)
})
