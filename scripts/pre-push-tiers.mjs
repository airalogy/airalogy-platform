import { createHash } from "node:crypto"
import { appendFileSync } from "node:fs"
import { resolve } from "node:path"
import { fileURLToPath } from "node:url"
import { browserInputs, canReuse, checkoutContext, environmentProof, findReceipt, output, planBrowsers, preflightOS, request } from "./e2e-ci.mjs"
import { requiredSourceCI } from "./release-ci.mjs"

export const workflows = {
  frontend: "frontend-lint",
  backend: "backend-smoke",
  integration: "research-integration",
  docs: "docs",
  compute: "compute-runner",
  gateway: "instrument-gateway",
  native: "instrument-interface",
  tools: "ci-preflight",
  network: "network-preflight",
  deploy: "single-lab-smoke",
  browser: "e2e",
}
const all = Object.keys(workflows)

// Only narrow known changes. Git provides both sides of renames; never take
// file names, suite names or a "passed" flag from a PR-supplied artifact.
function affected(file) {
  if (/^(?:docs\/|(?:README|CHANGELOG)(?:\.zh-CN)?\.md$|AGENTS\.md$)/.test(file))
    return ["docs"]
  if (/^apps\/web\/src\/|^tests\/e2e\/specs\/[\w-]+\.spec\.ts$/.test(file))
    return ["frontend", "browser"]
  if (/^packages\/(?:components|composables|shared|masterbrain-vue|masterbrain-client)\/src\//.test(file))
    return ["frontend", "browser"]
  if (/^packages\/masterbrain(?:\/(?:src|tests)\/|-client\/schema\/)/.test(file))
    return ["frontend", "backend", "integration", "browser"]
  if (/^apps\/api\/(?:app|tests)\//.test(file)) {
    if (/auth|permission|security|migration|config|settings|startup|executor|main\.py/i.test(file))
      return all
    const suites = ["backend", "integration", "browser"]
    if (file.includes("instrument"))
      suites.push("gateway", "native")
    if (file.includes("compute"))
      suites.push("compute")
    if (file.includes("aira_skills"))
      suites.push("frontend")
    return suites
  }
  if (file.startsWith("apps/compute-runner/"))
    return ["compute", "integration"]
  if (/^apps\/instrument-(?:gateway|interface)\//.test(file))
    return ["gateway", "native", "integration", "tools"]
  return all
}

export function selectSuites(paths) {
  if (!paths.length || paths.length > 300)
    return [...all]
  const selected = new Set(paths.flatMap(affected))
  return all.filter(id => selected.has(id))
}

export function requiredJobs(suites, paths) {
  const jobs = ["scope", "ci-gate"]
  for (const id of suites) {
    let names = requiredSourceCI[`${workflows[id]}.yml`]
    if (id === "tools")
      names = ["platforms", ...preflightOS(paths).map(os => `check (${os})`)]
    if (id === "network")
      names = ["regression"]
    if (id === "deploy")
      names = ["deployment-smoke"]
    if (id === "browser") {
      const { matrix } = planBrowsers(paths)
      names = ["preflight", ...matrix.include.map(job => `chromium-${job.mode}-${job.shard}-of-${job.total}`), "browser-gate"]
    }
    jobs.push(...names.map(name => `${id} / ${name}`))
  }
  return jobs
}

export function mainPlan(paths, selected, reused) {
  // Release evidence must come from the nine standalone trusted workflows.
  // They run on version/runtime pushes and are also dispatchable by exact tag.
  if (paths.includes("VERSION") || paths.includes(".node-version"))
    return { suites: ["network", "deploy"], warm: false }
  if (!reused)
    return { suites: selected, warm: false }
  const warm = paths.some(file => /(?:Dockerfile|package\.json|uv\.lock|pyproject\.toml|requirements[^/]*|\.dockerignore|pnpm-(?:lock|workspace)\.yaml|single-lab-smoke\.yml)$|^(?:patches\/|deploy\/(?:object-storage\/|single-lab\/compose\.yml)|scripts\/check-(?:image-availability|node-runtime))/.test(file))
  return { suites: warm ? ["deploy"] : [], warm }
}

export async function planVerification({ event, paths, tree, parents }, env = process.env) {
  const main = event === "push" && env.GITHUB_REF === "refs/heads/main"
  const selected = selectSuites(event === "pull_request" || main ? paths : [])
  let proof = ""
  let reused = null
  if ((event === "pull_request" || canReuse(event, env.GITHUB_REF, paths)) && parents.length === 2) {
    const expected = requiredJobs(selected, paths)
    const unselected = all.filter(id => !selected.includes(id))
    const images = selected.some(id => ["deploy", "browser", "integration"].includes(id))
      ? await browserInputs()
      : createHash("sha256").update("no containers").digest("hex")
    const digest = environmentProof(tree, parents, images)
    if (digest)
      proof = createHash("sha256").update(JSON.stringify([digest, expected])).digest("hex")
    if (main && proof) {
      try {
        reused = await findReceipt({ repository: env.GITHUB_REPOSITORY, head: parents[1], proof, expected, unselected, request })
      }
      catch {
        console.warn("Could not verify PR evidence. Repeating affected suites.")
      }
    }
  }
  const plan = main ? mainPlan(paths, selected, reused) : { suites: selected, warm: false }
  return { ...plan, proof, reused }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const { suites, proof, reused, warm } = await planVerification(checkoutContext())
  const summary = [
    reused ? `Verified PR run ${reused} (same tree, parents, inputs and test inventory).` : "No PR results reused.",
    `Checks: version, privacy${suites.length ? `, ${suites.join(", ")}` : ""}.`,
    warm ? "Deployment job only seeds main build caches." : "",
  ].filter(Boolean).join("\n\n")
  console.log(summary)
  appendFileSync(process.env.GITHUB_STEP_SUMMARY, `${summary}\n`)
  output("suites", JSON.stringify(suites))
  output("proof", proof)
  output("warm", warm)
  output("reused", reused || "")
}
