import { Buffer } from "node:buffer"
import { readFile } from "node:fs/promises"
import { expect, test } from "@playwright/test"

test.use({ locale: "zh-CN" })

test("embedded images stay compact in both editors and download intact", async ({ page, context }, testInfo) => {
  const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9ZdfcAAAAASUVORK5CYII=", "base64")
  const uri = `data:image/png;base64,${Buffer.concat([png, Buffer.alloc(48_000)]).toString("base64")}`
  const source = `# Reference\n\n![Example](${uri})\n\n\`\`\`fig\nid: sample\nsrc: ${uri}\ncaption: Reference image\n\`\`\`\n`
  await page.goto("/agent-preview.html")
  await context.grantPermissions(["clipboard-read", "clipboard-write"], { origin: new URL(page.url()).origin })
  await page.locator("input[type=file]").setInputFiles({ name: "image.aimd", mimeType: "text/plain", buffer: Buffer.from(source) })
  const editor = page.getByRole("region", { name: "Protocol editor" })
  const figure = editor.locator(".ProseMirror pre").filter({ hasText: "caption: Reference image" })
  const height = () => figure.evaluate(el => el.getBoundingClientRect().height)
  await expect(figure.getByRole("button", { name: "展开", exact: true })).toBeVisible()
  expect(await height()).toBeLessThan(300)
  await figure.screenshot({ path: testInfo.outputPath("fig-collapsed.png") })
  await figure.getByRole("button", { name: "复制图片编码" }).click()
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(uri)
  await figure.getByRole("button", { name: "展开", exact: true }).click()
  await expect(figure.getByRole("button", { name: "收起" })).toBeVisible()
  await figure.getByRole("button", { name: "收起" }).click()
  await editor.getByRole("button", { name: "源码", exact: true }).click()
  const compact = editor.locator(".aimd-source-image-line").filter({ hasText: "src:" })
  await expect(compact.getByRole("button", { name: "展开" })).toBeVisible()
  await expect(editor.locator(".view-lines").first()).toContainText("caption:")
  await compact.getByRole("button", { name: "展开" }).click()
  await editor.locator(".aimd-source-image-line").getByRole("button", { name: "收起" }).click()
  const download = page.waitForEvent("download")
  await page.getByRole("button", { name: "下载修改后的 AIMD" }).click()
  expect(await readFile((await (await download).path())!, "utf8")).toBe(source)

  const input = editor.getByRole("textbox", { name: /Editor content/ })
  await input.focus()
  await page.keyboard.insertText("Ω")
  await expect(editor.locator(".view-lines").first()).toContainText("Ω")
  await page.keyboard.press("ControlOrMeta+z")
  await expect(editor.locator(".view-lines").first()).not.toContainText("Ω")
  const afterUndo = page.waitForEvent("download")
  await page.getByRole("button", { name: "下载修改后的 AIMD" }).click()
  expect(await readFile((await (await afterUndo).path())!, "utf8")).toBe(source)

  const only = `![Only](${uri})`
  await page.locator("input[type=file]").setInputFiles({ name: "one.aimd", mimeType: "text/plain", buffer: Buffer.from(only) })
  const fallback = editor.locator(".aimd-source-image-fallback")
  await expect(fallback).toBeVisible()
  await fallback.getByRole("button", { name: "展开" }).click()
  await expect(fallback).toBeHidden()
  await editor.locator(".aimd-source-image-line").getByRole("button", { name: "收起" }).click()
  await expect(fallback).toBeVisible()
})
