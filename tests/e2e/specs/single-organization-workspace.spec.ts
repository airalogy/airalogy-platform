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
  await page.getByTestId("home-resources").locator("summary").click()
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
  const brand = page.getByTestId("platform-brand")
  const organization = page.getByTestId("single-lab-identity")
  await expect(page.getByTestId("organization-management-entry")).toBeVisible()
  for (const width of [1440, 876, 390, 320]) {
    await page.setViewportSize({ width, height: 844 })
    if (width <= 800) {
      await expect(header.locator("..")).toHaveCSS("height", "56px")
      await expect(header.locator("..")).toHaveCSS("background-color", "rgb(246, 249, 255)")
    }
    else {
      await expect(header).toBeHidden()
      await expect(page.getByTestId("workspace-sidebar")).toBeVisible()
      await expect(page.getByTestId("app-shell-content")).toHaveCSS("margin-top", "0px")
    }
    if (width <= 800)
      await page.getByTestId("workspace-menu-trigger").click()
    await expect(brand.locator("svg")).toHaveAttribute("viewBox", width === 876 ? "0 0 184 184" : "0 0 684 184")
    await expect(organization).toHaveCount(0)
    await expect(page.getByTestId("global-create-trigger")).toBeInViewport()
    await expect(page.getByTestId("workspace-navigation").getByRole("link", { name: "项目", exact: true })).toBeVisible()
    if (width <= 800)
      await page.getByTestId("collapse-sidebar").click()
    if (width === 876 || width === 390) {
      await header.evaluate(el => (el.ownerDocument.activeElement as HTMLElement)?.blur())
      await (width > 800 ? page.getByTestId("workspace-sidebar") : header).screenshot({ path: testInfo.outputPath(`airalogy-header-${width}.png`) })
    }
  }
  await page.setViewportSize({ width: 876, height: 844 })
  logo = "/images/avatar_default.svg"
  await page.reload()
  await page.getByTestId("workspace-menu-trigger").click()
  await expect(organization).toHaveText("Airalogy")
  await expect(organization.locator("img")).toHaveAttribute("src", logo)
  await expect(brand.locator("svg")).toHaveAttribute("viewBox", "0 0 684 184")
  company.name = "独立验收机构"
  await page.setViewportSize({ width: 1440, height: 980 })
  await page.reload()
  await expect(organization).toHaveText(company.name)
  await expect(organization.locator("img")).toBeVisible()
  await expect(brand.locator("svg")).toHaveAttribute("viewBox", "0 0 684 184")
})

test("navigation pins follow More across desktop, rail, locale and phone", async ({ page }) => {
  // Only the entries available to this user may be promoted from More.
  const pinned = new Set(["hub", "lab-access"])
  let fail = true
  await page.route("**/api/workspace/navigation", async (route) => {
    if (route.request().method() === "PUT") {
      const { entry, pinned: value } = route.request().postDataJSON()
      if (fail) {
        fail = false
        return route.fulfill({ status: 503, json: { detail: "Unavailable" } })
      }
      if (value)
        pinned.add(entry)
      else
        pinned.delete(entry)
    }
    return route.fulfill({ json: { pinned: Array.from(pinned) } })
  })
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto("/home")
  const nav = page.getByTestId("workspace-navigation")
  const more = page.getByTestId("workspace-more")
  const panel = page.getByTestId("workspace-more-panel")
  const pin = panel.getByTestId("nav-pin-my-meetings")
  const meetings = nav.getByTestId("nav-entry-my-meetings")
  await more.press("Enter")
  await expect(pin).toHaveAttribute("aria-disabled", "false")
  await expect(nav.getByTestId("nav-entry-hub")).toHaveCount(0)
  await expect(nav.getByTestId("nav-entry-lab-access")).toHaveCount(0)
  await pin.click()
  await expect(panel.getByRole("alert")).toBeVisible()
  await expect(meetings).toHaveCount(0)
  await pin.press("Enter")
  await expect(pin).toHaveAttribute("aria-pressed", "true")
  await expect(meetings).toHaveText("会议")
  await expect(page).toHaveURL(/\/home$/)
  await page.keyboard.press("Escape")
  await expect(more).toBeFocused()
  await page.reload()
  await meetings.click()
  await expect(page).toHaveURL(/view=meetings/)
  await expect(nav.locator("[aria-current=page]")).toHaveCount(1)
  await expect(meetings).toHaveAttribute("aria-current", "page")
  await changeHeaderLanguage(page, "English")
  await expect(meetings).toHaveAccessibleName("Meetings")
  await page.setViewportSize({ width: 1049, height: 860 })
  await meetings.hover()
  await expect(page.getByTestId("rail-hint")).toHaveText("Meetings")
  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByTestId("workspace-menu-trigger").click()
  await more.click()
  await expect(pin).toHaveAccessibleName("Unpin Meetings from main navigation")
  await pin.click()
  await expect(pin).toHaveAttribute("aria-pressed", "false")
  await panel.getByTestId("workspace-more-back").click()
  await expect(meetings).toHaveCount(0)
  // Meetings is a Work tab when its personal shortcut is removed.
  await expect(page).toHaveURL(/view=meetings/)
  await expect(nav.getByTestId("nav-entry-my-work")).toHaveAttribute("aria-current", "page")
  await expect(nav.locator("[aria-current=page]")).toHaveCount(1)
  expect(Array.from(pinned)).toEqual(["hub", "lab-access"])
})

test("collapsed sidebar labels follow hover and keyboard focus without covering menus", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1049, height: 860 })
  await page.goto("/home")
  const sidebar = page.getByTestId("workspace-sidebar")
  const hint = page.getByTestId("rail-hint")
  const home = sidebar.getByTestId("workspace-navigation").getByRole("link", { name: "首页" })
  const more = sidebar.getByTestId("workspace-more")
  await expect(page.getByTestId("home-project-card").first()).toBeVisible()
  // Sample the first frame instead of waiting for a delayed tooltip to appear.
  await home.evaluate((el) => {
    el.addEventListener("pointerover", () => {
      requestAnimationFrame(() => {
        const label = document.querySelector('[data-testid="rail-hint"]')
        el.setAttribute("data-first-frame", label?.checkVisibility() ? label.textContent! : "hidden")
      })
    }, { once: true })
  })
  await home.hover()
  await expect(home).toHaveAttribute("data-first-frame", "首页")
  await expect(hint).toHaveText("首页")
  expect((await hint.boundingBox())!.x).toBeGreaterThan((await sidebar.boundingBox())!.width)
  await page.screenshot({ path: testInfo.outputPath("sidebar-hover.png") })
  await page.keyboard.press("Escape")
  await expect(hint).toBeHidden()
  await page.mouse.move(400, 200)
  await home.focus()
  await page.keyboard.press("Tab")
  await expect(hint).toHaveText("工作")
  await page.keyboard.press("Tab")
  await expect(hint).toHaveText("项目")
  await more.hover()
  await expect(hint).toHaveText("更多")
  await more.click()
  await expect(hint).toBeHidden()
  await page.keyboard.press("Escape")
  await sidebar.getByTestId("workspace-menu-trigger").click()
  await home.hover()
  await expect(home).toHaveText("首页")
  await expect(hint).toBeHidden()
})

test("organization shortcut stays aligned with sidebar labels in both languages", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 844 })
  await page.goto("/home")
  const sidebar = page.getByTestId("workspace-sidebar")
  const entry = sidebar.getByTestId("organization-management-entry")
  for (const [lang, text, fullName] of [["zh", "组织管理", "组织管理"], ["en", "Organization", "Organization management"]]) {
    await page.setViewportSize({ width: 1440, height: 844 })
    if (lang === "en")
      await changeHeaderLanguage(page, "English")
    for (const width of [1440, 820, 320]) {
      await page.setViewportSize({ width, height: 844 })
      if (width === 320)
        await page.getByTestId("workspace-menu-trigger").click()
      await expect(entry).toBeInViewport({ ratio: 1 })
      await expect(entry).toHaveAccessibleName(fullName)
      if (width === 820) {
        await entry.hover()
        await expect(page.getByTestId("rail-hint")).toHaveText(fullName)
        await expect(entry).not.toHaveAttribute("title")
      }
      else {
        await expect(entry).toHaveAttribute("title", fullName)
      }
      await expect(entry).toHaveText(width === 820 ? "" : text)
      if (width !== 820) {
        // Read both labels in one frame while the phone drawer slides in.
        const bounds = await sidebar.evaluate((root) => {
          const label = root.querySelector('[data-testid="organization-management-entry"] span')!
          const about = root.querySelector('[data-testid="workspace-about"] span')!
          const range = document.createRange()
          range.selectNodeContents(label)
          return { lines: range.getClientRects().length, delta: range.getBoundingClientRect().x - about.getBoundingClientRect().x }
        })
        expect(bounds.lines).toBe(1)
        expect(Math.abs(bounds.delta)).toBeLessThan(1)
      }
      await sidebar.locator(".sidebar-bottom").screenshot({ path: testInfo.outputPath(`sidebar-${lang}-${width}.png`), animations: "disabled" })
      if (width === 320)
        await page.getByTestId("collapse-sidebar").click()
    }
  }
})

test("narrow navigation shows the full location and marks the active desktop entry", async ({ page }) => {
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  for (const [route, label] of [["/home", "首页"], ["/organization/members", "组织管理"], ["/chat", "全部对话"]]) {
    await page.setViewportSize({ width: 876, height: 844 })
    await page.goto(route)
    const header = page.getByTestId("app-shell-header")
    await expect(page.getByTestId("organization-management-entry")).toBeVisible()
    if (label !== "首页")
      await expect(page.getByRole("button", { name: label === "全部对话" ? "Aira" : label, exact: true })).toHaveAttribute("aria-current", "page")
    for (const width of [390, 320]) {
      await page.setViewportSize({ width, height: 844 })
      const current = header.getByTestId("workspace-location")
      await expect(current).toHaveText(label)
      await expect.poll(() => current.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1)
      await expect(header.getByTestId("account-menu")).toBeInViewport({ ratio: 1 })
    }
  }
})

test("English navigation keeps the current section readable on a narrow phone", async ({ page }) => {
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  for (const [route, label] of [["/organization/members", "Organization"], ["/chat", "All chats"], ["/research/tasks", "Home"]]) {
    await page.setViewportSize({ width: 876, height: 844 })
    await page.goto(route)
    const header = page.getByTestId("app-shell-header")
    await changeHeaderLanguage(page, "English")
    for (const width of [761, 320]) {
      await page.setViewportSize({ width, height: 844 })
      const current = header.getByTestId("workspace-location")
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
  // The owner also has an actions menu, but cannot change their own role.
  const row = page.locator(".member-list__item").filter({ has: page.getByRole("link", { name: /@dev_collaborator/ }) })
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
  await openAction("设置机构内姓名")
  const dialog = page.getByRole("dialog")
  const field = dialog.getByRole("textbox")
  const original = await field.inputValue()
  try {
    await expect(dialog).toContainText("清空后使用个人显示名")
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
    await profile.click()
    await expect(page.getByTestId("profile-name")).toHaveText(name)
    await expect(page.getByTestId("profile-name")).not.toContainText("Synthetic private note")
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
    await page.locator(".n-dropdown-menu:visible").getByText("设置机构内姓名", { exact: true }).click()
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
      await openAction("设置机构内姓名")
      await field.fill(original)
      await dialog.getByRole("button", { name: "保存", exact: true }).click()
    }
  }
})

test("issues and research automation open independently in the current project", async ({ page }) => {
  await page.goto("/home")
  await page.getByTestId("home-project-card").first().locator('a[href$="/overview"]').first().click()
  await expect(page).toHaveURL(/\/projects\/[^/]+\/overview$/)
  const projectBase = new URL(page.url()).pathname.replace(/\/overview$/, "")
  const projectName = (await page.getByTestId("project-header").getByRole("heading").textContent())!.trim()
  expect(projectName).toBeTruthy()
  const workTab = page.locator('.n-tabs-tab[data-name="project-work"]')
  await expect(workTab).toHaveText("事项")
  await workTab.click()
  await expect(page.getByTestId("project-work")).toBeVisible()
  await expect(page.getByTestId("project-work-navigation")).toHaveCount(0)
  const link = page.locator('.n-tabs-tab[data-name="project-research"]')
  await expect(link).toHaveText("科研自动化")
  const scopedList = page.waitForResponse((response) => {
    const url = new URL(response.url())
    return url.pathname === "/api/research-tasks" && Boolean(url.searchParams.get("project_id"))
  })
  await link.click()
  expect((await scopedList).ok()).toBeTruthy()
  await expect(page.getByRole("heading", { name: "科研自动化", exact: true })).toBeVisible()
  await expect(page).toHaveURL(`${projectBase}/research`)
  await expect(link).toHaveClass(/n-tabs-tab--active/)
  await expect(workTab).not.toHaveClass(/n-tabs-tab--active/)
  await page.getByRole("button", { name: "新建科研任务" }).first().click()
  const projectSelect = page.getByRole("dialog").locator(".n-base-selection--disabled").first()
  await expect(projectSelect).toContainText(projectName)
  await expect(projectSelect).not.toContainText("Dev R&D Company")
  await page.keyboard.press("Escape")
  await expect(page.getByRole("dialog")).toBeHidden()
  await workTab.click()
  await expect(workTab).toHaveClass(/n-tabs-tab--active/)
  await expect(page).toHaveURL(`${projectBase}/work`)
})

test("project research can be searched by goal and state and returns to the same project", async ({ page }) => {
  const { project } = await loadFixtures()
  const path = `/projects/${project.uid}/research`
  const key = randomUUID().slice(0, 8)
  const title = `研究资料复核 ${key}`
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto(path)
  for (const name of ["project-work", "project-research"]) {
    const tab = page.locator(`.n-tabs-tab[data-name="${name}"] .n-tabs-tab__label`)
    await expect(tab).toBeVisible()
    await expect(tab).toBeInViewport({ ratio: 0.99 })
  }
  await page.getByRole("button", { name: "新建科研任务", exact: true }).first().click()
  const dialog = page.getByRole("dialog")
  await dialog.getByTestId("research-task-title").locator("input").fill(title)
  await dialog.getByTestId("research-task-goal").locator("textarea").fill(`复核清单 ${key}`)
  await dialog.getByTestId("research-task-success-criteria").locator("textarea").fill("每条记录都有来源。")
  await dialog.getByRole("button", { name: "预览任务" }).click()
  await dialog.getByRole("button", { name: "确认并创建" }).click()
  await expect(page.getByRole("heading", { name: title })).toBeVisible()
  for (const [label, id] of [["执行记录", "execution"], ["结果与证据", "results"], ["任务设置", "settings"]]) {
    await page.locator(".task-jumps").getByRole("button", { name: label }).click()
    await expect(page.locator(`#research-${id}`)).toBeFocused()
  }
  await page.getByRole("button", { name: "返回科研自动化" }).click()
  await expect(page).toHaveURL(path)
  const search = page.getByPlaceholder("搜索任务名称或研究目标")
  const row = page.getByTestId("research-task-row").filter({ hasText: title })
  for (const term of [title, `复核清单 ${key}`, `复核% ${key}`]) {
    const loaded = page.waitForResponse((res) => {
      const url = new URL(res.url())
      return url.pathname === "/api/research-tasks" && url.searchParams.get("q") === term && url.searchParams.get("project_id") === project.id
    })
    await search.fill(term)
    await search.press("Enter")
    expect((await loaded).ok()).toBeTruthy()
    if (term.includes("%"))
      await expect(page.getByText("没有符合条件的科研任务")).toBeVisible()
    else
      await expect(row).toBeVisible()
  }
  await page.getByRole("search").getByRole("button", { name: "清除筛选" }).click()
  await expect(row).toBeVisible()
  await page.getByTestId("research-status-filter").click()
  await page.locator(".n-base-select-option").filter({ hasText: "已暂停" }).click()
  await expect(row).toHaveCount(0)
  await page.getByTestId("research-status-filter").click()
  await page.locator(".n-base-select-option").filter({ hasText: "草稿" }).click()
  await expect(row).toBeVisible()
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
})

test("home links a pending research review to its task and labels the project", async ({ page }) => {
  const taskId = "a182eb65-e9e7-4a1c-9d3c-66d513994d67"
  await page.route("**/api/my-work?*view=home*", route => route.fulfill({ json: {
    todos: [{ id: taskId, title: "复核成像结果", project: "细胞成像项目", kind: "research", status: "review_required", href: `/research/tasks/${taskId}` }],
    total: 1,
    meetings: [],
  } }))
  await page.goto("/home")
  const panel = page.getByTestId("home-attention-panel")
  const review = panel.locator(".workbench-task").filter({ hasText: "复核成像结果" })
  await expect(review).toContainText("细胞成像项目")
  await expect(review).toHaveAttribute("href", `/research/tasks/${taskId}`)
  await expect(panel.getByRole("link", { name: /查看全部/ })).toHaveAttribute("href", "/my-work?view=todos&scope=mine&period=all")
  await panel.getByRole("button", { name: "待审核" }).click()
  await expect(panel.getByRole("link", { name: /查看全部/ })).toHaveAttribute("href", /focus=review/)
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
  expect(names.slice(0, 10)).toEqual([
    "project-overview",
    "project-protocols",
    "project-documents",
    "project-work",
    "project-research",
    "project-literature",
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
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  await page.goto("/home")
  const header = page.getByTestId("app-shell-header")
  const create = page.getByTestId("global-create-trigger")
  const account = page.getByTestId("account-menu")
  for (const width of [1440, 1329, 390, 320]) {
    await page.setViewportSize({ width, height: 900 })
    await expect(create).toBeInViewport({ ratio: 1 })
    await expect(account).toBeInViewport({ ratio: 1 })
    const controls = width > 800 ? page.getByTestId("workspace-sidebar") : header
    await expect(controls).toBeVisible()
    await expect(page.getByTestId("account-menu")).toHaveCount(1)
    await expect(page.getByRole("button", { name: "登录", exact: true })).toHaveCount(0)
    expect(await controls.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBeTruthy()
    if (width >= 1280) {
      const nav = page.getByTestId("workspace-navigation")
      await expect(nav.getByRole("link").locator("span:first-of-type")).toHaveText(["首页", "工作", "项目", "协议", "文档"])
      const more = page.getByTestId("workspace-more")
      const moreBox = (await more.boundingBox())!
      const createBox = (await create.boundingBox())!
      expect(createBox.y + createBox.height).toBeLessThan(moreBox.y)
      expect(createBox.x + createBox.width).toBeLessThanOrEqual((await controls.boundingBox())!.width)
      await more.click()
      const menu = page.getByTestId("workspace-more-panel")
      await expect(menu.getByText("组织日志", { exact: true })).toBeVisible()
      await expect(menu.getByText(/科研任务|科研自动化/)).toHaveCount(0)
      await more.click()
    }
    else {
      await page.getByTestId("workspace-menu-trigger").click()
      await page.getByTestId("workspace-more").click()
      await expect(page.getByTestId("workspace-more-panel").getByRole("link", { name: "日志", exact: true })).toBeVisible()
      await expect(page.getByRole("link", { name: /科研任务|科研自动化/ })).toHaveCount(0)
      await page.getByTestId("collapse-sidebar").click()
    }
    const aira = controls.getByTestId("header-aira")
    await expect(aira).toBeInViewport({ ratio: 1 })
    await aira.click()
    const panel = page.getByTestId("home-aira-panel")
    await expect(panel.getByTestId("open-aira-history")).toHaveAttribute("href", /\/chat/)
    await page.keyboard.press("Escape")
    await create.click()
    await expect(page.getByText("新建协议", { exact: true }).last()).toBeVisible()
    await create.click()
    await page.goto("/home")
    await (width > 800 ? page.getByTestId("workspace-sidebar") : header).screenshot({ path: testInfo.outputPath(`navigation-${width}.png`) })
  }
  // The final navigation can still have an instance request in the AI fixture.
  await page.unrouteAll({ behavior: "wait" })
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
  await mockAIEnabled(page, () => true, { 1: "test-model" })
  await page.goto("/chat")
  await page.getByRole("button", { name: "添加上下文或附件" }).click()
  await page.locator(".n-dropdown-menu:visible").getByText("Protocols", { exact: true }).click()
  const picker = page.locator(".n-modal .n-cascader")
  await picker.click()
  await page.locator(".n-cascader-menu:visible").getByText("Quickstart Protocol Testing", { exact: true }).click()
  await expect(picker).toContainText("Quickstart Protocol Testing")
  await expect(picker).not.toContainText("Dev R&D Company")
})
