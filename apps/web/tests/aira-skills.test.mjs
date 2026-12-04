/* eslint-disable test/no-import-node-test */
import assert from "node:assert/strict"
import { Buffer } from "node:buffer"
import { createRequire } from "node:module"
import test from "node:test"
import { fileURLToPath } from "node:url"

const require = createRequire(import.meta.url)
const { build } = createRequire(require.resolve("vite/package.json"))("esbuild")
const source = fileURLToPath(new URL("../src/utils/aira-chat-actions.ts", import.meta.url))
const paths = fileURLToPath(new URL("../../../packages/shared/src/utils/aira-skills.ts", import.meta.url))
const catalog = require("../../../apps/api/app/aira_skills.json")

const { outputFiles } = await build({
  stdin: { resolveDir: fileURLToPath(new URL(".", import.meta.url)), contents: `export * from ${JSON.stringify(source)}; export * from ${JSON.stringify(paths)}` },
  alias: { "@airalogy/shared/utils/aira-skills": paths },
  bundle: true,
  write: false,
  format: "esm",
})
const { airaSkillPath, chatActions, chatSkillEndpoint, defaultHeatmap, matchChatAction, needsSkillSelection, teamHeatmap } = await import(`data:text/javascript;base64,${Buffer.from(outputFiles[0].contents).toString("base64")}`)

test("scene actions expose exactly the registered conversational entries", () => {
  for (const scene of ["workspace", "project"]) {
    assert.deepEqual(chatActions(scene, true).map(a => a.id).sort(), Object.entries(catalog).filter(([, s]) => s.chat_entry && s.scenes.includes(scene)).map(([id]) => id).sort())
    assert.deepEqual(chatActions(scene, false).map(a => a.id), ["activity-review", "activity-heatmap"])
  }
})

test("explicit review and task requests route while questions about a task stay in chat", () => {
  const actions = chatActions("workspace", true)
  for (const text of ["请帮我起草一份研究任务", "Create a new research task for comparing delivery estimates"])
    assert.equal(matchChatAction(text, actions), "research-task-draft")
  for (const text of ["回顾我这周的工作", "How am I doing at work?", "我最近七天做了什么"])
    assert.equal(matchChatAction(text, actions), "activity-review")
  for (const text of ["项目最近的进展", "请问，怎样整理本周进展？", "How should I summarize my progress this week?", "How do I create a research task?", "请起草一份本周会议纪要"])
    assert.equal(matchChatAction(text, actions), undefined)
  assert.equal(needsSkillSelection("帮我梳理一下这几天手头的事"), true)
  assert.equal(needsSkillSelection("What is a Record?"), false)
})

test("project authoring only routes in an eligible scene and a review mentioned inside a draft is not a second request", () => {
  const project = chatActions("project", true)
  const workspace = chatActions("workspace", true)
  for (const text of ["请帮我起草实验方案", "Draft a protocol for archiving last week's work"]) {
    assert.equal(matchChatAction(text, project), "protocol-draft")
    assert.notEqual(matchChatAction(text, workspace), "protocol-draft")
  }
  assert.equal(matchChatAction("请起草一个科研任务，用来回顾本周的工作", project), "research-task-draft")
  for (const text of ["什么是工作回顾？", "项目上周做了什么？", "How do I use activity review?"])
    assert.equal(matchChatAction(text, project), undefined)
  for (const locale of ["zh-cn", "en-us"]) {
    const messages = require(`../../../packages/shared/src/locales/langs/${locale}.json`)
    for (const { label } of project)
      assert.equal(typeof label.split(".").reduce((parent, key) => parent?.[key], messages), "string")
  }
})

test("calendar requests preserve team or personal scope and plain calendar opens are model-free", () => {
  for (const text of ["请打开团队活动热力图", "Show me the team activity heatmap"]) {
    assert.equal(matchChatAction(text, chatActions("project", false)), "activity-heatmap")
    assert.equal(defaultHeatmap(text), true)
    assert.equal(teamHeatmap(text), true)
  }
  assert.equal(defaultHeatmap("查看小林上个月的活动热力图"), false)
  assert.equal(teamHeatmap("打开我的活动热力图"), false)
})

test("domain operations bind identifiers and embedded chat preserves its provider base", () => {
  assert.equal(airaSkillPath("paper-knowledge-draft", { entry_id: "a/b" }), "/knowledge/papers/a%2Fb/knowledge-draft-with-aira")
  assert.throws(() => airaSkillPath("research-run"), /task_id/)
  assert.throws(() => airaSkillPath("research-run", { task_id: ".." }), /task_id/)
  assert.equal(chatSkillEndpoint("https://example.test/custom-chat/", "record-fill"), "https://example.test/custom-chat/field_input/message")
})

test("the directory describes every registered skill in both languages", async () => {
  const { skillDirectory } = await import(`data:text/javascript;base64,${Buffer.from(outputFiles[0].contents).toString("base64")}`)
  for (const [lang, file] of [["en", "en-us"], ["zh", "zh-cn"]]) {
    const labels = require(`../../../packages/shared/src/locales/langs/${file}.json`).airaDirectory
    const cards = skillDirectory(lang)
    assert.deepEqual(cards.map(s => s.id).sort(), Object.keys(catalog).sort())
    for (const skill of cards) {
      assert.ok(skill.title && skill.inputs && skill.result)
      assert.ok(labels.group[skill.group] && labels.place[skill.location])
    }
  }
})
