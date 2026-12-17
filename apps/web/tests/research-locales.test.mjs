/* eslint-disable test/no-import-node-test */
import assert from "node:assert/strict"
import { createRequire } from "node:module"
import test from "node:test"

const require = createRequire(import.meta.url)
const en = require("../../../packages/shared/src/locales/langs/en-us.json").page.research
const zh = require("../../../packages/shared/src/locales/langs/zh-cn.json").page.research

test("research stages and timeline states have Chinese and English labels", () => {
  for (const stage of [
    "waiting_for_research_goal",
    "waiting_for_research_strategy",
    "waiting_for_next_protocol",
    "waiting_for_initial_values_for_fields_in_next_protocol",
    "waiting_for_record",
    "waiting_for_phased_research_conclusion",
    "waiting_for_final_research_conclusion",
    "completed",
  ]) {
    assert.ok(en.airaStages[stage])
    assert.match(zh.airaStages[stage], /\p{Script=Han}/u)
  }
  assert.equal(zh.researchEnvironment, "研究环境")
  for (const group of ["airaStages", "event", "actionKind", "reservationStatus", "previewEffects"]) {
    assert.deepEqual(Object.keys(en[group]).sort(), Object.keys(zh[group]).sort())
    for (const [key, value] of Object.entries(zh[group])) {
      assert.match(value, /\p{Script=Han}/u, key)
      assert.deepEqual(value.match(/\{\w+\}/g), en[group][key].match(/\{\w+\}/g), key)
    }
  }
})

test("Chinese task copy keeps model and file identifiers separate from product terms", () => {
  const mixed = /\b(?:Research|Task|Run|Action|Protocol|DataAsset|Evidence|Claim|Compute|Gateway|Executor|Human Work|Lab)\b/
  function check(section, path) {
    for (const [key, value] of Object.entries(section)) {
      if (typeof value === "string")
        assert.doesNotMatch(value, mixed, `${path}.${key}`)
      else
        check(value, `${path}.${key}`)
    }
  }
  check(zh, "research")
})
