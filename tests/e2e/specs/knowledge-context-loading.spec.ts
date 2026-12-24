import { expect, test } from "@playwright/test"

const project = "/labs/dev_lab/projects/quickstart"

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  await page.goto(`${project}/overview`)
  await expect(page.getByTestId("research-activity")).toBeVisible()
})

test("project knowledge never paints a personal title or opens personal actions while context is pending", async ({ page }, testInfo) => {
  let release!: () => void
  const gate = new Promise<void>((resolve) => {
    release = resolve
  })
  const requests: string[] = []
  page.on("request", (request) => {
    if (new URL(request.url()).pathname.startsWith("/api/knowledge/"))
      requests.push(request.url())
  })
  await page.route("**/api/projects/by_uid?*", async (route) => {
    const response = await route.fetch()
    await gate
    await route.fulfill({ response })
  })
  await page.evaluate(() => {
    const state = window as typeof window & { knowledgeTitles?: string[] }
    state.knowledgeTitles = []
    new MutationObserver(() => {
      const title = document.querySelector(".knowledge-page h1")?.textContent?.trim()
      if (title && state.knowledgeTitles?.at(-1) !== title)
        state.knowledgeTitles?.push(title)
    }).observe(document.body, { subtree: true, childList: true, characterData: true })
  })
  try {
    await page.locator(".n-tabs-tab").filter({ hasText: /^知识$/ }).click()
    const knowledge = page.locator(".knowledge-page")
    await expect(knowledge.getByRole("heading", { level: 1 })).toHaveText("项目知识")
    await expect(knowledge).not.toContainText("我的知识")
    await expect(knowledge.locator("header").getByRole("button", { name: "新建知识条目", exact: true })).toBeDisabled()
    await expect(knowledge.getByRole("button", { name: "导入文献", exact: true })).toHaveCount(0)
    expect(requests).toEqual([])
    await page.screenshot({ path: testInfo.outputPath("knowledge-context-loading.png"), fullPage: true })
    release()
    await expect(knowledge.locator("header").getByRole("button", { name: "新建知识条目", exact: true })).toBeEnabled()
    await expect(knowledge.locator(".n-spin-body")).toHaveCount(0)
    if (!process.env.E2E_DEPLOYMENT_MODE?.startsWith("single"))
      await expect(knowledge.locator(".knowledge-scope-label")).toHaveText("Dev Demo Lab / Quickstart Protocol Testing")
    expect(requests.length).toBeGreaterThan(0)
    expect(requests.every(url => new URL(url).searchParams.get("scope_type") === "project")).toBeTruthy()
    const titles = await page.evaluate(() => (window as typeof window & { knowledgeTitles: string[] }).knowledgeTitles)
    expect(titles.length).toBeGreaterThan(0)
    expect(titles.every(title => title === "项目知识")).toBeTruthy()
    await page.screenshot({ path: testInfo.outputPath("knowledge-desktop.png"), fullPage: true })
    await page.setViewportSize({ width: 390, height: 900 })
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBeTruthy()
    await page.screenshot({ path: testInfo.outputPath("knowledge-mobile.png"), fullPage: true })
  }
  finally { release() }
})

test("a failed project context can be retried without requesting or creating personal knowledge", async ({ page }) => {
  let fail = true
  const scopes: string[] = []
  page.on("request", (request) => {
    const url = new URL(request.url())
    if (url.pathname.startsWith("/api/knowledge/"))
      scopes.push(url.searchParams.get("scope_type") || "")
  })
  await page.route("**/api/projects/by_uid?*", route => fail
    ? route.fulfill({ status: 404, contentType: "application/json", body: JSON.stringify({ detail: "Synthetic context failure" }) })
    : route.continue())
  await page.locator(".n-tabs-tab").filter({ hasText: /^知识$/ }).click()
  const knowledge = page.locator(".knowledge-page")
  await expect(knowledge).toContainText("知识加载失败")
  await expect(knowledge.getByRole("heading", { level: 1 })).toHaveText("项目知识")
  await expect(knowledge.locator("header").getByRole("button", { name: "新建知识条目", exact: true })).toBeDisabled()
  expect(scopes).toEqual([])
  fail = false
  await knowledge.getByRole("button", { name: "重试", exact: true }).click()
  await expect(knowledge.locator("header").getByRole("button", { name: "新建知识条目", exact: true })).toBeEnabled()
  await expect(knowledge.locator(".n-spin-body")).toHaveCount(0)
  expect(scopes.length).toBeGreaterThan(0)
  expect(scopes.every(scope => scope === "project")).toBeTruthy()
})

test("a project paper can become a knowledge item and be reopened from its source link", async ({ page }) => {
  const title = `合成文献 · ${crypto.randomUUID()}`
  const note = `阅读笔记 · ${title}`
  const overview = new URL(page.url())
  const base = overview.pathname.replace(/\/overview$/, "")
  await page.goto(`${base}/knowledge?view=papers#library`)
  await expect(page).toHaveURL(`${base}/literature#library`)
  const header = page.locator(".knowledge-page header")
  await expect(header.getByRole("heading")).toHaveText("项目文献库")
  await header.getByRole("button", { name: "导入文献" }).click()
  const dialog = page.locator(".knowledge-modal")
  await dialog.locator(".n-select").first().click()
  await page.getByText("手工元数据", { exact: true }).click()
  await dialog.getByPlaceholder("输入正式发表标题").fill(title)
  await dialog.getByRole("button", { name: "预览导入" }).click()
  await dialog.getByRole("button", { name: "确认导入" }).click()

  const drawer = page.locator(".n-drawer")
  await expect(drawer.getByRole("heading", { name: title })).toBeVisible()
  const paperId = new URL(page.url()).searchParams.get("paper")
  expect(paperId).toBeTruthy()
  await drawer.getByRole("button", { name: "从论文创建知识条目" }).click()
  await page.locator(".knowledge-editor-modal").getByTestId("knowledge-title").locator("input").fill(note)
  await page.locator(".knowledge-editor-modal").getByTestId("knowledge-body").locator("textarea").fill("这条合成笔记用于验证文献来源。")
  await page.locator(".knowledge-editor-modal").getByTestId("knowledge-create-confirm").click()
  await expect(page).toHaveURL(`${base}/knowledge`)
  const item = page.getByRole("article").filter({ has: page.getByRole("heading", { name: note }) })
  await item.getByRole("link", { name: "查看来源文献" }).click()
  await expect(drawer.getByRole("heading", { name: title })).toBeVisible()
  expect(new URL(page.url()).searchParams.get("paper")).toBe(paperId)
  await page.reload()
  await expect(drawer.getByRole("heading", { name: title })).toBeVisible()
  await page.goBack()
  await expect(item).toBeVisible()
})

test("a source link does not display a paper from a different project", async ({ page }) => {
  const paper = "018f0000-0000-7000-8000-000000000101"
  await page.route(`**/api/knowledge/papers/${paper}`, route => route.fulfill({ json: {
    id: paper,
    scope_type: "project",
    project_id: "018f0000-0000-7000-8000-000000000102",
    paper: { title: "Other project's paper", authors: [] },
    tags: [],
  } }))
  await page.goto(`${project}/literature?paper=${paper}`)
  const drawer = page.locator(".n-drawer")
  await expect(drawer).toContainText("这篇文献暂时无法打开")
  await expect(drawer).not.toContainText("Other project's paper")
  await expect(drawer.getByRole("button", { name: "从论文创建知识条目" })).toHaveCount(0)
})
