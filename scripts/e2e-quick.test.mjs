/* eslint-disable test/no-import-node-test */
import assert from "node:assert/strict"
import test from "node:test"
import { quickPlan, quickRun } from "./e2e-quick.mjs"

const file = name => `tests/e2e/specs/${name}.spec.ts`

test("no changes do not boot containers and an unknown path retains both full runs", () => {
  assert.equal(quickRun(quickPlan([]), () => assert.fail("no changes")), 0)
  for (const path of ["apps/api/app/main.py", "tests/e2e/scripts/run.sh", file("missing"), "playwright.config.ts", "packages/shared/index.ts"]) {
    const plan = quickPlan([file("meetings"), path])
    assert.equal(plan.kind, "full")
    const modes = []
    quickRun(plan, (_, args, { env }) => {
      modes.push(env.AI_ENABLED)
      return { status: 0 }
    })
    assert.deepEqual(modes, ["true", "false", "false", "false"])
  }
})

test("targeted tests are deduplicated and retain profile and AI requirements", () => {
  const plan = quickPlan([file("my-work"), file("project-work"), file("first-record"), file("project-work"), "CHANGELOG.md"])
  assert.deepEqual(plan.runs, [
    { mode: "enabled", files: [file("first-record"), file("project-work")] },
    { mode: "disabled", files: [file("first-record")] },
    { mode: "single_organization", files: [file("my-work")] },
  ])
  assert.deepEqual(quickPlan([file("workspace-sharing")]).runs.map(r => r.mode), ["single_organization", "single_lab"])
  const calls = []
  quickRun(plan, (_, args, { env }) => {
    calls.push(env.E2E_DEPLOYMENT_MODE)
    assert.equal(env.E2E_LOCAL_QUICK, "1")
    assert.ok(args.includes("--retries=0") && args.includes("--max-failures=1"))
    return { status: 0 }
  })
  assert.deepEqual(calls, ["community", "community", "single_organization"])
})

test("navigation, meetings and work select relevant suites and stop at the first error", () => {
  const nav = quickPlan(["apps/web/src/views/project/navigation-layout.vue"])
  assert.ok(nav.runs[0].files.includes(file("project-navigation")))
  const plan = quickPlan(["apps/web/src/views/project-work/work-editor.vue", "apps/web/src/views/meetings/follow-ups.vue"])
  assert.ok(plan.runs[0].files.includes(file("meeting-speakers")))
  assert.ok(plan.runs[0].files.includes(file("work-gantt")))
  assert.ok(plan.runs[1].files.includes(file("meeting-action-plan")))
  assert.ok(plan.runs[1].files.includes(file("meeting-continuity")))
  let calls = 0
  assert.equal(quickRun(plan, () => {
    calls++
    return { status: 1 }
  }), 1)
  assert.equal(calls, 1)
})
