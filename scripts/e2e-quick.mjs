import { execFileSync, spawnSync } from "node:child_process"
import { existsSync } from "node:fs"
import { resolve } from "node:path"
import { fileURLToPath } from "node:url"
import { parseArgs } from "node:util"
import { aiIndependentSpecs, profileSpecs, runBrowserMatrix } from "./e2e-matrix.mjs"

const fileFor = name => `tests/e2e/specs/${name}.spec.ts`
const isSpec = path => /^tests\/e2e\/specs\/[\w-]+\.spec\.ts$/.test(path)
const workSpecs = ["project-work", "project-work-usability", "my-work", "meeting-action-plan", "meeting-continuity", "organization-research-overview", "meetings", "home-projects"]
const areas = [
  [/^apps\/web\/src\/views\/project-protocols\/my\.vue$/, ["my-protocols", "my-protocol-filters"]],
  [/^apps\/web\/src\/views\/project\/(?:protocols|modules\/project-protocol-list)\.vue$/, ["project-protocol-toolbar", "protocol-description", "protocol-rating"]],
  [/^apps\/web\/src\/views\/home\/(?:index|components\/(?:continue-work|project-workspaces|pinned-items|pinned-manage-modal))\.vue$/, ["home-projects", "my-work", "workspace-shortcuts"]],
  [/^apps\/web\/src\/views\/home\/components\/(?:work-calendar|personal-event-editor)\.vue$/, ["work-calendar", "my-work", "home-projects"]],
  [/^apps\/web\/src\/views\/research-documents\/(?:index|document-list|document-calendar|project-workspace)\.vue$/, ["document-list-layout", "document-browsing", "document-locations", "document-ux", "research-documents"]],
  [/^apps\/web\/src\/views\/project-work\//, [...workSpecs, "work-gantt"]],
  [/^apps\/web\/src\/views\/meetings\//, [...workSpecs, "meeting-booking", "meeting-room-timeline", "meeting-speakers"]],
  [/^apps\/web\/src\/views\/project\/navigation-(?:layout|editor)\.vue$/, ["project-navigation", "organization-routing", "home-projects"]],
  [/^apps\/web\/src\/views\/home\/my-work\.vue$/, [...workSpecs, "work-calendar"]],
]

// No selection means run everything. Never drop an unclassified path from a mixed change.
export function selectBrowserSpecs(paths, exists = existsSync) {
  const specs = new Set()
  for (const path of paths) {
    if (["CHANGELOG.md", "CHANGELOG.zh-CN.md"].includes(path))
      continue
    if (isSpec(path)) {
      specs.add(path)
      continue
    }
    const area = areas.find(([pattern]) => pattern.test(path))
    if (!area)
      return []
    area[1].forEach(name => specs.add(fileFor(name)))
  }
  const files = [...specs].sort()
  return files.length <= 12 && files.every(path => exists(path)) ? files : []
}

function changedFiles() {
  const git = args => execFileSync("git", args, { encoding: "utf8" }).split("\0").filter(Boolean)
  const base = git(["merge-base", "HEAD", "origin/main"])[0].trim()
  return [...new Set([
    ...git(["diff", "--name-only", "--no-renames", "-z", base]),
    ...git(["ls-files", "-z", "--others", "--exclude-standard"]),
  ])]
}

// Only the file selection is shared with CI. Local runs never provide hosted evidence.
export function quickPlan(paths) {
  if (paths.length === 0)
    return { kind: "clean", runs: [] }
  const files = selectBrowserSpecs(paths)
  if (!files.length)
    return { kind: "full" }
  const runs = []
  const community = files.filter(file => !profileSpecs.has(file))
  if (community.length)
    runs.push({ mode: "enabled", files: community })
  const withoutAI = community.filter(file => aiIndependentSpecs.includes(file))
  if (withoutAI.length)
    runs.push({ mode: "disabled", files: withoutAI })
  for (const mode of ["single_organization", "single_lab"]) {
    const applicable = files.filter(file => profileSpecs.get(file)?.includes(mode))
    if (applicable.length)
      runs.push({ mode, files: applicable })
  }
  return { kind: "focused", runs }
}

export function quickRun(plan, run = spawnSync, env = process.env) {
  const environment = { ...env, E2E_LOCAL_QUICK: "1" }
  if (plan.kind === "full")
    return runBrowserMatrix(run, environment)
  for (const { mode, files } of plan.runs) {
    const result = run("corepack", ["pnpm", "e2e", ...files, "--max-failures=1", "--retries=0"], {
      stdio: "inherit",
      env: {
        ...environment,
        AI_ENABLED: String(mode === "enabled"),
        E2E_DEPLOYMENT_MODE: mode.startsWith("single_") ? mode : "community",
        E2E_KEEP_INFRA: "0",
        E2E_OUTPUT_DIR: `test-results/quick-${mode}`,
        E2E_HTML_REPORT_DIR: `playwright-report/quick-${mode}`,
      },
    })
    if (result.error)
      throw result.error
    if (result.status !== 0)
      return result.status ?? 1
  }
  return 0
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  process.chdir(fileURLToPath(new URL("../", import.meta.url)))
  const { values, positionals } = parseArgs({ options: { plan: { type: "boolean" } }, allowPositionals: true })
  const plan = quickPlan(positionals.length ? positionals : changedFiles())
  console.log(JSON.stringify(plan, null, 2))
  if (!values.plan)
    process.exitCode = quickRun(plan)
}
