import { execFileSync, spawnSync } from "node:child_process"
import { createHash } from "node:crypto"
import { appendFileSync, readdirSync, readFileSync } from "node:fs"
import { resolve } from "node:path"
import { fileURLToPath } from "node:url"
import { checkImageAvailability, checkStorageSourceAvailability, externalBuildInputs } from "./check-image-availability.mjs"
import { aiIndependentSpecs, profileFiles, shardCounts } from "./e2e-matrix.mjs"
import { quickPlan } from "./e2e-quick.mjs"
import { verifySourceJobs } from "./release-ci.mjs"

const prefix = "tests/e2e/specs/"
const isSpec = file => /^tests\/e2e\/specs\/(?:[\w-]+\/)*[\w-]+\.spec\.ts$/.test(file)
const singleModes = ["single_lab", "single_organization"]

export function inventory() {
  const files = readdirSync(prefix, { recursive: true })
    .filter(name => /\.(?:test|spec)\.[cm]?[jt]sx?$/i.test(name))
    .map(name => prefix + name)
    .sort()
  if (files.length < shardCounts.enabled || !files.every(isSpec) || !aiIndependentSpecs.every(file => files.includes(file)))
    throw new Error("Unexpected Playwright inventory. Check spec names and AI-disabled coverage.")
  return files
}

export function timings() {
  const data = readFileSync(new URL("./e2e-timings.txt", import.meta.url), "utf8")
  return new Map(data.trim().split("\n").filter(line => !line.startsWith("#")).map((line) => {
    const [name, ...values] = line.trim().split(/\s+/)
    if (!isSpec(prefix + name) || ![1, 2].includes(values.length) || !values.every(value => /^[1-9]\d{0,4}$/.test(value)))
      throw new Error("Invalid browser timing entry")
    return [prefix + name, { enabled: Number(values[0]), disabled: Number(values[1]) }]
  }))
}

// New specs get a conservative weight. Only the inventory determines membership.
export function planBrowsers(paths, weights = timings()) {
  const files = inventory()
  const selected = quickPlan(paths.length > 300 ? [] : paths)
  const focused = selected.kind === "focused" && selected.runs.every(run => run.files.every(file => files.includes(file)))
  const runs = focused ? selected.runs : [{ mode: "enabled", files }, { mode: "disabled", files: aiIndependentSpecs }]
  if (focused) {
    // Exercise real sign-in and project creation even for a one-file change.
    const smoke = `${prefix}create-project.spec.ts`
    if (!files.includes(smoke))
      throw new Error("Missing core browser smoke spec")
    const community = runs.find(run => run.mode === "enabled")
    if (!community)
      runs.push({ mode: "enabled", files: [smoke] })
    else if (!community.files.includes(smoke))
      community.files.push(smoke)
  }
  else {
    for (const mode of singleModes) {
      const applicable = profileFiles(mode)
      if (applicable.length < shardCounts[mode] || applicable.some(file => !files.includes(file)))
        throw new Error("Invalid deployment profile browser inventory")
      runs.push({ mode, files: applicable })
    }
  }
  const include = runs.flatMap(({ mode, files }) => {
    const seconds = file => weights.get(file)?.[mode] || 90
    const duration = files.reduce((sum, file) => sum + seconds(file), 0)
    const total = focused ? Math.min(files.length, 4, Math.ceil(duration / 360)) : shardCounts[mode]
    const jobs = Array.from({ length: total }, (_, i) => ({ mode, shard: i + 1, total, files: [], seconds: 0 }))
    for (const file of [...files].sort((a, b) => seconds(b) - seconds(a))) {
      const job = jobs.reduce((a, b) => a.seconds <= b.seconds ? a : b)
      job.files.push(file)
      job.seconds += seconds(file)
    }
    return jobs
  })
  return { scope: focused ? "focused" : "full", matrix: { include } }
}

export function runBrowserJob({ mode, files, shard, total }, run = spawnSync) {
  if (!["enabled", "disabled", ...singleModes].includes(mode) || !files.length || !files.every(isSpec))
    throw new Error("Invalid browser job")
  // Playwright file arguments are regexes matched against absolute paths.
  const filters = files.map(file => `${file.replaceAll(".", "\\.")}$`)
  const suffix = [mode, shard, "of", total].join("-")
  const result = run("corepack", ["pnpm", "e2e", ...filters], {
    stdio: "inherit",
    env: {
      ...process.env,
      AI_ENABLED: String(mode === "enabled"),
      E2E_DEPLOYMENT_MODE: singleModes.includes(mode) ? mode : "community",
      E2E_KEEP_INFRA: "0",
      E2E_OUTPUT_DIR: `test-results/ai-${suffix}`,
      E2E_HTML_REPORT_DIR: `playwright-report/ai-${suffix}`,
    },
  })
  if (result.error)
    throw result.error
  return result.status ?? 1
}

const git = (...args) => execFileSync("git", args, { encoding: "utf8", maxBuffer: 16 * 1024 * 1024 }).trimEnd()

export function changes(event, payload, parents, diff) {
  const [base, head] = parents
  const pr = payload.pull_request
  const valid = event === "pull_request"
    ? parents.length === 2 && pr?.base.sha === base && pr?.head.sha === head
    : event === "push" && payload.before === base
  if (valid && base) {
    try {
      return diff().split("\0").filter(Boolean)
    }
    catch {
      console.warn("No reliable change list. Running the complete checks.")
    }
  }
  return []
}

export function fingerprint({ tree, parents, images, runner, docker }) {
  if (parents.length !== 2 || ![tree, ...parents].every(sha => /^[a-f0-9]{40}$/.test(sha))
    || !/^[a-f0-9]{64}$/.test(images) || !runner?.length || runner.some(value => !value) || !docker) {
    return ""
  }
  return createHash("sha256").update(JSON.stringify([tree, parents, images, runner, docker])).digest("hex")
}

function passed(value) {
  return value.status === "completed" && value.conclusion === "success"
}

// Only trust GitHub's run and step metadata. Never fetch or execute PR artifacts.
export async function findReceipt({ repository, head, proof, request, expected, unselected, now = Date.now() }) {
  if (!/^[a-f0-9]{64}$/.test(proof) || !/^[a-f0-9]{40}$/.test(head))
    return null
  const api = `/repos/${repository}/actions`
  const data = await request(`${api}/workflows/verification.yml/runs?event=pull_request&head_sha=${head}&per_page=100`)
  if (!data.total_count || data.total_count !== data.workflow_runs.length)
    return null
  const [run] = data.workflow_runs.sort((a, b) => b.run_number - a.run_number || b.run_attempt - a.run_attempt)
  const age = now - Date.parse(run.created_at)
  if (!passed(run) || run.head_sha !== head || run.event !== "pull_request"
    || run.repository?.full_name !== repository || run.head_repository?.full_name !== repository
    || run.path !== ".github/workflows/verification.yml" || !(age >= 0 && age < 6 * 3600_000)
    || !Number.isSafeInteger(run.id) || !Number.isSafeInteger(run.run_attempt)) {
    return null
  }
  const attempt = `${api}/runs/${run.id}/attempts/${run.run_attempt}`
  const { jobs, total_count: count } = await request(`${attempt}/jobs?per_page=100`)
  if (!count || jobs.length !== count || jobs.some(job => job.head_sha !== head || job.run_id !== run.id || job.run_attempt !== run.run_attempt))
    return null
  const active = jobs.filter(job => job.conclusion !== "skipped")
  if (active.length !== expected.length || active.some(job => !job.labels?.some(label => ["ubuntu-latest", "macos-latest"].includes(label)))
    || jobs.some(job => job.conclusion === "skipped" && (!unselected.includes(job.name) || job.status !== "completed"))) {
    return null
  }
  try {
    verifySourceJobs(active, expected)
  }
  catch {
    return null
  }
  const gate = active.find(job => job.name === "ci-gate")
  if (!gate?.steps?.some(step => passed(step) && step.name === `Verification receipt ${proof}`))
    return null
  // A rerun or cancellation during verification invalidates this snapshot.
  const current = await request(`${api}/runs/${run.id}`)
  return passed(current) && current.run_attempt === run.run_attempt && current.head_sha === head ? run.id : null
}

export async function request(path) {
  const response = await fetch(process.env.GITHUB_API_URL + path, {
    headers: { Authorization: `Bearer ${process.env.GH_TOKEN}` },
    signal: AbortSignal.timeout(8000),
    redirect: "error",
  })
  if (!response.ok)
    throw new Error(`GitHub API status ${response.status}`)
  return response.json()
}

export function preflightOS(paths) {
  // Only omit macOS for known Linux-only automation. Unknowns and releases run both.
  const linux = /^(?:\.github\/workflows\/(?:single-lab-smoke|e2e|backend-smoke|research-integration)\.yml|scripts\/(?:e2e-ci(?:\.test)?\.mjs|e2e-timings\.txt)|CHANGELOG(?:\.zh-CN)?\.md)$/
  return paths.length && paths.every(file => linux.test(file)) ? ["ubuntu-latest"] : ["ubuntu-latest", "macos-latest"]
}

export function output(name, value) {
  appendFileSync(process.env.GITHUB_OUTPUT, `${name}=${value}\n`)
}

export function canReuse(event, ref, paths) {
  return event === "push" && ref === "refs/heads/main" && paths.length > 0 && !paths.includes("VERSION") && !paths.includes(".node-version")
}

export function checkoutContext() {
  const event = process.env.GITHUB_EVENT_NAME
  const payload = JSON.parse(readFileSync(process.env.GITHUB_EVENT_PATH, "utf8"))
  const [tree, ...parents] = git("show", "-s", "--format=%T %P", "HEAD").split(" ")
  const paths = changes(event, payload, parents, () => git("diff", "--no-renames", "--name-only", "-z", "HEAD^1", "HEAD"))
  return { paths, event, tree, parents }
}

export async function browserInputs() {
  const dockerfile = readFileSync("apps/api/postgresql.Dockerfile", "utf8")
  const version = /^ARG POSTGRES_IMAGE_VERSION=([\d.]+)$/m.exec(dockerfile)?.[1]
  if (!version)
    throw new Error("Update the PostgreSQL image preflight for the new base")
  const images = checkImageAvailability([...externalBuildInputs(), `postgres:${version}-bookworm`])
  await checkStorageSourceAvailability()
  return images
}

export function environmentProof(tree, parents, images) {
  const runner = [process.env.ImageOS, process.env.ImageVersion, process.arch, process.version]
  const docker = execFileSync("docker", ["version", "--format", "{{.Server.Version}}"], { encoding: "utf8" }).trim()
  return fingerprint({ tree, parents, images, runner, docker })
}

async function plan(osOnly) {
  const { paths } = checkoutContext()
  if (osOnly) {
    output("os", JSON.stringify(preflightOS(paths)))
    return
  }

  await browserInputs()
  const { matrix, scope } = planBrowsers(paths)
  const note = `Running ${scope} Browser E2E in ${matrix.include.length} jobs`
  console.log(note)
  appendFileSync(process.env.GITHUB_STEP_SUMMARY, `${note}\n`)
  output("matrix", JSON.stringify(matrix))
  output("scope", scope)
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  if (process.argv[2] === "run")
    process.exitCode = runBrowserJob(JSON.parse(process.env.BROWSER_JOB))
  else if (["plan", "os"].includes(process.argv[2]))
    await plan(process.argv[2] === "os")
  else
    throw new Error("Expected plan, run or os")
}
