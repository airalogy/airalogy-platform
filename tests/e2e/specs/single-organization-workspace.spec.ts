import { Buffer } from "node:buffer"
import { randomUUID } from "node:crypto"
import { expect, test } from "@playwright/test"
import { changeHeaderLanguage, loadFixtures, mockAIEnabled, selectVisibleOption } from "./fixtures"

test.skip(process.env.E2E_DEPLOYMENT_MODE !== "single_organization", "Uses the isolated company workspace profile")
test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
})

test("company home, navigation and management remain usable at mobile and desktop widths", async ({ page }, testInfo) => {
  const status = await (await page.request.get("/api/instance")).json()
  expect(status.organization).toEqual(status.lab)
  expect(status.organization.organization_type).toBe("company")
  expect(status.single_organization).toBe(true)
  expect(status.ai_enabled).toBe(false)
  await page.goto("/home")
  await expect(page.getByTestId("single-lab-identity")).toHaveText("Dev R&D Company")
  await expect(page.getByTestId("home-project-card").first()).toBeVisible()
  await expect(page.getByTestId("home-resources").getByRole("link", { name: "库存", exact: true })).toHaveAttribute("href", "/organization/resources/inventory")
  await expect(page.getByTestId("home-resources")).toContainText("组织日志")
  await expect(page.getByTestId("home-resources")).not.toContainText("实验室")
  for (const width of [1440, 820, 390]) {
    await page.setViewportSize({ width, height: 980 })
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth - innerWidth), { message: `Page fits at ${width}px` }).toBeLessThanOrEqual(1)
    await page.screenshot({ path: testInfo.outputPath(`company-home-${width}.png`), fullPage: true, animations: "disabled" })
  }
  await page.setViewportSize({ width: 1440, height: 980 })
  await page.getByTestId("organization-management-entry").click()
  await expect(page).toHaveURL(/\/members$/)
  await page.locator(".n-tabs-tab[data-name=lab-settings]").click()
  await expect(page.getByRole("heading", { name: "组织管理", exact: true })).toBeVisible()
  await expect(page.getByText("组织类型", { exact: true })).toBeVisible()
  await expect(page.getByText("组织名称", { exact: true })).toBeVisible()
  await page.goto("/labs/dev_lab/members")
  await page.getByRole("button", { name: "邀请成员", exact: true }).click()
  await expect(page.getByRole("dialog")).toContainText("组织角色")
  await expect(page.getByRole("dialog")).toContainText("协作者")
  await expect(page.getByRole("dialog")).not.toContainText("实验室")
})

test("organization log and export use the organization vocabulary", async ({ page }) => {
  await page.goto("/organization/records")
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 860 })
    await expect(page.getByRole("heading", { name: "组织日志", exact: true })).toBeVisible()
    const trigger = page.getByTestId("record-export-trigger")
    await expect(trigger).toHaveText("导出实验记录")
    await trigger.click()
    const modal = page.getByTestId("record-export-modal")
    await expect(modal).toContainText("仅组织所有者可以导出本组织的原始实验记录")
    await modal.getByRole("button", { name: "取消", exact: true }).click()
  }
  await page.setViewportSize({ width: 1440, height: 860 })
  await changeHeaderLanguage(page, "English")
  await expect(page.getByRole("heading", { name: "Organization log", exact: true })).toBeVisible()
})

test("the Airalogy product wordmark and a configured organization logo have separate identities", async ({ page }, testInfo) => {
  const original = (await (await page.request.get("/api/instance")).json()).organization
  const company = { ...original, uid: "airalogy", name: "Airalogy" }
  let logo: string | null = null
  await page.route("**/api/instance", async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...await response.json(), organization: company, lab: company } })
  })
  await page.route("**/api/labs/uid/airalogy", async (route) => {
    const url = new URL(route.request().url())
    url.pathname = `/api/labs/uid/${original.uid}`
    const response = await route.fetch({ url: url.href })
    const { data } = await response.json()
    await route.fulfill({ response, json: { data: { ...data, ...company, logo_url: logo } } })
  })
  await page.goto("/home")
  const header = page.getByTestId("app-shell-header")
  const brand = header.getByTestId("platform-brand")
  const organization = header.getByTestId("single-lab-identity")
  await expect(header.getByTestId("organization-management-entry")).toBeVisible()
  for (const width of [1440, 876, 390, 320]) {
    await page.setViewportSize({ width, height: 844 })
    await expect(header.locator("..")).toHaveCSS("height", "56px")
    await expect(header.locator("..")).toHaveCSS("background-color", "rgb(246, 249, 255)")
    await expect(brand.locator("svg")).toHaveAttribute("viewBox", "0 0 684 184")
    await expect(organization).toHaveCount(0)
    await expect(header.getByTestId("global-create-trigger")).toBeInViewport()
    if (width < 1280) {
      const menu = header.getByTestId("workspace-menu-trigger")
      await menu.click()
      await expect(page.getByRole("link", { name: "项目", exact: true })).toBeVisible()
      await menu.click()
    }
    if (width === 876 || width === 390) {
      await header.evaluate(el => (el.ownerDocument.activeElement as HTMLElement)?.blur())
      await header.screenshot({ path: testInfo.outputPath(`airalogy-header-${width}.png`) })
    }
  }
  logo = "/images/avatar_default.svg"
  await page.reload()
  await expect(organization).toHaveText("Airalogy")
  await expect(organization.locator("img")).toHaveAttribute("src", logo)
  await expect(brand.locator("svg")).toHaveAttribute("viewBox", "0 0 184 184")
  company.name = "独立验收机构"
  await page.setViewportSize({ width: 1440, height: 980 })
  await page.reload()
  await expect(organization).toHaveText(company.name)
  await expect(organization.locator("img")).toBeVisible()
  await expect(brand.locator("svg")).toHaveAttribute("viewBox", "0 0 684 184")
})

test("narrow navigation shows the full location and marks the active desktop entry", async ({ page }) => {
  await mockAIEnabled(page, () => true)
  for (const [route, label] of [["/home", "首页"], ["/organization/members", "组织管理"], ["/chat", "全部对话"]]) {
    await page.setViewportSize({ width: 876, height: 844 })
    await page.goto(route)
    const header = page.getByTestId("app-shell-header")
    await expect(header.getByTestId("organization-management-entry")).toBeVisible()
    if (label !== "首页")
      await expect(header.getByRole("button", { name: label === "全部对话" ? "Aira" : label, exact: true })).toHaveAttribute("aria-current", "page")
    for (const width of [390, 320]) {
      await page.setViewportSize({ width, height: 844 })
      const current = header.getByTestId("workspace-menu-trigger").locator(".truncate")
      await expect(current).toHaveText(label)
      await expect.poll(() => current.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1)
      await expect(header.getByTestId("account-menu")).toBeInViewport({ ratio: 1 })
    }
  }
})

test("English navigation keeps the current section readable on a narrow phone", async ({ page }) => {
  await mockAIEnabled(page, () => true)
  for (const [route, label] of [["/organization/members", "Organization"], ["/chat", "All chats"], ["/research/tasks", "Home"]]) {
    await page.setViewportSize({ width: 876, height: 844 })
    await page.goto(route)
    const header = page.getByTestId("app-shell-header")
    await changeHeaderLanguage(page, "English")
    for (const width of [761, 320]) {
      await page.setViewportSize({ width, height: 844 })
      const current = header.getByTestId("workspace-menu-trigger").locator(".truncate")
      await expect(current).toHaveText(label)
      await expect.poll(() => current.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1)
      await expect(header.getByRole("button", { name: "中文", exact: true })).toBeInViewport({ ratio: 1 })
    }
  }
})

test("organization display names can be cleared and personal notes stay secondary", async ({ page }, testInfo) => {
  await page.route("**/api/project-guests/people?**", async (route) => {
    const response = await route.fetch()
    const result = await response.json()
    await route.fulfill({ response, json: { ...result, list: result.list.map((u: object) => ({ ...u, user_alias: "Synthetic private note" })) } })
  })
  await page.goto("/organization/members")
  const row = page.locator(".member-list__item").filter({ has: page.getByRole("button", { name: "操作", exact: true }) }).first()
  await expect(row).toBeVisible()
  const profile = row.locator("a").first()
  const accountLink = await profile.getAttribute("href")
  const { project } = await loadFixtures()
  async function openAction(name: string) {
    await row.getByRole("button", { name: "操作", exact: true }).click()
    await page.locator(".n-dropdown-menu:visible").getByText(name, { exact: true }).click()
  }
  await openAction("变更角色")
  await expect(page.getByRole("dialog")).toContainText("的角色")
  await expect(page.getByRole("dialog").getByRole("radio", { name: /管理者/ })).toBeVisible()
  await page.getByRole("dialog").getByRole("button", { name: "取消", exact: true }).click()
  const name = `合成显示名-${randomUUID().slice(0, 8)}`
  await openAction("设置组织内显示名")
  const dialog = page.getByRole("dialog")
  const field = dialog.getByRole("textbox")
  const original = await field.inputValue()
  try {
    await expect(dialog).toContainText("清空后使用成员的个人昵称")
    await field.fill(name)
    await dialog.screenshot({ path: testInfo.outputPath("organization-name-dialog-desktop.png"), animations: "disabled" })
    await dialog.getByRole("button", { name: "保存", exact: true }).click()
    await expect(profile).toContainText(name)
    await expect(profile).toHaveAttribute("href", accountLink!)
    await expect(profile).not.toContainText("Synthetic private note")
    await profile.hover()
    await expect(page.getByText("个人备注（仅自己可见） · Synthetic private note").first()).toBeVisible()
    await page.reload()
    await expect(profile).toContainText(name)
    await page.goto(`/projects/${project.uid}/meetings`)
    await page.getByTestId("meeting-new").click()
    await page.getByTestId("meeting-people").locator(".n-select").first().click()
    await expect(page.locator(".n-base-select-option").filter({ hasText: name })).toBeVisible()
    await page.goto(`/projects/${project.uid}/work`)
    await page.getByTestId("work-new").click()
    await page.getByTestId("work-assignee").locator(".n-select").click()
    await expect(page.locator(".n-base-select-option").filter({ hasText: name })).toBeVisible()
    await page.setViewportSize({ width: 320, height: 844 })
    await page.goto("/organization/members")
    const mobileProfile = page.locator(`.member-list__item a[href="${accountLink}"]`).first()
    const mobileRow = page.locator(".member-list__item").filter({ has: page.locator(`a[href="${accountLink}"]`) })
    await mobileRow.getByRole("button", { name: "操作", exact: true }).click()
    await page.locator(".n-dropdown-menu:visible").getByText("设置组织内显示名", { exact: true }).click()
    await expect(dialog).toBeInViewport({ ratio: 0.99 })
    await dialog.screenshot({ path: testInfo.outputPath("organization-name-dialog-mobile.png"), animations: "disabled" })
    await field.fill("")
    await dialog.getByRole("button", { name: "保存", exact: true }).click()
    await expect(mobileProfile).not.toContainText(name)
    await expect(mobileProfile).toHaveAttribute("href", accountLink!)
  }
  finally {
    if (original) {
      await page.setViewportSize({ width: 876, height: 844 })
      await page.goto("/organization/members")
      await openAction("设置组织内显示名")
      await field.fill(original)
      await dialog.getByRole("button", { name: "保存", exact: true }).click()
    }
  }
})

test("project work opens research automation with the current project selected", async ({ page }) => {
  await page.goto("/home")
  await page.getByTestId("home-project-card").first().locator('a[href$="/overview"]').first().click()
  await expect(page).toHaveURL(/\/projects\/[^/]+\/overview$/)
  const projectBase = new URL(page.url()).pathname.replace(/\/overview$/, "")
  const projectName = (await page.getByTestId("project-header").getByRole("heading").textContent())!.trim()
  expect(projectName).toBeTruthy()
  const workTab = page.locator('.n-tabs-tab[data-name="project-work"]')
  await expect(workTab).toHaveText("工作")
  await workTab.click()
  const nav = page.getByTestId("project-work-navigation")
  const link = nav.getByRole("link", { name: "科研自动化" })
  await expect(link).toHaveAttribute("href", `${projectBase}/research`)
  const scopedList = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname === "/api/research-tasks" && Boolean(url.searchParams.get("project_id"))
  })
  await link.click()
  expect((await scopedList).ok()).toBeTruthy()
  await expect(page.getByRole("heading", { name: "科研自动化", exact: true })).toBeVisible()
  await expect(link).toHaveAttribute("aria-current", "page")
  await expect(workTab).toHaveClass(/n-tabs-tab--active/)
  await page.getByRole("button", { name: "新建科研任务" }).first().click()
  const projectSelect = page.getByRole("dialog").locator(".n-base-selection--disabled").first()
  await expect(projectSelect).toContainText(projectName)
  await expect(projectSelect).not.toContainText("Dev R&D Company")
  await page.keyboard.press("Escape")
  await nav.getByRole("link", { name: "研发事项" }).click()
  await expect(page).toHaveURL(`${projectBase}/work`)
})

test("home links a pending research review to its task and labels the project", async ({ page }) => {
  const taskId = "a182eb65-e9e7-4a1c-9d3c-66d513994d67"
  await page.route(/\/api\/research-tasks\?/, route => route.fulfill({ json: {
    tasks: [{ id: taskId, title: "复核成像结果", project: { name: "细胞成像项目" } }],
    total_count: 1,
  } }))
  await page.goto("/home")
  const panel = page.getByTestId("home-attention-panel")
  const review = panel.locator(".workbench-task").filter({ hasText: "复核成像结果" })
  await expect(review).toContainText("细胞成像项目")
  await expect(review.getByRole("link", { name: "复核成像结果" })).toHaveAttribute("href", `/research/tasks/${taskId}`)
  await expect(panel.getByRole("link", { name: /待我处理/ })).toHaveAttribute("href", "/my-work?view=todos&scope=mine&period=all")
  await expect(page.getByTestId("home-resources").locator('a[href="/research/tasks"]')).toHaveCount(0)
})

test("workspace help explains neighboring tabs without changing the active view", async ({ page }) => {
  await page.goto("/home")
  await page.getByTestId("home-project-card").first().locator('a[href$="/overview"]').first().click()
  await expect(page).toHaveURL(/\/projects\/[^/]+\/overview$/)
  const projectUrl = page.url()
  const overview = page.locator('.n-tabs-tab[data-name="project-overview"]')
  await expect(overview).toBeVisible()
  const tabs = page.locator('.n-tabs-tab[data-name^="project-"]')
  const names = await tabs.evaluateAll(nodes => nodes.map(node => node.getAttribute("data-name")))
  expect(names.slice(0, 9)).toEqual([
    "project-overview",
    "project-protocols",
    "project-documents",
    "project-literature",
    "project-work",
    "project-meetings",
    "project-members",
    "project-materials",
    "project-knowledge",
  ])

  const help = page.getByRole("button", { name: "文档、文献、资料和知识怎么选？" })
  await help.focus()
  const explanation = page.getByRole("tooltip").filter({ hasText: "显微镜" })
  await expect(explanation.locator("dt")).toHaveText(["文档", "文献", "资料", "知识"])
  await page.keyboard.press("Escape")
  await expect(explanation).toHaveCount(0)
  await expect(page).toHaveURL(projectUrl)

  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 })
    const documents = page.locator('.n-tabs-tab[data-name="project-documents"]')
    await documents.click()
    await expect(page).toHaveURL(projectUrl.replace(/\/overview$/, "/documents"))
    await expect(page.getByTestId("research-documents-list")).toBeVisible()
    await page.locator('.n-tabs-tab[data-name="project-literature"]').click()
    await expect(page).toHaveURL(projectUrl.replace(/\/overview$/, "/literature"))
    await expect(page.getByRole("heading", { name: "项目文献库" })).toBeVisible()
    await overview.click()
    await expect(page).toHaveURL(projectUrl)
  }

  await page.goto("/organization/resources/inventory")
  const stockHelp = page.getByRole("button", { name: "资源和库存有什么区别？" })
  await stockHelp.hover()
  await expect(page.getByRole("tooltip").locator("dt")).toHaveText(["资源", "库存"])
  await expect(page).toHaveURL("/organization/resources/inventory")
})

test("recent meeting and log destinations have labels and reopen their original section", async ({ page }) => {
  const { project } = await loadFixtures()
  const base = `/projects/${project.uid}`
  for (const [section, label, marker] of [["meetings", "会议", "meeting-search"], ["records", "日志", "activity-type"]]) {
    await page.goto(`${base}/${section}`)
    await expect(page.getByTestId(marker)).toBeVisible()
    await page.getByTestId("platform-brand").click()
    const card = page.getByTestId("home-project-card").filter({ has: page.locator(`a[href="${base}/overview"]`) })
    await expect(card.getByText(label, { exact: true })).toBeVisible()
    await expect(card.getByTestId("home-resume-project")).toHaveAttribute("href", `${base}/${section}`)
  }
})

test("choosing an organization logo uploads it once and saves its attachment ID", async ({ page }) => {
  const organization = (await (await page.request.get("/api/instance")).json()).organization
  await page.goto("/organization/members")
  await page.locator(".n-tabs-tab[data-name=lab-settings]").click()
  const attachmentId = randomUUID()
  let uploads = 0
  await page.route("**/api/attachments/", async (route) => {
    uploads++
    await route.fulfill({ json: { id: attachmentId, filename: "test-logo.png", url: "/images/avatar_default.svg" } })
  })
  // Exercise the save form without changing the shared test organization's identity.
  await page.route(`**/api/organizations/${organization.id}`, async (route) => {
    if (route.request().method() === "PUT")
      await route.fulfill({ json: { ...organization, logo: attachmentId } })
    else
      await route.fallback()
  })
  const upload = page.waitForResponse(r => r.url().endsWith("/api/attachments/"))
  await page.locator("input[type=file]").first().setInputFiles({
    name: "test-logo.png",
    mimeType: "image/png",
    buffer: Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGMQjz8GAAHNAT1PNjFiAAAAAElFTkSuQmCC", "base64"),
  })
  await upload
  const save = page.waitForRequest(r => r.method() === "PUT" && r.url().endsWith(`/organizations/${organization.id}`))
  await page.getByRole("button", { name: "保存更改", exact: true }).click()
  expect((await save).postDataJSON().logo).toBe(attachmentId)
  expect(uploads).toBe(1)
})

test("a company member writes a private document and resumes the same project from a legacy link", async ({ page }) => {
  const f = await loadFixtures()
  await page.goto(`/labs/${f.lab.uid}/projects/${f.project.uid}/protocols`)
  await expect(page.locator(".global-breadcrumb")).not.toContainText("dev_lab")
  await expect(page.getByRole("heading", { name: "Quickstart Protocol Testing", exact: true })).toBeVisible()
  await page.goto(`/labs/${f.lab.uid}/projects/${f.project.uid}/documents`)
  await expect(page.getByTestId("document-audience").first()).toContainText("组织所有者")
  await expect(page.getByTestId("document-audience").first()).not.toContainText("实验室")
  await page.goto("/home")
  await page.getByTestId("home-project-card").filter({ hasText: "Quickstart Protocol Testing" }).getByTestId("home-resume-project").click()
  await expect(page).toHaveURL(/quickstart\/documents$/)
  await page.goto("/home")
  await page.getByTestId("global-create-trigger").click()
  await page.getByRole("button", { name: "新建文档", exact: true }).click()
  const dialog = page.getByTestId("new-document-dialog")
  await expect(dialog.getByTestId("document-audience")).toContainText("仅自己可见")
  await dialog.getByTestId("new-document-title").locator("input").fill(`合成眼镜研发想法 ${randomUUID()}`)
  const response = page.waitForResponse(r => r.url().endsWith("/api/research-documents") && r.request().method() === "POST")
  await dialog.getByTestId("create-document-confirm").click()
  const created = await response
  expect(created.ok(), await created.text()).toBeTruthy()
  const document = await created.json()
  expect(document.scope_type).toBe("personal")
  await expect(page.getByTestId("research-document-editor")).toBeVisible()
  const viewer = await page.request.post("/api/signin_by_email", { data: { email: "dev.viewer@airalogy.dev", password: "AiralogyDev123!" } })
  const headers = { "Auth-Token": (await viewer.json()).token }
  const denied = await page.request.get(`/api/research-documents/${document.id}`, { headers })
  expect([403, 404]).toContain(denied.status())
  const update = await page.request.put(`/api/organizations/${f.lab.id}`, { headers, data: { description: "Denied", organization_type: "institution" } })
  expect(update.status()).toBe(403)
})

test("workspace header separates navigation from creation and opens Aira on the current page", async ({ page }, testInfo) => {
  await mockAIEnabled(page, () => true)
  await page.goto("/home")
  const header = page.getByTestId("app-shell-header")
  const create = header.getByTestId("global-create-trigger")
  const account = header.getByTestId("account-menu")
  for (const width of [1440, 1329, 390, 320]) {
    await page.setViewportSize({ width, height: 900 })
    await expect(create).toBeInViewport({ ratio: 1 })
    await expect(account).toBeInViewport({ ratio: 1 })
    expect(await header.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBeTruthy()
    if (width >= 1280) {
      const nav = header.getByTestId("workspace-navigation")
      await expect(nav.getByRole("link")).toHaveText(["首页", "项目", "协议", "文档", "知识"])
      const more = header.getByTestId("workspace-more")
      const moreBox = (await more.boundingBox())!
      expect((await create.boundingBox())!.x - moreBox.x - moreBox.width).toBeGreaterThan(16)
      await more.click()
      const menu = page.locator(".n-dropdown-menu:visible")
      await expect(menu.getByText("日志", { exact: true })).toBeVisible()
      await expect(menu.getByText(/科研任务|科研自动化/)).toHaveCount(0)
      await more.click()
      await header.getByTestId("header-aira").click()
    }
    else {
      await header.getByTestId("workspace-menu-trigger").click()
      await expect(page.getByRole("link", { name: "日志", exact: true }).last()).toBeVisible()
      await expect(page.getByRole("link", { name: /科研任务|科研自动化/ })).toHaveCount(0)
      await header.getByTestId("workspace-menu-trigger").click()
      await account.click()
      await page.locator(".n-dropdown-menu:visible").getByText("Aira", { exact: true }).click()
    }
    const panel = page.getByTestId("home-aira-panel")
    await expect(panel.getByTestId("open-aira-history")).toHaveAttribute("href", /\/chat/)
    await page.keyboard.press("Escape")
    await create.click()
    await expect(page.getByText("新建协议", { exact: true }).last()).toBeVisible()
    await create.click()
    await page.goto("/home")
    await header.screenshot({ path: testInfo.outputPath(`navigation-${width}.png`) })
  }
})

test.describe("touch navigation", () => {
  test.use({ hasTouch: true, viewport: { width: 390, height: 844 } })

  test("a phone user can change language directly from the workspace header", async ({ page }) => {
    await page.goto("/home")
    const language = page.getByTestId("header-language-switch")
    const create = page.getByTestId("global-create-trigger")
    const english = language.getByRole("button", { name: "English", exact: true })
    await expect(english).toBeInViewport({ ratio: 1 })
    await expect(english).toHaveAttribute("lang", "en-US")
    await english.tap()
    await expect(page.locator("html")).toHaveAttribute("lang", "en-US")
    await expect(create).toHaveAccessibleName("New")
    const chinese = language.getByRole("button", { name: "中文", exact: true })
    await expect(chinese).toHaveAttribute("lang", "zh-CN")
    await chinese.focus()
    await chinese.press("Enter")
    await expect(english).toBeFocused()
    await expect(page.locator("html")).toHaveAttribute("lang", "zh-CN")
    await expect(create).toHaveAccessibleName("新建")
    await expect(page).toHaveURL(/\/home$/)
  })
})

test("project libraries switch the entire destination without showing an organization prefix", async ({ page }, testInfo) => {
  const { lab, project } = await loadFixtures()
  const login = await page.request.post("/api/signin_by_email", { data: { email: "dev.owner@airalogy.dev", password: "AiralogyDev123!" } })
  const headers = { "Auth-Token": (await login.json()).token }
  const uid = `library_${randomUUID().slice(0, 8)}`
  const name = `项目文献对照组 ${uid}`
  const created = await page.request.post("/api/projects", { headers, data: { lab_id: lab.id, uid, name, type: 1 } })
  expect(created.ok()).toBeTruthy()
  const other = await created.json()
  try {
    const picker = page.getByTestId("knowledge-project-switcher")
    const library = page.locator(".knowledge-page")
    const requests: URL[] = []
    page.on("request", (request) => {
      const url = new URL(request.url())
      if (["/api/knowledge/papers", "/api/knowledge/items"].includes(url.pathname))
        requests.push(url)
    })
    await page.goto(`/projects/${project.uid}/literature`)
    await expect(picker).toHaveText("Quickstart Protocol Testing")
    for (const width of [1023, 390, 320]) {
      await page.setViewportSize({ width, height: 950 })
      await expect(picker).toBeInViewport({ ratio: 0.99 })
      expect(await library.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBeTruthy()
      await library.screenshot({ animations: "disabled", path: testInfo.outputPath(`project-library-${width}.png`) })
    }
    await picker.click()
    await selectVisibleOption(page, name)
    await expect(page).toHaveURL(`/projects/${uid}/literature`)
    await expect(picker).toHaveText(name)
    await expect.poll(() => requests.at(-1)?.searchParams.get("project_id")).toBe(other.id)
    await library.locator("header").getByRole("button", { name: "导入文献" }).click()
    const destination = page.getByTestId("paper-destination")
    await expect(destination).toContainText(name)
    await expect(destination).not.toContainText("Dev R&D Company")
    const dialog = page.locator(".knowledge-modal")
    await dialog.locator(".n-select").first().click()
    await selectVisibleOption(page, "手工元数据")
    await dialog.getByPlaceholder("输入正式发表标题").fill(`示例文献 ${uid}`)
    const preview = page.waitForResponse(response => response.url().endsWith("/api/knowledge/papers/import/preview"))
    await dialog.getByRole("button", { name: "预览导入" }).click()
    const result = await preview
    expect(result.ok()).toBeTruthy()
    expect(result.request().postDataJSON()).toMatchObject({ scope_type: "project", lab_id: lab.id, project_id: other.id, visibility: "project" })
    await page.keyboard.press("Escape")
    await page.goto(`/projects/${uid}/knowledge`)
    await expect(picker).toHaveText(name)
    await picker.click()
    await selectVisibleOption(page, "Quickstart Protocol Testing")
    await expect(page).toHaveURL(`/projects/${project.uid}/knowledge`)
    await expect(picker).toHaveText("Quickstart Protocol Testing")
    await expect.poll(() => requests.at(-1)?.searchParams.get("project_id")).toBe(project.id)
    expect(requests.every(url => url.searchParams.get("scope_type") === "project" && url.searchParams.get("lab_id") === lab.id)).toBeTruthy()
    await library.locator("header").getByRole("button", { name: "新建知识条目" }).click()
    await expect(page.locator(".knowledge-editor-modal")).toContainText("Quickstart Protocol Testing")
    await expect(page.locator(".knowledge-editor-modal")).not.toContainText("Dev R&D Company")
  }
  finally {
    await page.request.delete(`/api/projects/${other.id}`, { headers })
  }
})

test("library scope is static for one project and disambiguates identical project names", async ({ page }) => {
  const { lab, project } = await loadFixtures()
  const current = { ...project, lab_id: lab.id, name: "Quickstart Protocol Testing" }
  const projects = [current]
  await page.route(/\/api\/users\/[^/]+\/projects\?.*$/, route => route.fulfill({ json: { projects, total_count: projects.length } }))
  const picker = page.getByTestId("knowledge-project-switcher")
  await page.goto(`/projects/${project.uid}/literature`)
  await expect(page.locator(".knowledge-scope-label")).toHaveText(current.name)
  await expect(picker).toHaveCount(0)

  projects.push({ ...current, id: randomUUID(), uid: "other_project" })
  await page.reload()
  await expect(picker).toHaveText(`${current.name} (${current.uid})`)
  await picker.click()
  await expect(page.locator(".n-base-select-option:visible").getByText(`${current.name} (other_project)`, { exact: true })).toBeVisible()
})

test("Aira starts protocol context selection at the project in a company workspace", async ({ page }) => {
  await mockAIEnabled(page, () => true)
  await page.goto("/chat")
  await page.getByRole("button", { name: "添加上下文或附件" }).click()
  await page.locator(".n-dropdown-menu:visible").getByText("Protocols", { exact: true }).click()
  const picker = page.locator(".n-modal .n-cascader")
  await picker.click()
  await page.locator(".n-cascader-menu:visible").getByText("Quickstart Protocol Testing", { exact: true }).click()
  await expect(picker).toContainText("Quickstart Protocol Testing")
  await expect(picker).not.toContainText("Dev R&D Company")
})
