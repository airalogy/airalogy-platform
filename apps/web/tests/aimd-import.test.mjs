/* eslint-disable test/no-import-node-test */
import assert from "node:assert/strict"
import { Buffer } from "node:buffer"
import { readFileSync } from "node:fs"
import test from "node:test"
import ts from "typescript"

const cases = JSON.parse(readFileSync(new URL("../../../tests/fixtures/aimd-import.json", import.meta.url), "utf8"))
const source = readFileSync(new URL("../src/utils/aimdBody.ts", import.meta.url), "utf8")
const js = ts.transpileModule(source.replace('import { downloadBlob } from "./downloadBlob"', "function downloadBlob(blob, name) { globalThis.exportedFile = { blob, name } }"), {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext },
}).outputText
const { aimdBody, importAimdBody, downloadAimd } = await import(`data:text/javascript;base64,${Buffer.from(js).toString("base64")}`)

for (const { name, markdown, aimd } of cases) {
  test(`local AIMD preview matches the API for ${name}`, async () => {
    const file = new File([markdown], "议程.MD")
    assert.equal(await importAimdBody(file), aimd)
    assert.equal(await file.text(), markdown)
    assert.equal(await importAimdBody(new File([markdown], "议程.aimd")), markdown)
    assert.equal(aimdBody(aimd, "md"), aimd)
    downloadAimd({ title: file.name, body: markdown, body_format: "md" })
    assert.equal(globalThis.exportedFile.name, "议程.aimd")
    assert.equal(await globalThis.exportedFile.blob.text(), aimd)
    delete globalThis.exportedFile
  })
}

test("invalid imports leave the caller's draft unchanged", async () => {
  for (const file of [
    new File([Uint8Array.of(0xFF)], "bad.md"),
    new File(["a\0b"], "binary.md"),
    new File(["content"], "source.txt"),
    new File(["{{var|x}}".padEnd(200000)], "over-limit.md"),
  ]) {
    assert.equal(await importAimdBody(file), undefined)
  }
})
