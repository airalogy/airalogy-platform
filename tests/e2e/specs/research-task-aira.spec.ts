import { expect, test } from "@playwright/test"
import { changeHeaderLanguage, loadFixtures, mockAIEnabled, selectVisibleOption } from "./fixtures"

function useChinese(page: import("@playwright/test").Page) {
  return page.addInitScript(() => {
    window.localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null }))
  })
}

test("Aira turns a research question into an editable Task draft without creating it", async ({ page }) => {
  await useChinese(page)
  await mockAIEnabled(page, () => true, { 1: "e2e-model" })
  const fixtures = await loadFixtures()
  let draftRequests = 0
  await page.route("**/api/research-tasks/draft-with-aira", async (route) => {
    draftRequests += 1
    const request = route.request().postDataJSON() as {
      project_id: string
      research_question: string
      locale: string
      additional_constraints: string
      autonomy_level: string
    }
    expect(request.research_question).toBe("哪些条件能提高候选化合物的细胞响应？")
    expect(request.additional_constraints).toBe("不超过已批准的安全阈值。")
    expect(request.locale).toBe("zh-CN")
    expect(request.autonomy_level).toBe("assisted")
    expect(request.project_id).toBe(fixtures.project.id)
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        draft: {
          project_id: request.project_id,
          title: "评估候选化合物的细胞响应",
          goal: "确定在安全边界内是否存在可重现的细胞响应。",
          success_criteria: ["报告预先定义的效应量和不确定性"],
          stop_conditions: ["达到已批准的安全阈值"],
          autonomy_level: "assisted",
          protocol_ids: [],
          tool_keys: [],
          knowledge_ids: [],
          resource_type_ids: [],
          service_offering_ids: [],
          compute_environment_ids: [],
          ai_model: "e2e-model",
        },
        rationale: "该草稿把问题限定为可观察且可审核的目标。",
        assumptions: ["样本和对照可用"],
        warnings: ["执行前需确认安全阈值"],
        model: "e2e-model",
        boundary: "Editable draft only.",
      }),
    })
  })

  await page.goto("/research/tasks")
  await page.getByRole("button", { name: "用 Aira 起草", exact: true }).first().click()
  await expect(page.getByTestId("research-task-aira-question").locator("textarea")).toBeFocused()
  expect(draftRequests).toBe(0)
  // Archive round-trip coverage creates other Projects. Select the intended
  // context explicitly instead of assuming the account has exactly one.
  await page.getByRole("dialog").locator(".n-select").first().click()
  await selectVisibleOption(page, "Quickstart Protocol Testing")

  const aira = page.getByTestId("research-task-aira")
  await expect(aira).toBeVisible()
  await aira.getByTestId("research-task-aira-question").locator("textarea").fill(
    "哪些条件能提高候选化合物的细胞响应？",
  )
  await aira.getByTestId("research-task-aira-constraints").locator("textarea").fill(
    "不超过已批准的安全阈值。",
  )
  await aira.getByTestId("research-task-aira-generate").click()

  await expect(page.getByTestId("research-task-title").locator("input")).toHaveValue(
    "评估候选化合物的细胞响应",
  )
  await expect(page.getByTestId("research-task-goal").locator("textarea")).toHaveValue(
    "确定在安全边界内是否存在可重现的细胞响应。",
  )
  await expect(page.getByTestId("research-task-success-criteria").locator("textarea")).toHaveValue(
    "报告预先定义的效应量和不确定性",
  )
  await expect(page.getByTestId("research-task-stop-conditions").locator("textarea")).toHaveValue(
    "达到已批准的安全阈值",
  )
  await expect(page.getByTestId("research-task-aira-guidance")).toContainText(
    "该草稿把问题限定为可观察且可审核的目标。",
  )
  expect(draftRequests).toBe(1)
  await expect(page).toHaveURL(/\/research\/tasks$/)
})

test("Chinese drafting handles timeouts without retrying or losing manual edits", async ({ page }) => {
  await useChinese(page)
  await mockAIEnabled(page, () => true)
  const { lab, project } = await loadFixtures()
  let requests = 0
  await page.route("**/api/research-tasks/draft-with-aira", async (route) => {
    requests++
    await route.fulfill({ status: requests === 1 ? 504 : 403, json: { detail: "Internal provider error" } })
  })
  await page.goto(`/labs/${lab.uid}/projects/${project.uid}/research`)
  await page.getByRole("button", { name: "用 Aira 起草", exact: true }).first().click()
  const title = page.getByTestId("research-task-title").locator("input")
  const question = page.getByTestId("research-task-aira-question").locator("textarea")
  const generate = page.getByTestId("research-task-aira-generate")
  const error = page.getByTestId("research-task-aira-error")
  await question.fill("预览表格")
  await title.fill("原有标题")
  await generate.click()
  await expect(error).toContainText("等待 Aira 回复超时")
  expect(requests).toBe(1)
  await expect(question).toHaveValue("预览表格")
  await expect(title).toHaveValue("原有标题")
  await generate.click()
  await expect(error).toContainText("检查项目权限")
  await expect(page.getByText("Internal provider error")).toHaveCount(0)
  await expect(title).toBeEditable()
  expect(requests).toBe(2)
})

test("task stages, events and environment follow the interface language and handle new codes", async ({ page }) => {
  await useChinese(page)
  await mockAIEnabled(page, () => true)
  const { lab, project } = await loadFixtures()
  await page.goto(`/labs/${lab.uid}/projects/${project.uid}/research`)
  await page.getByRole("button", { name: "新建科研任务", exact: true }).first().click()
  await page.getByTestId("research-task-title").locator("input").fill("界面语言检查")
  await page.getByTestId("research-task-goal").locator("textarea").fill("检查研究环境")
  await page.getByTestId("research-task-success-criteria").locator("textarea").fill("切换语言后保留任务内容")
  await page.getByRole("button", { name: "预览任务", exact: true }).click()
  const preview = page.getByTestId("research-task-preview")
  await expect(preview).toContainText("切换语言后保留任务内容")
  await expect(preview).not.toContainText("human:structured-work")
  await page.getByRole("button", { name: "确认并创建", exact: true }).click()
  const stage = page.getByTestId("research-aira-stage")
  const environment = page.getByTestId("research-environment-details")
  await expect(stage).toHaveText("等待制定研究策略")
  await environment.locator("summary").click()
  await expect(environment).toContainText("结构化人工任务")
  await expect(environment).not.toContainText("human:structured-work")
  await changeHeaderLanguage(page, "English")
  await expect(stage).toHaveText("Awaiting research strategy")
  await expect(environment.locator("summary")).toHaveText("Research Environment")
  const taskId = new URL(page.url()).pathname.split("/").at(-1)
  await page.route(`**/api/research-tasks/${taskId}`, async (route) => {
    const response = await route.fetch()
    const data = await response.json()
    data.latest_run.aira_state.path_status = "future_stage"
    data.events = [{ ...data.events[0], kind: "work_item.submitted" }, { ...data.events[0], id: "extra", kind: "future.event" }]
    await route.fulfill({ response, json: data })
  })
  await page.reload()
  await expect(stage).toHaveText("阶段暂不可用")
  await page.getByText("时间线", { exact: true }).first().click()
  await expect(page.getByText("已提交审核", { exact: true })).toBeVisible()
  await expect(page.getByText("其他活动", { exact: true })).toBeVisible()
})

test("AI-disabled instances keep manual Research Task creation available", async ({ page }) => {
  await useChinese(page)
  await page.route(/\/api\/instance(?:\?.*)?$/, async (route) => {
    const response = await route.fetch()
    const status = await response.json()
    await route.fulfill({
      response,
      json: {
        ...status,
        ai_enabled: false,
        enabled_chat_models: [],
      },
    })
  })

  await page.goto("/research/tasks")
  await page.getByRole("button", { name: "新建科研任务", exact: true }).first().click()

  await expect(page.getByTestId("research-task-aira")).toHaveCount(0)
  await expect(page.getByTestId("research-task-title")).toBeVisible()
  await expect(page.getByText("当前未启用 Aira", { exact: false })).toBeVisible()
  await page.getByRole("dialog").locator(".n-select").first().click()
  await selectVisibleOption(page, "Quickstart Protocol Testing")
  await expect(page.getByRole("dialog")).toContainText("Quickstart Protocol Testing")
})

test("real Aira draft stays editable until the explicit create step", async ({ page, baseURL }) => {
  test.skip(process.env.E2E_REAL_AIRA_DRAFT !== "1", "Requires an isolated local instance and an explicitly enabled model")
  test.setTimeout(150_000)
  expect(new URL(baseURL!).hostname).toBe("127.0.0.1")
  expect(new URL(process.env.E2E_API_URL || "http://127.0.0.1:4100").hostname).toBe("127.0.0.1")
  await useChinese(page)
  const { project, lab } = await loadFixtures()
  const writes: string[] = []
  page.on("request", (request) => {
    if (request.method() === "POST" && request.url().includes("/api/research-tasks"))
      writes.push(new URL(request.url()).pathname)
  })
  await page.goto(`/labs/${lab.uid}/projects/${project.uid}/research`)
  await page.getByRole("button", { name: "用 Aira 起草", exact: true }).first().click()
  const question = page.getByTestId("research-task-aira-question").locator("textarea")
  await expect(question).toBeFocused()
  await question.fill("核对两张模拟天文观测表的日期格式，列出缺失、重复或格式不一致的行，提交一页核对报告。")
  await page.getByTestId("research-task-aira-constraints").locator("textarea").fill("仅设计人工核对任务，无需调用工具、运行代码或预约资源。")
  expect(writes).toEqual([])
  const response = page.waitForResponse("**/api/research-tasks/draft-with-aira", { timeout: 100_000 })
  await page.getByTestId("research-task-aira-generate").click()
  const draftResponse = await response
  expect(draftResponse.status()).toBe(200)
  const { draft, rationale, model, assumptions, warnings } = await draftResponse.json()
  expect(draft.project_id).toBe(project.id)
  expect(model).toBeTruthy()
  expect(draft.ai_model).toBe(model)
  if (process.env.E2E_EXPECT_AIRA_MODEL)
    expect(model).toBe(process.env.E2E_EXPECT_AIRA_MODEL)
  expect(draft.success_criteria.length).toBeGreaterThan(0)
  for (const text of [draft.title, draft.goal, ...draft.success_criteria, ...draft.stop_conditions, rationale, ...assumptions, ...warnings])
    expect(text).toMatch(/\p{Script=Han}/u)
  const title = page.getByTestId("research-task-title").locator("input")
  await expect(title).toHaveValue(draft.title)
  await expect(page.getByTestId("research-task-aira-guidance")).toContainText(model)
  const edited = `核对示例 · ${draft.title}`
  await title.fill(edited)
  await page.getByRole("button", { name: "预览任务", exact: true }).click()
  const confirm = page.getByRole("button", { name: "确认并创建", exact: true })
  await expect(confirm).toBeVisible()
  const preview = page.getByTestId("research-task-preview")
  await expect(preview).toContainText(edited)
  await expect(preview).toContainText(draft.goal)
  await expect(preview).toContainText(draft.success_criteria[0])
  await expect(preview).not.toContainText("human:structured-work")
  expect(writes).toEqual(["/api/research-tasks/draft-with-aira", "/api/research-tasks/preview"])
  const creation = page.waitForResponse(r => r.request().method() === "POST" && r.url().endsWith("/api/research-tasks"))
  await confirm.click()
  const created = await (await creation).json()
  expect(created.title).toBe(edited)
  expect(created.status).toBe("draft")
  await expect(page.getByTestId("research-current-status")).toBeVisible()
  await page.reload()
  await expect(page.getByText(edited, { exact: true }).first()).toBeVisible()
  await expect(page.getByTestId("research-current-status")).toContainText("等待制定研究策略")
  await expect(page.getByTestId("research-environment-details").locator("summary")).toHaveText("研究环境")
  expect(writes.slice(2)).toEqual(["/api/research-tasks"])
})
