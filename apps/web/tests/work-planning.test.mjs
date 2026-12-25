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
const { dragSchedule, isOverdue, scheduleImpact, timelineSpan } = await load(source("workSchedule"))
test("partial schedules keep unknown dates until a grip explicitly extends the interval", () => {
  const start = "2026-12-29"
  const end = "2026-12-31"
  assert.equal(timelineSpan(null, null), null)
  assert.deepEqual(timelineSpan(start, null), { shape: "start", start, end: start })
  assert.deepEqual(timelineSpan(null, end), { shape: "due", start: end, end })
  assert.equal(timelineSpan(end, end).shape, "range")
  assert.deepEqual(dragSchedule(null, end, "move", 1), { start: null, end: "2027-01-01" })
  assert.deepEqual(dragSchedule(null, end, "left", -2), { start, end })
  assert.deepEqual(dragSchedule(null, end, "left", 2), { start: null, end })
  assert.deepEqual(dragSchedule(start, null, "move", 2), { start: end, end: null })
  assert.deepEqual(dragSchedule(start, null, "right", 2), { start, end })
  assert.deepEqual(dragSchedule(start, null, "right", -2), { start, end: null })
  assert.equal(isOverdue("pending", start, end), true)
  assert.equal(isOverdue("pending", end, end), false)
  assert.equal(isOverdue("in_progress", null, end), false)
  for (const state of ["done", "cancelled"])
    assert.equal(isOverdue(state, start, end), false)
})

test("Gantt drag preserves the fixed endpoint and never inverts inclusive dates", () => {
  const start = "2026-12-30"
  const end = "2027-01-02"
  assert.deepEqual(dragSchedule(start, end, "left", 1), { start: "2026-12-31", end })
  assert.deepEqual(dragSchedule(start, end, "right", -1), { start, end: "2027-01-01" })
  assert.deepEqual(dragSchedule(start, end, "left", 7), { start: end, end })
  assert.deepEqual(dragSchedule(start, end, "right", -7), { start, end: start })
  assert.deepEqual(dragSchedule(start, end, "move", 3), { start: "2027-01-02", end: "2027-01-05" })
  assert.deepEqual(dragSchedule(start, start, "right", 1), { start, end: "2026-12-31" })
})

const dependencySource = name => readFileSync(new URL(`../src/views/project-work/dependency-${name}.ts`, import.meta.url), "utf8")
const { branch, indexDependencies, orderedItems, reachable, waitingFor } = await load(dependencySource("graph"))
const { dependencyLayout } = await load(dependencySource("layout").replace("@dagrejs/dagre", import.meta.resolve("@dagrejs/dagre")))

test("dependency focus includes indirect successors once, not siblings or unrelated items", () => {
  const items = [
    { id: "review", parents: ["audit", "requirements"] },
    { id: "requirements", parents: ["examples"] },
    { id: "audit", parents: ["examples"] },
    { id: "roadmap", parents: [] },
    { id: "examples", parents: [] },
  ]
  const index = indexDependencies(items)
  assert.deepEqual(branch(index, ["audit"]), new Set(["examples", "audit", "review"]))
  assert.deepEqual(reachable(index.after, ["examples"]), new Set(["examples", "audit", "requirements", "review"]))
  const ordered = orderedItems(index, branch(index, ["examples"]))
  assert.equal(ordered[0].id, "examples")
  assert.equal(ordered.at(-1).id, "review")
  for (const width of [240, 320, 740, 1100]) {
    const layout = dependencyLayout(ordered, width)
    assert.equal(layout.edges.length, 4)
    assert.ok(layout.edges.every(edge => !edge.path.includes("NaN")))
    for (const { from, to } of layout.edges) {
      const parent = layout.positions.get(from)
      const child = layout.positions.get(to)
      if (width <= 320) {
        assert.ok(parent.y + parent.height < child.y)
        assert.ok(child.x + child.width <= width)
      }
      else {
        assert.ok(parent.x + parent.width < child.x)
      }
    }
  }
})

test("unrelated chains do not interleave in the narrow layout", () => {
  const items = [
    { id: "a", parents: [] },
    { id: "x", parents: [] },
    { id: "b", parents: ["a"] },
    { id: "y", parents: ["x"] },
  ]
  const index = indexDependencies(items)
  assert.deepEqual(orderedItems(index, new Set(index.byId.keys())).map(item => item.id), ["a", "b", "x", "y"])
})

test("only completed visible prerequisites satisfy a dependency", () => {
  const task = { id: "task", parents: ["a", "b", "missing", null] }
  const index = indexDependencies([{ id: "a", parents: [], state: "done" }, { id: "b", parents: [], state: "cancelled" }, task])
  assert.deepEqual(waitingFor(index, task), ["b", "missing", null])
  assert.deepEqual(branch(index, ["task"]), new Set(["task", "a", "b"]))
})

test("dependency chains span list pages without requiring dates or recursive traversal", () => {
  const items = Array.from({ length: 240 }, (_, i) => ({ id: String(i), parents: i ? [String(i - 1)] : [] }))
  const index = indexDependencies(items.reverse())
  assert.equal(reachable(index.after, ["0"]).size, 240)
  const ordered = orderedItems(index, branch(index, ["120"]))
  assert.equal(ordered.length, 240)
  assert.equal(dependencyLayout(ordered, 760).edges.length, 239)
})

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

test("work activity labels distinguish a status change from an edit of a completed item", async () => {
  const { workActivityKey } = await load(source("workActivity"))
  assert.equal(workActivityKey("work.updated", "done", "in_progress"), "page.projectWork.transitions.done")
  assert.equal(workActivityKey("updated"), "page.projectWork.events.updated")
  assert.equal(workActivityKey("work.updated", "in_progress", "on_hold"), "page.projectWork.transitions.resume")
  assert.equal(workActivityKey("updated", "in_progress", "done"), "page.projectWork.transitions.pending")
  assert.equal(workActivityKey("work.progress"), "page.projectWork.events.progress")
})

async function filters() {
  const file = path => readFileSync(new URL(`../src/${path}.ts`, import.meta.url), "utf8")
  const constants = file("service/api/project-work").split("export interface WorkEvidence")[0]
  return load([constants, source("workSchedule"), file("views/project-work/work-filters")].join("\n").replace(/^import .*$/gm, ""))
}

test("dates cover whole calendar days and exclude the next midnight in all work views", async () => {
  const { dateFilter, filterSchedule } = await filters()
  const day = new Date(2026, 2, 8, 12)
  const range = dateFilter("created_desc", "week", "", "", day)
  assert.equal(range.since, new Date(2026, 2, 2).toISOString())
  assert.equal(range.until, new Date(2026, 2, 9).toISOString())
  assert.equal(dateFilter("updated_desc", "custom", "2026-03-08", "2026-03-07"), null)
  assert.equal(dateFilter("updated_desc", "custom", "2026-02-29", "2026-03-07"), null)
  const rows = [
    { id: "A", created_at: range.until, planned_end: "2026-03-09" },
    { id: "B", created_at: range.since, planned_end: "2026-03-08" },
    { id: "C", created_at: day.toISOString(), planned_end: null },
  ]
  assert.deepEqual(filterSchedule(rows, range).map(r => r.id), ["C", "B"])
  assert.deepEqual(filterSchedule(rows, dateFilter("due", "today", "", "", day)).map(r => r.id), ["B"])
  assert.deepEqual(filterSchedule(rows, { sort: "due" }).map(r => r.id), ["B", "A", "C"])
})

test("work preferences isolate projects and accounts, tolerate invalid storage, and omit search", async () => {
  const { preferencesKey, storedPreferences } = await filters()
  const key = preferencesKey("first", "one")
  assert.notEqual(key, preferencesKey("second", "one"))
  assert.notEqual(key, preferencesKey("first", "two"))
  assert.equal(preferencesKey("", "one"), "")
  const original = Object.getOwnPropertyDescriptor(globalThis, "localStorage")
  try {
    Object.defineProperty(globalThis, "localStorage", { configurable: true, value: {
      getItem: k => k === key ? JSON.stringify({ view: "plan", state: "on_hold", q: "temporary", sort: "bad" }) : "broken",
    } })
    const prefs = storedPreferences(key)
    assert.equal(prefs.state, "on_hold")
    assert.equal(prefs.view, "plan")
    assert.equal(prefs.sort, "updated_desc")
    assert.equal("q" in prefs, false)
    assert.equal(storedPreferences(preferencesKey("second", "one")).state, "active")
  }
  finally {
    if (original)
      Object.defineProperty(globalThis, "localStorage", original)
    else
      Reflect.deleteProperty(globalThis, "localStorage")
  }
})
