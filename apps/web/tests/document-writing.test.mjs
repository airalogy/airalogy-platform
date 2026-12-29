/* eslint-disable test/no-import-node-test */
import assert from "node:assert/strict"
import { Buffer } from "node:buffer"
import { readFileSync } from "node:fs"
import test from "node:test"
import ts from "typescript"

async function loadUtility(name) {
  const source = readFileSync(new URL(`../src/utils/${name}.ts`, import.meta.url), "utf8")
  const { outputText } = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext } })
  return import(`data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`)
}

const { changedText, needsReview, codePointRange, compactExcerpt } = await loadUtility("documentWriting")
const { activityReportBody } = await loadUtility("activityReport")

test("document excerpts use code points for the API and UTF-16 in the editor", () => {
  assert.deepEqual(codePointRange("😀科研🔎", { from: 2, to: 6 }), [1, 4])
  assert.equal(codePointRange("text"), undefined)
  assert.equal(compactExcerpt("![a](data:image/png;base64,AQID)"), "![a]([image])")
  assert.deepEqual(changedText({ from: 1, to: 3, before: "A文档B", after: "A示例文本B" }), { before: "文档", after: "示例文本" })
})

test("only small, explicit changes are eligible for immediate application", () => {
  const change = { before: "an old note", after: "an updated note", from: 3, to: 6 }
  assert.equal(needsReview(change, "please replace old", false), false)
  for (const question of ["先讨论，不要改", "怎么修改？", "Discuss the edit", "Hello"])
    assert.equal(needsReview(change, question, true), true)
  assert.equal(needsReview({ ...change, after: "an updated 3 note" }, "修改", true), true)
  assert.equal(needsReview({ ...change, after: "an  note" }, "删除", true), true)
  assert.equal(needsReview({ ...change, from: 0, to: 11 }, "改写", false), true)
})

test("report drafts preserve attribution, deduplicate citations and keep untrusted URLs out", () => {
  const source = { kind: "work", identity: "item", member_id: "1", member: "M", title: "Example", project: "Study", day: "2026-01-01", href: "/projects/demo/work?item=id" }
  const other = { ...source, identity: "other", href: "//bad.example", title: "{{var|injected}}" }
  const report = { findings: [
    { category: "progress", text: "Updated", sources: [source, source] },
    { category: "blocker", text: "Delayed", sources: [source] },
    { category: "plan", text: "Reserve two hours", sources: [source] },
    { category: "suggestion", text: "Discuss", sources: [other] },
    { category: "progress", text: "Unsupported", sources: [] },
  ] }
  const labels = { progress: "Progress", blocker: "Blocked", plan: "Next", suggestion: "Suggested", evidence: "Sources", verify: "Check" }
  const { body, count } = activityReportBody("Group", report, labels)
  assert.equal(count, 2)
  assert.ok(body.includes("## Next\n\n- Reserve two hours [1]\n- **Suggested** Discuss [2]"))
  assert.equal(body.split(source.href).length, 2)
  assert.ok(body.includes("Updated [1]") && body.includes("Delayed [1]") && body.includes("Discuss [2]"))
  for (const value of ["[1] [1]", "Unsupported", "bad.example", "{{var|"])
    assert.ok(!body.includes(value))
  assert.equal(activityReportBody("Me", { findings: [] }, labels).body.split("Check").length, 4)
})

const { prepareAimdChange, applyAimdChange, aimdSourceSelection, aimdVisualSelection } = await loadUtility("documentSelection")

test("a document proposal changes only the selected passage and requires a matching snapshot for undo", () => {
  const source = "a🙂b / a🙂b"
  const change = prepareAimdChange(source, "🙃", { from: 8, to: 10 })
  assert.equal(applyAimdChange(source, change), "a🙂b / a🙃b")
  assert.equal(applyAimdChange(change.after, change, true), source)
  assert.throws(() => applyAimdChange(`${source}.`, change), /Stale/)
  assert.throws(() => applyAimdChange(source, change, true), /Stale/)
  assert.throws(() => prepareAimdChange(source, "", { from: 2, to: 3 }), RangeError)
})

test("document selections fail closed if the editor is stale or the normalized text is ambiguous", () => {
  const editor = {
    getSelection: () => ({ getStartPosition: () => 0, getEndPosition: () => 1 }),
    getModel: () => ({ getOffsetAt: x => x, getValue: () => "a" }),
  }
  assert.deepEqual(aimdSourceSelection("a", editor), { from: 0, to: 1 })
  assert.throws(() => aimdSourceSelection("b", editor), /Stale/)
  function visual(body) {
    const pos = { parent: { inlineContent: true } }
    return {
      selection: { from: 2, to: 3, $from: pos, $to: pos },
      doc: { textBetween: () => "a" },
      tr: {
        doc: body,
        insertText(text, offset) {
          this.doc = this.doc.slice(0, offset) + text + this.doc.slice(offset)
          return this
        },
      },
    }
  }
  assert.deepEqual(aimdVisualSelection("a a", visual("a a"), x => x), { from: 2, to: 3 })
  assert.throws(() => aimdVisualSelection("a  a", visual("a a"), x => x), /Cannot map/)
})

test("section removal shows the exact heading and checks the rest of the source", async () => {
  const { prepareWritingChange } = await loadUtility("documentSelection")
  const prepareSectionRemoval = (source, after, removed) => prepareWritingChange(source, after, { removed })
  const before = "## 🙂\n\nA [1]\n\n"
  const removed = "## Details\n\nB [2]\n\n"
  const after = "## Discussion\n\nC [3]"
  const range = [Array.from(before).length, Array.from(before + removed).length]
  const source = before + removed + after
  const change = prepareSectionRemoval(source, before + after, range)
  assert.deepEqual(changedText(change), { before: removed, after: "" })
  assert.equal(applyAimdChange(before + after, change, true), source)
  assert.throws(() => prepareSectionRemoval(source, `${before}Different`, range), RangeError)
  assert.throws(() => prepareSectionRemoval(source, "", [0, Array.from(source).length]), RangeError)
})

test("named edits preview complete sentences and cannot change text on either side", async () => {
  const { prepareWritingChange } = await loadUtility("documentSelection")
  const prefix = "## 🙂\n\nKeep [1]\n\n## Tasks\n\n"
  const body = "林澄查日志，许舟复核录像。"
  const edited = "- 林澄查日志\n- 许舟复核录像。"
  const suffix = "\n\n## Notes\n\nKeep [2]"
  const source = prefix + body + suffix
  const after = prefix + edited + suffix
  const scope = { revised_section: [Array.from(prefix).length, Array.from(prefix + body).length] }
  const change = prepareWritingChange(source, after, scope)
  assert.deepEqual(changedText(change), { before: body, after: edited })
  assert.equal(applyAimdChange(after, change, true), source)
  assert.throws(() => prepareWritingChange(source, after.slice(1), scope), RangeError)
  assert.throws(() => prepareWritingChange(source, after.slice(0, -1), scope), RangeError)
  assert.throws(() => prepareWritingChange(source, after, scope, { from: 1, to: 2 }), RangeError)
})
