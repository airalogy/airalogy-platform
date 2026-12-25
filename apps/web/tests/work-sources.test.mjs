/* eslint-disable test/no-import-node-test */
import assert from "node:assert/strict"
import { Buffer } from "node:buffer"
import { readFileSync } from "node:fs"
import test from "node:test"
import ts from "typescript"

const source = readFileSync(new URL("../src/views/project-work/work-sources.ts", import.meta.url), "utf8")
const compiled = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext } }).outputText
const { groupWorkSources } = await import(`data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`)

const created = { id: "first", title: "Weekly review", relation: "created" }
const discussed = { id: "next", title: "Weekly review", relation: "discussed" }
const version = { id: "first", kind: "document", version: "1", label: "Previous meeting title" }

test("source meetings precede follow-ups without displaying or modifying pinned versions", () => {
  const other = [{ ...version, id: "next" }, { ...version, kind: "record" }, { ...version, id: "other" }]
  const second = { ...version, version: "2" }
  const meetings = Object.freeze([discussed, created, { ...created, relation: "discussed" }])
  const evidence = Object.freeze([version, ...other, second, version])
  const result = groupWorkSources(meetings, evidence)
  assert.deepEqual(result.meetings, [created, discussed])
  assert.deepEqual(result.related, other)
})

test("missing or restricted links are not merged into meeting rows", () => {
  const unavailable = [{ kind: "unavailable" }, { ...version, available: false }, { ...version, version: "" }]
  const visible = groupWorkSources([created], unavailable)
  assert.deepEqual(visible.meetings, [created])
  assert.deepEqual(visible.related, unavailable)
  assert.deepEqual(groupWorkSources([], [version]), { meetings: [], related: [version] })
})
