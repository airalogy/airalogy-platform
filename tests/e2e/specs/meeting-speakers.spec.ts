import { Buffer } from "node:buffer"
import { readFile } from "node:fs/promises"
import { type APIRequestContext, expect, type Page, test } from "@playwright/test"

test.use({ storageState: { cookies: [], origins: [] } })

// Four seconds of 8-bit mono silence, long enough to seek into the second cue.
function recording() {
  const samples = 32000
  const wav = Buffer.alloc(44 + samples, 128)
  wav.write("RIFF", 0)
  wav.writeUInt32LE(36 + samples, 4)
  wav.write("WAVEfmt ", 8)
  wav.writeUInt32LE(16, 16)
  wav.writeUInt16LE(1, 20)
  wav.writeUInt16LE(1, 22)
  wav.writeUInt32LE(8000, 24)
  wav.writeUInt32LE(8000, 28)
  wav.writeUInt16LE(1, 32)
  wav.writeUInt16LE(8, 34)
  wav.write("data", 36)
  wav.writeUInt32LE(samples, 40)
  return wav
}

for (const width of [1440, 390]) {
  test.describe(`speaker attribution at ${width}px`, () => {
    test.use({ viewport: { width, height: 850 }, hasTouch: width === 390 })
    test("review suggestions, save links and inspect a transcript", async ({ page, request }) => {
      await verifyTranscript(page, request, width)
    })
  })
}

async function verifyTranscript(page: Page, request: APIRequestContext, width: number) {
  const email = process.env.E2E_OWNER_EMAIL || "dev.owner@airalogy.dev"
  const password = process.env.E2E_OWNER_PASSWORD || "AiralogyDev123!"
  const login = await request.post("/api/signin_by_email", { data: { email, password } })
  expect(login.ok()).toBeTruthy()
  const { token } = await login.json()
  const headers = { "Auth-Token": token }
  const organizations = await request.get("/api/meeting-workspace/organizations", { headers })
  expect(organizations.ok()).toBeTruthy()
  const available: { id: string }[] = await organizations.json()
  expect(available.length).toBeGreaterThan(0)
  const [{ id: lab }] = available
  const options = await (
    await request.get(`/api/meeting-workspace/organizations/${lab}/options`, { headers })
  ).json()
  const speaker
    = options.people.find((p: { username: string }) => p.username === "dev_owner")
    || options.people[0]

  await page.addInitScript(() =>
    localStorage.setItem("lang", JSON.stringify({ data: "zh-CN", expire: null })),
  )
  await page.goto("/login")
  await page.getByTestId("login-email").locator("input").fill(email)
  await page.getByTestId("login-password").locator("input").fill(password)
  await page.getByTestId("login-submit").click()
  await expect(page).not.toHaveURL(/\/login/)

  await page.goto("/my-work?room=new")
  const title = `Minutes ${width} ${Date.now()}`
  await expect(page.getByLabel("会议主题")).toBeVisible()
  const organization = page.getByRole("combobox", { name: "所属组织", exact: true })
  if (available.length === 1)
    await expect(organization).toHaveCount(0)
  else
    await organization.selectOption(lab)
  await page.getByLabel("会议主题").fill(title)
  await page.getByText("文稿工具", { exact: true }).click()
  await expect(page.getByLabel("正文格式")).toHaveCount(0)
  const minutesSource = "## 本次决定\n\n- 第一项\n- 第二项\n\n| 工作 | 负责人 |\n| --- | --- |\n| 核对 | 主持人 |"
  const md = [minutesSource, "", "字段示例 {{var|example: int}}", "", "```text", "long_code_line".repeat(24), "```"].join("\n")
  await page.locator('input[type="file"][accept=".md,.aimd"]').setInputFiles({ name: "周会纪要.md", buffer: Buffer.from(md), mimeType: "text/markdown" })
  const aimd = md.replace("{{var|example: int}}", "`{{var|example: int}}`")
  const editor = page.getByTestId("organization-minutes-body")
  await expect(editor.locator(".ProseMirror")).toContainText("{{var|example: int}}")
  await editor.getByRole("button", { name: "源码", exact: true }).click()
  await expect(editor.locator(".monaco-editor")).toBeVisible()
  await editor.getByRole("button", { name: "可视化", exact: true }).click()
  await expect(editor.locator(".ProseMirror")).toContainText("本次决定")
  const savedRoom = page.waitForResponse(response =>
    response.request().method() === "PUT" && /\/meeting-workspace\/rooms\/[^/]+$/.test(new URL(response.url()).pathname),
  )
  await page.getByRole("button", { name: "保存", exact: true }).click()
  const saved = await savedRoom
  expect(saved.ok()).toBeTruthy()
  expect(await saved.json()).toMatchObject({ lab_id: lab, title, body_format: "aimd", body: aimd })
  await expect(page.getByRole("heading", { name: title })).toBeVisible()
  const exported = page.waitForEvent("download")
  await page.getByRole("button", { name: /\.aimd$/ }).click()
  const minutesFile = await exported
  expect(minutesFile.suggestedFilename()).toBe(`${title}.aimd`)
  expect(await readFile(await minutesFile.path(), "utf8")).toBe(aimd)
  const optionsUrl = `**/meeting-workspace/organizations/${lab}/options*`
  await page.route(optionsUrl, route => route.fulfill({ status: 422, json: { detail: "Invalid options" } }))
  await page.getByTestId("meeting-add-item").click()
  await page.getByTestId("item-visibility").selectOption("selected")
  const optionsError = page.getByRole("alert").filter({ hasText: "暂时无法加载可选项目和负责人" })
  await expect(optionsError).toBeVisible()
  await page.unroute(optionsUrl)
  const followupOptions = page.waitForResponse(r => r.url().includes(`/organizations/${lab}/options`))
  await optionsError.getByRole("button", { name: "重试" }).click()
  const response = await followupOptions
  expect(response.status()).toBe(200)
  expect(new URL(response.url()).searchParams.has("project_id")).toBeFalsy()
  await expect(optionsError).toHaveCount(0)
  await page.getByTestId("item-visibility").selectOption("personal")
  await page.getByLabel("事项标题").fill("核对测试纪要")
  await page.getByRole("button", { name: "保存事项", exact: true }).click()
  await expect(page.getByRole("link", { name: "核对测试纪要" })).toBeVisible()
  const minutes = page.locator(".room .aimd-renderer")
  await expect(minutes.getByRole("heading", { name: "本次决定", level: 2 })).toBeVisible()
  await expect(minutes.locator("ul")).toHaveCSS("list-style-type", "disc")
  await expect(minutes.locator("th").first()).toHaveCSS("border-top-width", "1px")
  const code = minutes.locator("pre")
  await expect(code).toBeVisible()
  expect(await code.evaluate(el => el.getBoundingClientRect().right)).toBeLessThanOrEqual(width)
  await page.getByRole("button", { name: "录音与逐字稿" }).click()
  const statement = "我周五复核清单。"
  const original = Buffer.from(`1\n00:00:00,000 --> 00:00:01,125\n${speaker.username}：原稿署名\n\n2\n00:00:02,000 --> 00:00:03,500\n访客：${statement}\n`)
  await page.locator("input[accept=\".srt,.vtt,.txt\"]").setInputFiles({
    name: "test.srt",
    mimeType: "text/plain",
    buffer: original,
  })
  await expect(page.getByText("按说话人关联账号", { exact: true })).toBeVisible()
  const review = page.getByRole("region", { name: "逐段校对" })
  const statements = review.getByRole("listitem")
  async function speakerFields(index: number) {
    const row = statements.nth(index)
    const toggle = row.getByRole("button", { name: "调整说话人" })
    if (await toggle.getAttribute("aria-expanded") === "false")
      await toggle.click()
    return row
  }
  const allUnique = page.getByRole("button", { name: "选中全部唯一匹配" })
  const firstSpeaker = page.getByRole("group", { name: "按说话人关联账号" }).getByRole("combobox").first()
  const linked = page.getByRole("button", { name: `${speaker.name}，已关联账号`, exact: true })
  await expect(review.getByRole("combobox")).toHaveCount(0)
  await expect(statements.first()).toContainText("00:00:00")
  await expect(statements.last()).toContainText("00:00:02")
  await expect(statements.first().getByRole("textbox", { name: "发言内容" })).toHaveValue("原稿署名")
  await expect(firstSpeaker.locator("optgroup")).toHaveCount(0)
  await expect(firstSpeaker.locator("option").nth(2)).toHaveText(`${speaker.name} @${speaker.username} · 姓名匹配`)
  await expect((await speakerFields(0)).getByLabel("关联账号").locator("option:checked")).toHaveText("不关联账号")
  if (width === 390) {
    await page.getByRole("button", { name: "跳过关联，保留逐字稿" }).click()
    await expect(linked).toHaveCount(0)
    await expect(page.getByText(speaker.username, { exact: true })).toBeVisible()
    await page.getByRole("button", { name: "校对逐字稿与说话人" }).click()
    await firstSpeaker.selectOption({ label: "不关联账号" })
    await expect(allUnique).toBeDisabled()
    await expect((await speakerFields(0)).getByLabel("关联账号").locator("option:checked")).toHaveText("不关联账号")
    await firstSpeaker.selectOption(speaker.id)
  }
  else {
    await allUnique.click()
    await page.getByRole("button", { name: "跳过关联，保留逐字稿" }).click()
    await expect(linked).toHaveCount(0)
    await page.getByRole("button", { name: "校对逐字稿与说话人" }).click()
    await expect((await speakerFields(0)).getByLabel("关联账号").locator("option:checked")).toHaveText("不关联账号")
    await allUnique.click()
    await page.route("**/rooms/*/transcript", route => route.fulfill({
      status: 409,
      json: { detail: "Transcript changed; review before saving" },
    }), { times: 1 })
    await page.getByRole("button", { name: "保存", exact: true }).click()
    await expect(page.getByRole("region", { name: "录音与逐字稿" }).getByRole("alert")).toContainText("逐字稿已有更新")
    await page.getByRole("button", { name: "取消", exact: true }).click()
    await expect(linked).toHaveCount(0)
    await page.getByRole("button", { name: "校对逐字稿与说话人" }).click()
    await expect((await speakerFields(0)).getByLabel("关联账号").locator("option:checked")).toHaveText("不关联账号")
    await allUnique.click()
  }
  await expect((await speakerFields(0)).getByLabel("关联账号")).toHaveValue(speaker.id)
  await expect((await speakerFields(1)).getByLabel("关联账号").locator("option:checked")).toHaveText("不关联账号")
  const second = await speakerFields(1)
  // The same label can refer to two people. Keep individual choices and the bulk view in sync.
  await second.getByLabel("原稿说话人").fill(speaker.username)
  await expect(firstSpeaker.locator("option:checked")).toHaveText("各段关联不同")
  await expect((await speakerFields(0)).getByLabel("关联账号")).toHaveValue(speaker.id)
  await second.getByLabel("原稿说话人").fill("访客")
  await expect(firstSpeaker).toHaveValue(speaker.id)
  await second.getByRole("button", { name: "调整说话人" }).click()
  await expect(second.getByRole("combobox")).toHaveCount(0)
  await expect(second.getByRole("textbox", { name: "发言内容" })).toBeEditable()
  await page.getByRole("button", { name: "保存", exact: true }).click()
  await expect(page.getByText(statement, { exact: true })).toBeVisible()
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1),
  ).toBeTruthy()
  await page.reload()
  await page.getByRole("button", { name: "录音与逐字稿" }).click()
  await expect(linked).toBeVisible()
  const profile = page.getByRole("tooltip").filter({ hasText: `@${speaker.username}` })
  if (width === 1440) {
    await linked.hover()
    await expect(profile).toBeVisible()
    await linked.focus()
    await page.keyboard.press("Escape")
    await expect(profile).toBeHidden()
    await page.mouse.move(0, 0)
    await page.keyboard.press("Tab")
    await page.keyboard.press("Shift+Tab")
    await expect(profile).toBeVisible()
    await page.keyboard.press("Escape")
  }
  else {
    await linked.tap()
    await expect(profile).toBeVisible()
    await linked.tap()
    await expect(profile).toBeHidden()
    await linked.tap()
    await expect(profile).toBeVisible()
    await page.getByRole("heading", { name: "逐字稿", exact: true }).tap()
  }
  await expect(profile).toBeHidden()
  await expect(page.getByRole("button", { name: /访客.*已关联/ })).toHaveCount(0)
  await expect(page.getByText("访客", { exact: true })).toBeVisible()
  await expect(page.getByRole("heading", { name: "逐字稿", exact: true })).toBeVisible()
  await expect(page.getByText("2 段", { exact: true })).toBeVisible()
  await expect(page.getByText("test.srt", { exact: true })).toBeHidden()
  const transcript = page.getByRole("region", { name: "录音与逐字稿" })
  const heading = transcript.getByRole("heading", { name: "逐字稿", exact: true })
  const count = transcript.getByText("2 段", { exact: true })
  const headingBox = (await heading.boundingBox())!
  const countBox = (await count.boundingBox())!
  expect(countBox.y).toBeLessThan(headingBox.y + headingBox.height)
  expect(countBox.x).toBeGreaterThanOrEqual(headingBox.x + headingBox.width)
  for (const name of ["校对逐字稿与说话人", "用 Aira 起草纪要"]) {
    const action = transcript.getByRole("button", { name, exact: true })
    await expect(action.locator("svg")).toBeVisible()
    const box = (await action.boundingBox())!
    expect(box.x + box.width).toBeLessThanOrEqual(width)
    if (width === 390)
      expect(box.height).toBeGreaterThanOrEqual(44)
  }
  await transcript.screenshot({ path: test.info().outputPath(`transcript-${width}.png`) })
  const toolbarIcons = page.locator(".source-tools svg")
  await expect(toolbarIcons).toHaveCount(3)
  const iconTops = () => toolbarIcons.evaluateAll(icons => icons.map(icon => icon.getBoundingClientRect().top))
  const collapsedTops = await iconTops()
  expect(Math.max(...collapsedTops) - Math.min(...collapsedTops)).toBeLessThan(1)
  const originalDetails = page.getByRole("button", { name: "原稿信息", exact: true })
  await originalDetails.click()
  await expect(originalDetails).toHaveAttribute("aria-expanded", "true")
  await expect(page.getByText("test.srt", { exact: true })).toBeVisible()
  expect(await iconTops()).toEqual(collapsedTops)
  const downloaded = page.waitForEvent("download")
  const downloadMenu = page.getByRole("button", { name: "下载", exact: true })
  await downloadMenu.click()
  await page.getByText("下载原稿", { exact: true }).click()
  const file = await downloaded
  expect(file.suggestedFilename()).toBe("test.srt")
  expect(await readFile((await file.path())!)).toEqual(original)
  await expect(page.getByRole("button", { name: "引用此时间点" })).toHaveCount(0)
  await page.getByRole("button", { name: "会议纪要", exact: true }).click()
  await page.getByRole("button", { name: "修改", exact: true }).click()
  await expect(page.getByRole("button", { name: "引用发言" })).toBeHidden()
  await page.getByText("文稿工具", { exact: true }).click()
  await page.locator('input[type="file"][accept=".md,.aimd"]').setInputFiles({
    name: "纪要.aimd",
    mimeType: "text/plain",
    buffer: Buffer.from("决定：。下次复核。\n\n[旧时间引用](#recording-0)"),
  })
  await page.getByRole("button", { name: "确认", exact: true }).click()
  const paragraph = editor.locator(".ProseMirror p").filter({ hasText: "决定：。下次复核。" })
  await paragraph.click()
  await paragraph.evaluate(el => window.getSelection()!.collapse(el.firstChild!, 3))
  await expect.poll(() => page.evaluate(() => window.getSelection()?.anchorOffset)).toBe(3)
  await page.getByRole("button", { name: "引用发言" }).click()
  const picker = page.getByRole("dialog", { name: "引用发言" })
  await picker.getByRole("textbox").fill(statement)
  await picker.getByRole("button", { name: /访客.*周五复核清单/ }).click()
  const citationSave = page.waitForResponse(r => r.request().method() === "PUT" && /\/meeting-workspace\/rooms\/[^/]+$/.test(new URL(r.url()).pathname))
  await page.getByRole("button", { name: "保存", exact: true }).click()
  const revision = await (await citationSave).json()
  expect(revision.body_format).toBe("aimd")
  expect(revision.body.trimEnd()).toMatch(/^决定：\[00:00:02 · 访客\]\(#meeting-cue-[\da-f-]+\)。下次复核。\n\n\[旧时间引用\]\(#recording-0\)$/)
  await page.reload()
  await page.getByRole("link", { name: "旧时间引用" }).click()
  await expect(page.locator('.transcript-cue[aria-current="location"]')).toContainText("原稿署名")
  await page.getByRole("button", { name: "会议纪要", exact: true }).click()
  const citation = page.getByRole("link", { name: "00:00:02 · 访客" })
  const sourceHref = await citation.getAttribute("href")
  await citation.click()
  const targetCue = page.locator('.transcript-cue[aria-current="location"]')
  await expect(targetCue).toContainText(statement)
  await expect(targetCue).toBeFocused()
  await expect(page.locator("audio")).toHaveCount(0)
  await page.locator("input[accept*=\".wav\"]").setInputFiles({ name: "meeting.wav", mimeType: "audio/wav", buffer: recording() })
  await expect(page.getByRole("button", { name: "00:00:02" })).toBeEnabled()
  await page.getByRole("button", { name: "会议纪要", exact: true }).click()
  await citation.click()
  await expect(targetCue).toContainText(statement)
  await expect.poll(() => page.locator("audio").evaluate(el => (el as HTMLAudioElement).currentTime)).toBeGreaterThanOrEqual(2)
  await downloadMenu.click()
  const format = page.getByText("VTT", { exact: true })
  const downloadable = page.waitForEvent("download")
  await format.click()
  expect((await downloadable).suggestedFilename()).toBe("transcript.vtt")
  await page.getByRole("button", { name: "校对逐字稿与说话人" }).click()
  await firstSpeaker.selectOption({ label: "不关联账号" })
  await page.getByRole("button", { name: "取消", exact: true }).click()
  await expect(linked).toBeVisible()
  await page.getByRole("button", { name: "校对逐字稿与说话人" }).click()
  await firstSpeaker.selectOption({ label: "不关联账号" })
  await page.getByRole("button", { name: "保存", exact: true }).click()
  await expect(page.getByText(statement, { exact: true })).toBeVisible()
  await expect(linked).toHaveCount(0)
  const draftApi = "**/rooms/*/draft?locale=zh"
  const draftButton = page.getByRole("button", { name: "用 Aira 起草纪要" })
  const drafted = `## 待办\n\n- 访客将在周五复核清单。 [查看原话](${sourceHref})`
  // Keep interception active across the conflict and retry. Replacing a
  // one-shot route can let the next request reach a real model endpoint.
  let attempts = 0
  await page.route(draftApi, route => ++attempts === 1
    ? route.fulfill({ status: 409, json: { detail: "Transcript changed" } })
    : route.fulfill({ json: { body: drafted, actions: [] } }))
  await draftButton.click()
  await expect(page.getByRole("alert")).toContainText("起草期间逐字稿有更新")
  await draftButton.click()
  await page.getByRole("button", { name: "确认", exact: true }).click()
  expect(attempts).toBe(2)
  await expect(editor.locator(".ProseMirror")).toContainText("访客将在周五复核清单。")
  await expect(editor.getByRole("link", { name: "查看原话" })).toHaveAttribute("href", sourceHref!)
  await page.getByRole("button", { name: "保存", exact: true }).click()
  await expect(page.getByRole("link", { name: "查看原话" })).toBeVisible()
  await page.reload()
  await page.getByRole("link", { name: "查看原话" }).click()
  await expect(targetCue).toContainText(statement)
  await expect.poll(() => page.locator("audio").evaluate(el => (el as HTMLAudioElement).currentTime)).toBeGreaterThanOrEqual(2)
  await page.getByRole("link", { name: "返回会议列表" }).click()
  await expect(page).toHaveURL(/\/my-work\?view=meetings$/)
}
