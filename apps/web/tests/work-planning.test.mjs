/* eslint-disable test/no-import-node-test */
import assert from "node:assert/strict"
import { Buffer } from "node:buffer"
import { readFileSync } from "node:fs"
import test from "node:test"
import ts from "typescript"

function source(name) {
  return readFileSync(new URL(`../src/utils/${name}.ts`, import.meta.url), "utf8")
}
async function load(source) {
  const js = ts.transpileModule(source, {
    compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext },
  }).outputText
  return import(`data:text/javascript;base64,${Buffer.from(js).toString("base64")}`)
}
const { scheduleImpact } = await load(source("workSchedule"))
function row(id, start, end, parents = []) {
  return {
    id,
    revision: 2,
    planned_start: start,
    planned_end: end,
    dependency_ids: parents,
  }
}
const graph = [
  row("C", "2026-12-07", "2026-12-08", ["B"]),
  row("B", "2026-12-05", "2026-12-06", ["A"]),
  row("A", "2026-12-01", "2026-12-04"),
  row("D", null, null, ["A"]),
  row("E", "2026-12-01", "2026-12-02"),
]
test("moving a four-day task previews only conflicting scheduled descendants in order", () => {
  const change = { id: "A", revision: 2, start: "2026-12-03", end: "2026-12-06", dependencies: [] }
  const result = scheduleImpact(graph, change)
  assert.deepEqual(
    result.map(r => [r.id, r.start, r.end]),
    [
      ["A", "2026-12-03", "2026-12-06"],
      ["B", "2026-12-07", "2026-12-08"],
      ["C", "2026-12-09", "2026-12-10"],
    ],
  )
  assert.equal(graph[0].planned_start, "2026-12-07")
})
test("linking without changing dates preserves schedules, cycles and inverted ranges are rejected", () => {
  const change = { id: "A", revision: 2, start: "2026-12-01", end: "2026-12-04", dependencies: ["E"] }
  assert.equal(scheduleImpact(graph, change).length, 1)
  assert.throws(() => scheduleImpact(graph, { ...change, dependencies: ["C"] }))
  assert.throws(() => scheduleImpact(graph, { ...change, end: "2026-11-30" }))
})
test("cross-device draft conflicts retain both copies and offline saves remain recoverable", async () => {
  const rows = new Map()
  const storage = new Map()
  const local = {
    draftId: "a",
    protocolId: "p",
    scope: { version: "1", query: {} },
    data: { value: "this device" },
    timestamp: 3,
    revision: 1,
  }
  const fakes = {
    getRecordDraft: (_u, _p, k) => rows.get(k),
    storeSyncedDraft: (_u, r) => rows.set(r.draftId, r),
    deleteRecordDraft: (_u, _p, k) => rows.delete(k),
    listRecordDrafts: () => [...rows.values()],
    localStorage: { getItem: k => storage.get(k), setItem: (k, v) => storage.set(k, v) },
    documentRequest: async (req) => {
      if (req.method === "PUT")
        throw Object.assign(new Error("Draft revision conflict"), { response: { status: 409 } })
      return { items: [{ ...local, data: { value: "other device" }, timestamp: 5, revision: 2 }] }
    },
  }
  rows.set("a", local)
  globalThis.__planningDraftFakes = fakes
  const module = ts.createSourceFile("draft.ts", source("recordingDraftSync"), ts.ScriptTarget.ESNext)
  const body = module.statements.filter(node => !ts.isImportDeclaration(node)).map(node => node.getFullText(module)).join("\n")
  const api = await load(
    `const { getRecordDraft, storeSyncedDraft, deleteRecordDraft, listRecordDrafts, localStorage }=globalThis.__planningDraftFakes;const documentRequest=(req)=>globalThis.__planningDraftFakes.documentRequest(req);\n${
      body}`,
  )
  const result = await api.syncRecordingDraft("me", local)
  assert.equal(result.state, "conflict")
  assert.deepEqual(rows.get(result.key).data, local.data)
  assert.equal(rows.get("a").data.value, "other device")
  fakes.documentRequest = async () => {
    throw new Error("offline")
  }
  assert.equal((await api.syncRecordingDraft("me", rows.get(result.key))).state, "local")
  assert.equal((await api.homeDrafts("me")).length, 2)
  delete globalThis.__planningDraftFakes
})
