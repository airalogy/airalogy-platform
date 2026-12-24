/* eslint-disable test/no-import-node-test */
import assert from "node:assert/strict"
import { spawnSync } from "node:child_process"
import { readFileSync } from "node:fs"
import test from "node:test"
import { load } from "js-yaml"
import { canReuse, changes, findReceipt, fingerprint, inventory, planBrowsers, preflightOS, runBrowserJob, timings } from "./e2e-ci.mjs"
import { aiIndependentSpecs, fullBrowserNames, profileSpecs } from "./e2e-matrix.mjs"
import { requiredSourceCI, verifySourceJobs } from "./release-ci.mjs"

test("duration balancing partitions each full browser inventory exactly once", () => {
  const { matrix, scope } = planBrowsers([])
  assert.equal(scope, "full")
  const jobs = matrix.include
  assert.deepEqual(jobs.map(j => ["chromium", j.mode, j.shard, "of", j.total].join("-")), fullBrowserNames)
  assert.deepEqual(matrix, planBrowsers(["apps/api/app/main.py"]).matrix)
  for (const [mode, files] of [["enabled", inventory()], ["disabled", aiIndependentSpecs]]) {
    const shards = jobs.filter(j => j.mode === mode)
    assert.deepEqual(shards.flatMap(j => j.files).sort(), [...files].sort())
    const times = shards.map(j => j.seconds)
    assert.ok(Math.max(...times) - Math.min(...times) <= Math.max(...files.map(file => timings().get(file)?.[mode] || 90)))
  }
  const unmeasured = planBrowsers([], new Map()).matrix.include
  assert.equal(unmeasured.flatMap(job => job.files).length, inventory().length + aiIndependentSpecs.length + [...profileSpecs.values()].flat().length)
  assert.ok(unmeasured.every(job => job.seconds === job.files.length * 90))
})

test("focused PRs honor AI and deployment profiles, shared and missing inputs force full coverage", () => {
  const file = "tests/e2e/specs/first-record.spec.ts"
  const plan = planBrowsers([file])
  assert.equal(plan.scope, "focused")
  assert.deepEqual(plan.matrix.include.map(j => j.mode), ["enabled", "disabled"])
  for (const spec of ["unit-workspace", "organization-modules"])
    assert.equal(planBrowsers([`tests/e2e/specs/${spec}.spec.ts`]).matrix.include[0].mode, "single_organization")
  const work = planBrowsers(["apps/web/src/views/project-work/work-editor.vue"])
  assert.ok(work.matrix.include.some(j => j.mode === "single_organization" && j.files.includes("tests/e2e/specs/my-work.spec.ts")))
  for (const path of ["tests/e2e/specs/missing.spec.ts", "apps/api/app/main.py", "pnpm-lock.yaml", "VERSION", "playwright.config.ts", ".github/workflows/e2e.yml"])
    assert.equal(planBrowsers([file, path]).scope, "full")
  assert.ok(plan.matrix.include[0].files.includes("tests/e2e/specs/create-project.spec.ts"))
  for (const [file, profiles] of profileSpecs) {
    for (const mode of profiles)
      assert.equal(planBrowsers([]).matrix.include.filter(j => j.mode === mode && j.files.includes(file)).length, 1)
  }
  const code = runBrowserJob(plan.matrix.include[1], (command, args, options) => {
    assert.equal(command, "corepack")
    assert.deepEqual(args, ["pnpm", "e2e", "tests/e2e/specs/first-record\\.spec\\.ts$"])
    assert.equal(options.env.AI_ENABLED, "false")
    assert.equal(options.env.E2E_KEEP_INFRA, "0")
    return { status: 3 }
  })
  assert.equal(code, 3)
  assert.throws(() => runBrowserJob({ mode: "enabled", files: ["--list"] }), /Invalid/)
})

test("only exact parents authorize file selection, macOS runs for native, shared and manual checks", () => {
  const pr = { pull_request: { base: { sha: "one" }, head: { sha: "two" } } }
  const diff = () => "scripts/e2e-ci.mjs\0.github/workflows/e2e.yml\0"
  const paths = changes("pull_request", pr, ["one", "two"], diff)
  assert.deepEqual(preflightOS(paths), ["ubuntu-latest"])
  assert.deepEqual(changes("push", { before: "one" }, ["one", "two"], diff), paths)
  assert.deepEqual(changes("push", { before: "different" }, ["one", "two"], diff), [])
  assert.deepEqual(changes("pull_request", pr, ["one", "three"], diff), [])
  assert.deepEqual(changes("workflow_dispatch", {}, [], diff), [])
  for (const values of [[], ["VERSION"], ["scripts/pre-push.mjs", ...paths], ["apps/instrument-interface/src/cli.mjs"]])
    assert.ok(preflightOS(values).includes("macos-latest"))
  assert.ok(canReuse("push", "refs/heads/main", paths))
  assert.ok(!canReuse("push", "refs/heads/main", [...paths, "VERSION"]))
  assert.ok(!canReuse("push", "refs/heads/main", []))
  assert.ok(!canReuse("workflow_dispatch", "refs/heads/main", paths))
  assert.ok(!canReuse("push", "refs/heads/feature", paths))
})

const head = "a".repeat(40)
const input = { tree: "b".repeat(40), parents: ["c".repeat(40), head], runner: ["ubuntu", "1", "x64", "v22"], docker: "29", images: "d".repeat(64) }
const proof = fingerprint(input)
test("browser receipts bind the tree, both parents, runner and cold image manifests", () => {
  assert.match(proof, /^[a-f0-9]{64}$/)
  for (const patch of [{ tree: head }, { parents: [head, ...input.parents] }, { parents: [head, head] }, { images: "e".repeat(64) }, { docker: "30" }, { runner: ["ubuntu", "2", "x64", "v22"] }])
    assert.notEqual(fingerprint({ ...input, ...patch }), proof)
  assert.equal(fingerprint({ ...input, runner: [undefined] }), "")
})

const repository = "example/platform"
const success = { status: "completed", conclusion: "success" }
const now = Date.now()
function receipt() {
  const run = {
    ...success,
    id: 12,
    run_number: 7,
    run_attempt: 1,
    head_sha: head,
    event: "pull_request",
    path: ".github/workflows/verification.yml",
    created_at: new Date(now - 120000).toISOString(),
    repository: { full_name: repository },
    head_repository: { full_name: repository },
  }
  const runs = { total_count: 1, workflow_runs: [run] }
  const expected = ["scope", "ci-gate", ...requiredSourceCI["e2e.yml"].map(name => `browser / ${name}`)]
  const jobs = expected.map(name => ({ ...success, name, head_sha: head, run_id: run.id, run_attempt: run.run_attempt, labels: ["ubuntu-latest"] }))
  jobs[1].steps = [{ ...success, name: `Verification receipt ${proof}` }]
  const current = { ...run }
  const request = async path => path.includes("workflows/") ? runs : path.endsWith("/runs/12") ? current : { total_count: jobs.length, jobs }
  return { runs, run, jobs, current, verify: () => findReceipt({ repository, head, proof, request, now, expected, unselected: ["docs"] }) }
}

test("only complete, latest, same-repository, successful browser evidence can be reused", async () => {
  assert.equal(await receipt().verify(), 12)
  const scoped = receipt()
  scoped.jobs.push({ ...scoped.jobs[0], name: "docs", conclusion: "skipped" })
  assert.equal(await scoped.verify(), 12)
  scoped.jobs.at(-1).name = "unexpected"
  assert.equal(await scoped.verify(), null)
  for (const mutate of [
    f => f.runs.total_count++,
    f => f.run.head_repository.full_name = "fork/platform",
    f => f.run.head_sha = input.tree,
    f => f.run.event = "push",
    f => f.run.path = "other.yml",
    f => f.run.created_at = new Date(now - 86400_000).toISOString(),
    f => f.current.run_attempt++,
    f => f.jobs.pop(),
    f => f.jobs[3].run_attempt++,
    f => f.jobs[1].head_sha = input.tree,
    f => f.jobs[0].labels.push("self-hosted"),
    f => f.jobs[2].conclusion = "skipped",
    f => f.jobs[1].steps[0].name = "Wrong digest",
    f => f.jobs[1].steps[0].conclusion = "skipped",
    (f) => {
      f.runs.workflow_runs.push({ ...f.run, run_number: 8, conclusion: "cancelled" })
      f.runs.total_count++
    },
  ]) {
    const fixture = receipt()
    mutate(fixture)
    assert.equal(await fixture.verify(), null)
  }
  const partial = requiredSourceCI["e2e.yml"].filter(name => !name.startsWith("chromium-")).map(name => ({ ...success, name }))
  assert.throws(() => verifySourceJobs(partial, requiredSourceCI["e2e.yml"]), /Required/)
})

test("browser gate rejects skipped and failed shards even on main", () => {
  const workflow = load(readFileSync(".github/workflows/e2e.yml", "utf8"))
  const command = workflow.jobs["browser-gate"].steps[0].run
  const gate = env => spawnSync("bash", ["-e", "-c", command], {
    env: { PREFLIGHT_RESULT: "success", BROWSER_RESULT: "success", REUSE: "false", GITHUB_EVENT_NAME: "push", GITHUB_REF: "refs/heads/main", ...env },
  }).status
  assert.equal(gate({}), 0)
  for (const env of [{ PREFLIGHT_RESULT: "failure" }, { BROWSER_RESULT: "skipped" }, { BROWSER_RESULT: "cancelled" }, { BROWSER_RESULT: "failure" }])
    assert.notEqual(gate(env), 0)
})

test("deployment cache leaves PR recovery rehearsals intact and separate from main cache writes", () => {
  const workflow = load(readFileSync(".github/workflows/single-lab-smoke.yml", "utf8"))
  const steps = workflow.jobs["deployment-smoke"].steps
  const bake = steps.find(step => step.uses?.startsWith("docker/bake-action@"))
  const services = Object.entries(load(readFileSync("deploy/single-lab/compose.yml", "utf8")).services)
  for (const [name, service] of services) {
    if (!service.build)
      continue
    assert.ok(bake.with.set.includes(`${name}.cache-from=type=gha,scope=smoke-${name}`))
    assert.ok(bake.with.set.includes(`github.event_name == 'push' && '${name}.cache-to=type=gha`))
  }
  for (const script of ["start.sh", "acceptance-test.sh", "backup.sh", "restore.sh", "managed-backup-smoke.sh", "upgrade.sh", "rollback.sh"]) {
    const step = steps.find(step => step.run?.includes(script))
    assert.equal(step.if, "inputs.warm != true", script)
  }
})

test("hosted browser ports stay below ephemeral ports and align with the isolated API", () => {
  const workflow = load(readFileSync(".github/workflows/e2e.yml", "utf8"))
  const { env } = workflow.jobs.chromium.steps.find(step => step.run === "node scripts/e2e-ci.mjs run")
  const compose = readFileSync("tests/e2e/compose.yml", "utf8")
  const api = readFileSync("tests/e2e/scripts/api-env.sh", "utf8")
  const ports = new Set()
  for (const [name, local, target] of [["POSTGRES", 55432, 5432], ["REDIS", 56379, 6379], ["STORAGE", 59200, 9200], ["CONSOLE", 59201, 9201]]) {
    const key = `E2E_${name}_PORT`
    const binding = `127.0.0.1:\${${key}:-${local}}`
    const port = Number(env[key])
    assert.ok(Number.isInteger(port) && port > 1024 && port < 32768)
    assert.ok(!ports.has(port))
    ports.add(port)
    assert.ok(compose.includes(`${binding}:${target}`))
    if (name !== "CONSOLE")
      assert.ok(api.includes(binding))
  }
})
