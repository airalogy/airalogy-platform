import assert from "node:assert/strict"
import { copyFile, mkdir, mkdtemp, readFile, rm } from "node:fs/promises"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { chromium, expect } from "@playwright/test"

const web = new URL(process.env.DEMO_WEB_URL || "http://127.0.0.1:3100")
const project = process.env.DEMO_PROJECT_UID || ""
const run = process.env.DEMO_ANALYSIS_ID || ""
const task = process.env.DEMO_TASK_ID || ""
assert.ok(["localhost", "127.0.0.1", "[::1]"].includes(web.hostname), "Use the local teaching instance")
assert.match(project, /^c17_[a-z0-9]+$/, "Use the C-17 project created by the weekly review exercise")
for (const id of [run, task])
  assert.match(id, /^[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}$/i, "Copy the analysis and task IDs from the teaching project URLs")

const root = new URL("../../", import.meta.url)
const out = new URL("docs/public/manual/drug-discovery/", root)

async function captureDrugDiscovery() {
  const labels = JSON.parse(await readFile(new URL("packages/shared/src/locales/langs/zh-cn.json", root), "utf8")).page.research
  const staging = await mkdtemp(join(tmpdir(), "c17-manual-"))
  const browser = await chromium.launch()
  try {
    const page = await browser.newPage({ baseURL: web.origin, locale: "zh-CN", viewport: { width: 1740, height: 920 }, deviceScaleFactor: 1.5 })
    await page.addInitScript(() => localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })))
    await page.goto("/login")
    await page.getByTestId("login-email").locator("input").fill("dev.owner@airalogy.dev")
    await page.getByTestId("login-password").locator("input").fill("AiralogyDev123!")
    await page.getByTestId("login-submit").click()
    await expect(page).not.toHaveURL(/\/login/)

    const capture = async (name, element) => {
      await element.scrollIntoViewIfNeeded()
      await page.evaluate(() => document.fonts.ready)
      await element.screenshot({ path: join(staging, name), animations: "disabled" })
    }
    await page.goto(`/orgs/dev_lab/projects/${project}/analysis?scope=project&runId=${run}`)
    const tables = page.getByTestId("project-local-result")
    await expect(tables).toHaveCount(2)
    const atp = tables.filter({ hasText: "ATP 相对发光" })
    const imaging = tables.filter({ hasText: "同面积成像细胞核数" })
    for (const [section, group, mean] of [[atp, "B01", "68"], [atp, "B02", "71"], [imaging, "C-17", "480"], [imaging, "vehicle", "500"]]) {
      const row = section.getByRole("row").filter({ hasText: group })
      await expect(row.getByRole("cell").nth(5)).toHaveText(mean)
    }
    await capture("atp.png", atp)
    await capture("imaging.png", imaging)

    await page.setViewportSize({ width: 1190, height: 820 })
    await page.goto(`/research/tasks/${task}`)
    const hero = page.locator(".research-detail__hero")
    await expect(hero).toContainText("C-17 初筛：ATP 下降是否伴随细胞数减少？")
    await expect(hero).toContainText("药理学实验室 / C-17 细胞活力初筛")
    await capture("task.png", hero)
    const assets = page.locator(".research-assets-panel")
    await assets.locator(".n-tabs-tab").filter({ hasText: labels.evidence }).click()
    const evidence = assets.locator("article").filter({ hasText: "两批 ATP 相对发光均值" })
    await expect(evidence).toContainText(labels.evidenceQuality.validated)
    await capture("evidence.png", evidence)
    await assets.locator(".n-tabs-tab").filter({ hasText: labels.knowledgeCandidates }).click()
    const decision = assets.locator("article").filter({ hasText: "C-17 阶段决定：先独立重复成像" })
    await expect(decision).toContainText("96%")
    await capture("decision.png", decision)

    await mkdir(out, { recursive: true })
    for (const file of ["atp.png", "imaging.png", "task.png", "evidence.png", "decision.png"])
      await copyFile(join(staging, file), new URL(file, out))
  }
  finally {
    await browser.close()
    await rm(staging, { recursive: true, force: true })
  }
}

captureDrugDiscovery().catch((error) => {
  console.error(error)
  process.exitCode = 1
})
