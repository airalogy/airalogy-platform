import { expect, test } from "@playwright/test"
import { loadFixtures } from "./fixtures"

test("project ID is visible, generated from the name and checked before creation", async ({ page }, testInfo) => {
  const fixtures = await loadFixtures()
  const single = ["single_lab", "single_organization"].includes(process.env.E2E_DEPLOYMENT_MODE ?? "")
  await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
  await page.setViewportSize({ width: 848, height: 985 })
  await page.goto(single ? "/projects/my" : `/labs/${fixtures.lab.uid}/projects`)
  await page.getByRole("button", { name: /^(新建项目|创建项目)$/ }).first().click()

  const dialog = page.getByRole("dialog")
  const name = dialog.getByRole("textbox", { name: /项目名称/ })
  const id = dialog.getByRole("textbox", { name: /项目 ID/ })
  const advanced = dialog.getByText("父项目与场景套件", { exact: true })
  const submit = dialog.getByRole("button", { name: "创建项目", exact: true })
  await expect(id).toBeInViewport()
  await expect(id).toHaveAttribute("aria-required", "true")
  await expect(dialog.getByText("父项目", { exact: true })).toBeHidden()
  if (single)
    await expect(dialog.getByRole("radio", { name: "仅项目成员可见" })).toBeChecked()

  await name.fill("细胞成像")
  await expect(id).toHaveValue(/^[a-z][a-z0-9_]{2,39}$/)
  await expect(dialog.locator("code")).toContainText(`/projects/${await id.inputValue()}/overview`)
  await dialog.screenshot({ path: testInfo.outputPath("desktop.png"), animations: "disabled" })

  await page.setViewportSize({ width: 390, height: 667 })
  await expect(id).toBeInViewport()
  await expect(submit).toBeInViewport({ ratio: 1 })
  await page.screenshot({ path: testInfo.outputPath("mobile.png"), animations: "disabled" })
  await advanced.click()
  await expect(dialog.getByText("父项目", { exact: true })).toBeVisible()
  await expect(submit).toBeInViewport({ ratio: 1 })
  expect(await dialog.evaluate(el => el.scrollWidth <= el.clientWidth + 1)).toBe(true)
  await advanced.click()

  await id.fill(fixtures.project.uid)
  await dialog.getByRole("button", { name: "检查", exact: true }).click()
  await expect(dialog.getByText("已有项目使用这个 ID，请换一个。")).toBeVisible()
  await submit.click()
  await expect(dialog.getByText("已有项目使用这个 ID，请换一个。")).toBeVisible()

  const customId = `imaging_${Date.now()}`
  await id.fill(customId)
  await name.fill("细胞成像记录")
  await expect(id).toHaveValue(customId)
  await dialog.getByRole("button", { name: "检查", exact: true }).click()
  await expect(page.getByText("项目 ID 可用。", { exact: true })).toBeVisible()
  await submit.click()
  await expect(page).toHaveURL(new RegExp(`/projects/${customId}/overview$`))
})

test("creating a subproject shows the fixed parent alongside the required ID", async ({ page }) => {
  const { lab, project } = await loadFixtures()
  await page.goto(`/orgs/${lab.uid}/projects/${project.uid}/settings`)
  await page.getByRole("button", { name: "Create subproject", exact: true }).click()
  const dialog = page.getByRole("dialog")
  await expect(dialog.getByRole("textbox", { name: /Project ID/ })).toBeInViewport()
  await expect(dialog.getByText("Parent project", { exact: true })).toBeVisible()
  await expect(dialog.getByText("This new project will be created under the current project.")).toBeVisible()
  await expect(dialog.getByRole("checkbox", { name: /Copy.*members/i })).toBeChecked()
})
