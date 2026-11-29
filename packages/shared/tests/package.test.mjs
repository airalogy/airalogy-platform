/* eslint-disable test/no-import-node-test */
import assert from "node:assert/strict"
import { execFileSync } from "node:child_process"
import { existsSync } from "node:fs"
import { mkdir, mkdtemp, readdir, readFile, rm, symlink, writeFile } from "node:fs/promises"
import { createRequire } from "node:module"
import { tmpdir } from "node:os"
import { dirname, join } from "node:path"
import process from "node:process"
import test from "node:test"
import { fileURLToPath } from "node:url"

const require = createRequire(import.meta.url)
const packageDir = fileURLToPath(new URL("../", import.meta.url))

test("the packed public entry points work outside the workspace", async (t) => {
  const consumer = await mkdtemp(join(tmpdir(), "airalogy-shared-consumer-"))
  t.after(() => rm(consumer, { recursive: true, force: true }))
  const modules = join(consumer, "node_modules")
  const installed = join(modules, "@airalogy/shared")
  await mkdir(installed, { recursive: true })
  execFileSync("pnpm", ["pack", "--pack-destination", consumer], { cwd: packageDir })
  const archive = (await readdir(consumer)).find(name => name.endsWith(".tgz"))
  execFileSync("tar", ["-xzf", join(consumer, archive), "--strip-components=1", "-C", installed])
  const manifest = JSON.parse(await readFile(join(installed, "package.json"), "utf8"))

  for (const version of Object.values({ ...manifest.dependencies, ...manifest.peerDependencies })) {
    assert.doesNotMatch(version, /^(catalog|workspace):/)
  }

  // Use the installed dependency versions offline. The consumer has no workspace path aliases.
  for (const name of new Set([...Object.keys(manifest.dependencies), ...Object.keys(manifest.peerDependencies), "vite", "@types/node"])) {
    const source = require.resolve.paths(name).map(path => join(path, name)).find(existsSync)
    assert.ok(source, name)
    await mkdir(dirname(join(modules, name)), { recursive: true })
    await symlink(source, join(modules, name), "dir")
  }
  // VueUse exposes the Web Bluetooth API in its browser declarations.
  const vueUse = createRequire(require.resolve("@vueuse/core"))
  const bluetooth = dirname(vueUse.resolve("@types/web-bluetooth/package.json"))
  await symlink(bluetooth, join(modules, "@types/web-bluetooth"), "dir")
  for (const targets of Object.values(manifest.exports)) {
    assert.ok(existsSync(join(installed, targets.types)), targets.types)
    assert.ok(existsSync(join(installed, targets.import)), targets.import)
  }
  await writeFile(join(consumer, "consumer.mjs"), `
    import assert from "node:assert/strict"
    import { formatDate } from "@airalogy/shared"
    import { defaultTabsProps } from "@airalogy/shared/constants"
    import { ChatType } from "@airalogy/shared/enum"
    import { formatDate as formatUtility } from "@airalogy/shared/utils"
    import { airaSkillPath } from "@airalogy/shared/utils/aira-skills"
    import { createMarkdownRenderer } from "@airalogy/shared/unified"

    assert.equal(formatDate, formatUtility)
    assert.equal(typeof defaultTabsProps, "object")
    assert.equal(ChatType.NORMAL, 1)
    assert.match(airaSkillPath("activity-review"), /activity-review/)
    const renderer = createMarkdownRenderer()
    const tree = await renderer.run(renderer.parse("# Heading"))
    assert.equal(tree.children[0].tagName, "h1")
  `)
  execFileSync(process.execPath, ["consumer.mjs"], { cwd: consumer })

  await writeFile(join(consumer, "consumer.ts"), `
    import { ChatType, type ProtocolModels } from "@airalogy/shared"
    import { formatDate } from "@airalogy/shared/utils"
    import { airaSkillPath, chatEntries, type AiraChatSkill } from "@airalogy/shared/utils/aira-skills"
    import { createMarkdownRenderer } from "@airalogy/shared/unified"
    const title: string = formatDate(new Date())
    const kind: ChatType = ChatType.NORMAL
    const value: AiraChatSkill = chatEntries("workspace", false)[0].id
    declare const protocol: ProtocolModels.ProtocolInfo
    airaSkillPath(value)
    createMarkdownRenderer().parse(protocol.aimd)
    // @ts-expect-error Unknown skill IDs must still be rejected after packing.
    airaSkillPath("missing-skill")
    // @ts-expect-error The public Protocol model is typed.
    const invalid: number = protocol.aimd
  `)
  execFileSync(process.execPath, [
    require.resolve("typescript/bin/tsc"),
    "--noEmit",
    "--strict",
    "--target",
    "esnext",
    "--module",
    "esnext",
    "--moduleResolution",
    "bundler",
    "--types",
    "vite/client,node,web-bluetooth",
    "consumer.ts",
  ], { cwd: consumer, stdio: "inherit" })
})
