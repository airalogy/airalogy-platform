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

const windows = fileURLToPath(new URL("../src/components/aira/activity-window.ts", import.meta.url))
const { outputFiles } = await build({
  stdin: { resolveDir: fileURLToPath(new URL(".", import.meta.url)), contents: `export * from ${JSON.stringify(source)}; export * from ${JSON.stringify(paths)}; export * from ${JSON.stringify(windows)}; export * from "@/components/aira/scene.ts"` },
  alias: { "@airalogy/shared/utils/aira-skills": paths, "@": fileURLToPath(new URL("../src/", import.meta.url)) },
  bundle: true,
  write: false,
  format: "esm",
})
const { documentRequestIntent, enrichDocument, meetingRequest, projectRequest, sceneQuestions, activityDates, calendarGrid, comparisonDates, airaSkillPath, chatActions, chatSkillEndpoint, defaultHeatmap, matchChatAction, needsSkillSelection, teamHeatmap } = await import(`data:text/javascript;base64,${Buffer.from(outputFiles[0].contents).toString("base64")}`)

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
    assert.equal(matchChatAction(text, workspace), "protocol-draft")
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

test("calendar windows preserve follow-ups and compare both periods across year boundaries", () => {
  const today = "2027-01-04"
  const previous = activityDates("帮我回顾一下上周的工作", false, undefined, today)
  assert.deepEqual(previous, { date_from: "2026-12-28", date_to: "2027-01-03" })
  assert.deepEqual(activityDates("只看这个项目", false, previous, today), previous)
  const month = activityDates("last month", true, undefined, today)
  assert.deepEqual(month, { date_from: "2026-12-01", date_to: "2026-12-31" })
  const four = activityDates("最近四周", true, previous, today)
  assert.deepEqual(four, { date_from: "2026-12-08", date_to: today })
  const points = calendarGrid(four, [{ day: today, count: 2 }, { day: today, count: 3 }])
  assert.equal(points.length, 28)
  assert.deepEqual(points.at(-1), { day: today, count: 5, weekday: 1, level: 4 })
  assert.deepEqual(comparisonDates(previous, previous), { date_from: "2026-12-21", date_to: "2027-01-03" })
  assert.deepEqual(comparisonDates(previous, month), { date_from: "2026-12-01", date_to: "2027-01-03" })
  assert.throws(() => activityDates("过去500天", true))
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

test("context starters and intent distinguish asking from drafting", () => {
  for (const zh of [true, false]) {
    const documents = sceneQuestions("project-documents", false, zh)
    assert.equal(projectRequest(documents[0]), true)
    assert.equal(projectRequest(zh ? "请概括这篇文档" : "Summarize this document"), false)
    const meetings = sceneQuestions("project-meetings", true, zh)
    assert.deepEqual(meetings.map(text => meetingRequest(text)), [false, false, true])
    assert.equal(sceneQuestions("project-work", false, zh).some(text => meetingRequest(text)), false)
    assert.equal(sceneQuestions("project-protocols", false, zh)[0], zh ? "起草协议" : "Draft protocol")
  }
  assert.equal(meetingRequest("把时间改为下周三", true), true)
  assert.equal(meetingRequest("Keep the two actions", true), true)
  assert.equal(meetingRequest("请保留两个行动项", true), true)
  assert.equal(meetingRequest("Please check the project status", true), false)
  assert.equal(meetingRequest("整理会议中的阻塞问题"), false)
  assert.equal(meetingRequest("请不要起草会议纪要"), false)
  assert.equal(meetingRequest("Did we schedule the meeting?"), false)
  assert.equal(projectRequest("What is the project status?"), true)
  assert.equal(projectRequest("Look up a phrase in this section"), false)
  assert.equal(matchChatAction("帮我起草一份合作协议", chatActions("project", true)), undefined)
})

test("document generation stays distinct from project lookups, commands and other drafts", () => {
  for (const prompt of ["把我们刚才的讨论整理成一份调研报告，附上参考文献。", "写份周报", "帮我起草一个产品方案", "Turn this chat into a document", "Draft a weekly update"])
    assert.equal(documentRequestIntent(prompt), true, prompt)
  for (const prompt of ["最近更新了哪些项目文档？", "怎么整理为文档？", "不要生成报告", "起草会议纪要", "/documents write a report", "Draft a protocol", "How do I create a document?", "Summarize this report"])
    assert.equal(documentRequestIntent(prompt), false, prompt)
  assert.equal(documentRequestIntent("Please help me turn an idea into a brief."), true)
  const ambiguous = "Please help me plan how to verify this idea."
  assert.equal(documentRequestIntent(ambiguous), false)
  assert.equal(matchChatAction(ambiguous, chatActions("workspace", true)), undefined)
  assert.equal(needsSkillSelection(ambiguous), true)
  assert.equal(enrichDocument("再结合我们上个月的实验记录。"), true)
  assert.equal(enrichDocument("Include last month's records"), true)
  assert.equal(enrichDocument("把第三节翻译成英文"), false)
})
