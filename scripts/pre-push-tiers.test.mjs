/* eslint-disable test/no-import-node-test */
import assert from "node:assert/strict"
import { spawnSync } from "node:child_process"
import { readFileSync } from "node:fs"
import test from "node:test"
import { load } from "js-yaml"
import { planBrowsers } from "./e2e-ci.mjs"
import { buildLocalCheckPlan } from "./pre-push.mjs"
import { mainPlan, planVerification, requiredJobs, selectSuites, workflows } from "./pre-push-tiers.mjs"
import { requiredSourceCI } from "./release-ci.mjs"

const workflow = file => load(readFileSync(`.github/workflows/${file}.yml`, "utf8"))
const parent = workflow("verification")
const all = Object.keys(workflows)
const spec = "tests/e2e/specs/my-protocol-filters.spec.ts"
const view = "apps/web/src/views/project-protocols/my.vue"
const small = ["frontend", "browser"]

test("ordinary UI changes keep local feedback, exercise related flows and smoke test the product", () => {
  assert.deepEqual(buildLocalCheckPlan([spec]).map(check => check.id), ["version", "lint", "specs"])
  assert.deepEqual(buildLocalCheckPlan([view]).map(check => check.id), ["version", "lint", "web-tests"])
  assert.ok(buildLocalCheckPlan([view, "package.json"]).some(check => check.id === "types"))
  for (const file of [spec, view]) {
    assert.deepEqual(selectSuites([file]), small)
    const plan = planBrowsers([file])
    assert.equal(plan.scope, "focused")
    const files = plan.matrix.include.flatMap(job => job.files)
    assert.ok(files.includes(spec))
    assert.equal(files.filter(path => path.endsWith("/create-project.spec.ts")).length, 1)
  }
  for (const [file, flow] of [
    ["home/components/work-calendar.vue", "work-calendar"],
    ["project/protocols.vue", "project-protocol-toolbar"],
    ["research-documents/document-list.vue", "document-list-layout"],
  ]) {
    const plan = planBrowsers([`apps/web/src/views/${file}`])
    assert.equal(plan.scope, "focused")
    assert.ok(plan.matrix.include.some(job => job.files.includes(`tests/e2e/specs/${flow}.spec.ts`)))
  }
  assert.equal(planBrowsers(["apps/web/src/views/project-protocols/protocol-add-record.vue"]).scope, "full")
  assert.deepEqual(selectSuites(["docs/en/guide.md"]), ["docs"])
  assert.deepEqual(selectSuites([spec, "apps/api/app/routers/records.py"]), ["frontend", "backend", "integration", "browser"])
  assert.ok(selectSuites(["apps/api/app/services/analysis_compute.py"]).includes("compute"))
  for (const path of ["unknown", ".github/workflows/verification.yml", "VERSION", "pnpm-lock.yaml", "apps/api/app/auth.py", "apps/api/migrations/001.py", "deploy/single-lab/compose.yml"])
    assert.deepEqual(selectSuites([view, path]), all)
  assert.deepEqual(selectSuites([]), all)
  assert.deepEqual(selectSuites(Array.from({ length: 301 }, () => view)), all)
})

test("main repeats affected checks without exact evidence and never reuses a release", () => {
  assert.deepEqual(mainPlan([spec], small, null), { suites: small, warm: false })
  assert.deepEqual(mainPlan([spec], small, 123), { suites: [], warm: false })
  assert.deepEqual(mainPlan(["pnpm-lock.yaml"], all, 123), { suites: ["deploy"], warm: true })
  assert.deepEqual(mainPlan(["VERSION"], all, 123), { suites: ["network", "deploy"], warm: false })
  const expected = requiredJobs(small, [spec])
  assert.deepEqual(expected, ["scope", "ci-gate", "frontend / lint", "browser / preflight", "browser / chromium-enabled-1-of-1", "browser / browser-gate"])
  assert.ok(requiredJobs(all, []).length > expected.length)
})

test("PR and nightly runs share suites, standalone release runs retain a separate evidence path", async () => {
  assert.deepEqual(parent.on.push.branches, ["main"])
  assert.ok(Object.hasOwn(parent.on, "pull_request"))
  assert.equal(parent.on.schedule[0].cron, "17 18 * * *")
  assert.match(parent.concurrency.group, /github.event_name/)
  assert.deepEqual(parent.jobs["ci-gate"].needs, ["scope", ...all])
  assert.equal(parent.jobs["ci-gate"].if, "always()")
  for (const event of ["schedule", "workflow_dispatch"]) {
    assert.ok(Object.hasOwn(parent.on, event))
    assert.deepEqual(await planVerification({ event, paths: [view], parents: [] }), { suites: all, warm: false, reused: null, proof: "" })
  }
  for (const [id, file] of Object.entries(workflows)) {
    const child = workflow(file)
    assert.equal(parent.jobs[id].uses, `./.github/workflows/${file}.yml`)
    assert.equal(parent.jobs[id].if, `contains(fromJSON(needs.scope.outputs.suites), '${id}')`)
    assert.equal(parent.jobs[id].needs, "scope")
    assert.ok(Object.hasOwn(child.on, "workflow_call"))
    assert.ok(Object.hasOwn(child.on, "workflow_dispatch"))
    assert.equal(child.on.pull_request, undefined)
    assert.match(child.concurrency.group, /github.event_name/)
    if (requiredSourceCI[`${file}.yml`])
      assert.deepEqual(child.on.push, { branches: ["main"], paths: ["VERSION", ".node-version"] })
  }
})

test("actual gate rejects skipped required jobs, failures, cancellation and partial nightly plans", () => {
  function gate(event, suites, overrides = {}, reused = "") {
    const jobs = { scope: { result: "success", outputs: { suites: JSON.stringify(suites), reused, warm: "false" } } }
    for (const id of all)
      jobs[id] = { result: suites.includes(id) ? "success" : "skipped" }
    for (const [id, result] of Object.entries(overrides))
      jobs[id].result = result
    return spawnSync("bash", ["-e", "-c", parent.jobs["ci-gate"].steps[0].run], {
      env: { ...process.env, RESULTS: JSON.stringify(jobs), GITHUB_EVENT_NAME: event, GITHUB_REF: "refs/heads/main" },
    }).status
  }
  assert.equal(gate("pull_request", small), 0)
  assert.equal(gate("push", [], {}, "100"), 0)
  assert.equal(gate("schedule", all), 0)
  for (const result of ["skipped", "failure", "cancelled"])
    assert.notEqual(gate("pull_request", small, { frontend: result }), 0)
  assert.notEqual(gate("push", []), 0)
  assert.notEqual(gate("pull_request", [], {}, "100"), 0)
  assert.notEqual(gate("schedule", small), 0)
  assert.notEqual(gate("workflow_dispatch", small), 0)
  assert.notEqual(gate("pull_request", small, { scope: "failure" }), 0)
})
