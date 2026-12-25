/* eslint-disable test/no-import-node-test */
import assert from "node:assert/strict"
import { Buffer } from "node:buffer"
import { readFileSync } from "node:fs"
import test from "node:test"
import ts from "typescript"

const source = readFileSync(new URL("../src/views/project-work/work-activity.ts", import.meta.url), "utf8")
const compiled = ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext } }).outputText
const { activityPayload, blankActivity, decisionsToReplace, hasActivityInput, readActivityDraft, validActivity } = await import(`data:text/javascript;base64,${Buffer.from(compiled).toString("base64")}`)

test("recover older discussion drafts without restoring state changes or unauthorized approvals", () => {
  const previous = { ...blankActivity(), kind: "test", outcome: "passed", occurred: "2025-03-06T08:00" }
  const saved = readActivityDraft(JSON.stringify(previous), false)
  assert.deepEqual(saved, previous)
  assert.ok(hasActivityInput(saved))
  assert.equal(validActivity(saved, false), false)
  for (const kind of ["done", "schedule", "acceptance"])
    assert.equal(readActivityDraft(JSON.stringify({ ...previous, kind }), false), undefined)
  const decision = readActivityDraft(JSON.stringify({ ...previous, kind: "decision", outcome: "adopted" }), false)
  assert.equal(decision.outcome, null)
})

test("test and acceptance need an explicit result, reasoning, time and accessible evidence", () => {
  const draft = { ...blankActivity(), body: "Review", kind: "test", rationale: "Checked", outcome: "passed", occurred: "2025-10-07T10:00", evidence: [{ kind: "document", id: "x", version: "2" }] }
  assert.ok(validActivity(draft, false))
  for (const missing of [{ outcome: null }, { rationale: " " }, { occurred: "" }, { evidence: [] }, { evidence: [{ available: false }] }])
    assert.equal(validActivity({ ...draft, ...missing }, true), false)
  const approval = { ...draft, kind: "acceptance", outcome: "accepted" }
  assert.equal(validActivity(approval, false), false)
  assert.ok(validActivity(approval, true))
  assert.equal(activityPayload(approval).occurred_at, new Date(draft.occurred).toISOString())
})

test("only comments reply and no decision metadata leaks into a progress update", () => {
  const draft = { ...blankActivity(), body: "x".repeat(20000), replyTo: "first", supersedes: "second", outcome: "adopted", rationale: "prior", scope: "prior" }
  assert.ok(validActivity(draft, false))
  assert.equal(activityPayload(draft).reply_to, "first")
  assert.equal(validActivity({ ...draft, body: "x".repeat(20001) }, false), false)
  assert.deepEqual(activityPayload({ ...draft, kind: "progress" }), {
    kind: "progress",
    body: draft.body,
    evidence: [],
    reply_to: null,
    supersedes: null,
    occurred_at: null,
    outcome: null,
    rationale: "",
    scope: "",
  })
})

test("replacing a decision respects earlier replacements and adopted outcomes", () => {
  const events = [
    { kind: "decision", id: "a", payload: { outcome: "proposed" } },
    { kind: "decision", id: "b", payload: { outcome: "adopted", supersedes: "a" } },
    { kind: "decision", id: "c", payload: { outcome: "proposed" } },
    { kind: "comment", id: "d", payload: {} },
  ]
  assert.deepEqual(decisionsToReplace(events, "proposed").map(e => e.id), ["c"])
  assert.deepEqual(decisionsToReplace(events, "adopted").map(e => e.id), ["b", "c"])
})
