/* eslint-disable test/no-import-node-test */
import assert from "node:assert/strict"
import { execFileSync } from "node:child_process"
import { copyFile, mkdir, mkdtemp, rm, writeFile } from "node:fs/promises"
import { tmpdir } from "node:os"
import { delimiter, join } from "node:path"
import process from "node:process"
import test from "node:test"
import { computeTestImage } from "./compute-runner-integration.mjs"
import { aiIndependentSpecs, browserModes, profileFiles, runBrowserMatrix } from "./e2e-matrix.mjs"

import "./e2e-ci.test.mjs"
import "./e2e-quick.test.mjs"

test("full browser acceptance starts real AI-on and AI-off instances with separate artifacts", () => {
  const calls = []
  const status = runBrowserMatrix((...args) => {
    calls.push(args)
    return { status: 0 }
  }, { AI_ENABLED: "inherited-must-not-win", E2E_KEEP_INFRA: "1", PRESERVED: "value" })
  assert.equal(status, 0)
  assert.equal(calls.length, 4)
  for (const [index, [command, args, options]] of calls.entries()) {
    assert.equal(command, "corepack")
    const profile = ["community", "community", "single_lab", "single_organization"][index]
    assert.equal(options.env.E2E_DEPLOYMENT_MODE, profile)
    assert.deepEqual(args, ["pnpm", "e2e", ...(index > 1 ? profileFiles(profile) : index ? aiIndependentSpecs : [])])
    assert.equal(options.env.AI_ENABLED, index ? "false" : "true")
    assert.equal(options.env.E2E_KEEP_INFRA, "0")
    assert.equal(options.env.PRESERVED, "value")
    assert.equal(options.stdio, "inherit")
  }
  assert.notEqual(calls[0][2].env.E2E_OUTPUT_DIR, calls[1][2].env.E2E_OUTPUT_DIR)
  assert.notEqual(calls[0][2].env.E2E_HTML_REPORT_DIR, calls[1][2].env.E2E_HTML_REPORT_DIR)
  for (const feature of ["scenario-kits", "first-record", "analysis-protocol-drafts", "analysis-publication", "project-analysis", "workflow-assets", "workflow-project-analysis"])
    assert.ok(aiIndependentSpecs.includes(`tests/e2e/specs/${feature}.spec.ts`))
})

test("browser matrix never hides failure or launches another instance after a failed gate", () => {
  for (const failedMode of [0, 1, 2, 3]) {
    let calls = 0
    const status = runBrowserMatrix(() => ({ status: calls++ === failedMode ? 9 : 0 }), {})
    assert.equal(status, 9)
    assert.equal(calls, failedMode + 1)
  }
  assert.equal(runBrowserMatrix(() => ({ status: null, signal: "SIGTERM" }), {}), 1)
  assert.throws(() => runBrowserMatrix(() => ({ error: new Error("could not start") }), {}), /could not start/)
})

test("hosted shards use the same complete test selection and isolate capability artifacts", () => {
  for (const mode of ["enabled", "disabled"]) {
    const calls = []
    assert.equal(runBrowserMatrix((...args) => {
      calls.push(args)
      return { status: 0 }
    }, {}, { mode, shard: "2/4" }), 0)
    assert.equal(calls.length, 1)
    assert.deepEqual(calls[0][1], ["pnpm", "e2e", ...(mode === "enabled" ? [] : aiIndependentSpecs), "--shard=2/4"])
    assert.equal(calls[0][2].env.AI_ENABLED, String(mode === "enabled"))
    assert.equal(calls[0][2].env.E2E_OUTPUT_DIR, `test-results/ai-${mode}-2-of-4`)
    assert.equal(calls[0][2].env.E2E_KEEP_INFRA, "0")
  }
  for (const options of [{ mode: "off" }, { shard: "1/4" }, { mode: "enabled", shard: "0/4" }, { mode: "enabled", shard: "5/4" }, { mode: "enabled", shard: "1/99" }])
    assert.throws(() => browserModes(options))
  for (const feature of ["record-import", "client-assigner-export"])
    assert.ok(aiIndependentSpecs.includes(`tests/e2e/specs/${feature}.spec.ts`))
})

test("E2E wrapper preserves exact test filters with or without pnpm's separator", async (t) => {
  const root = await mkdtemp(join(tmpdir(), "platform-e2e-wrapper-"))
  t.after(() => rm(root, { recursive: true, force: true }))
  const script = join(root, "repository/tests/e2e/scripts/run.sh")
  const bin = join(root, "bin")
  await mkdir(join(root, "repository/tests/e2e/scripts"), { recursive: true })
  await mkdir(bin)
  await copyFile(new URL("../tests/e2e/scripts/run.sh", import.meta.url), script)
  // No Docker, browser or project data: record only the final forwarded arguments.
  await writeFile(join(bin, "docker"), "#!/usr/bin/env bash\nexit 0\n", { mode: 0o755 })
  await writeFile(join(bin, "node"), "#!/usr/bin/env bash\nexit 0\n", { mode: 0o755 })
  await writeFile(join(bin, "corepack"), "#!/usr/bin/env bash\nprintf '%s\\n' \"$@\"\n", { mode: 0o755 })
  for (const selected of [[], ["tests/e2e/specs/instrument-exploration.spec.ts"], ["--grep", "selected scenario", "--project", "chromium-owner"]]) {
    for (const prefix of [[], ["--"]]) {
      const output = execFileSync("bash", [script, ...prefix, ...selected], {
        encoding: "utf8",
        env: { ...process.env, PATH: `${bin}${delimiter}${process.env.PATH}` },
      })
      assert.deepEqual(output.trimEnd().split("\n"), ["pnpm", "exec", "playwright", "test", ...selected])
    }
  }
})

test("research wrapper pins real execution and preserves exact pytest arguments", async (t) => {
  const root = await mkdtemp(join(tmpdir(), "platform-research-wrapper-"))
  t.after(() => rm(root, { recursive: true, force: true }))
  const scripts = join(root, "repository/scripts")
  const bin = join(root, "bin")
  await mkdir(scripts, { recursive: true })
  await mkdir(bin)
  for (const file of ["research-integration.mjs", "compute-runner-integration.mjs"])
    await copyFile(new URL(file, import.meta.url), join(scripts, file))
  // Transport-only wrapper test: no container or application service is opened.
  await writeFile(join(bin, "docker"), "#!/bin/sh\nexit 0\n", { mode: 0o755 })
  await writeFile(join(bin, "bash"), `#!/usr/bin/env node
process.stdout.write(JSON.stringify({args:process.argv.slice(2), engine:process.env.COMPUTE_ENGINE_TEST, image:process.env.COMPUTE_TEST_IMAGE, helper:process.env.COMPUTE_TEST_HELPER_IMAGE, backend:process.env.COMPUTE_TEST_BACKEND}))
`, { mode: 0o755 })
  for (const selected of [[], ["-q", "--tb=short"], ["-k", "generated_source or approval"]]) {
    for (const prefix of [[], ["--"]]) {
      const output = execFileSync(process.execPath, [join(scripts, "research-integration.mjs"), ...prefix, ...selected], {
        encoding: "utf8",
        env: { ...process.env, PATH: `${bin}${delimiter}${process.env.PATH}`, COMPUTE_ENGINE_TEST: "0", COMPUTE_TEST_IMAGE: "must-not-use:latest" },
      })
      assert.deepEqual(JSON.parse(output), {
        args: ["tests/e2e/scripts/research-integration.sh", ...selected],
        engine: "1",
        image: computeTestImage,
        helper: computeTestImage,
        backend: "docker",
      })
    }
  }
})
