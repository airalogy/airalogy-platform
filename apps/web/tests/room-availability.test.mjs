/* eslint-disable test/no-import-node-test */
import assert from "node:assert/strict"
import { Buffer } from "node:buffer"
import { readFileSync } from "node:fs"
import process from "node:process"
import test from "node:test"
import ts from "typescript"

const code = readFileSync(new URL("../src/views/meetings/booking/room-times.ts", import.meta.url), "utf8")
const js = ts.transpileModule(code, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText
const { dayAt, localDay, roomFree, startOptions } = await import(`data:text/javascript;base64,${Buffer.from(js).toString("base64")}`)

test("only unoccupied starts long enough for the meeting are offered, including adjacent slots", () => {
  const from = Date.parse("2032-03-19T08:00:00Z")
  const hour = 3600000
  const room = { occupied: [{ start: new Date(from + hour).toISOString(), end: new Date(from + 2 * hour).toISOString() }] }
  assert.equal(roomFree(room, from, from + hour), true)
  assert.equal(roomFree(room, from + hour / 2, from + 1.5 * hour), false)
  assert.deepEqual(startOptions(room, from, from + 3 * hour, 60, from), [from, from + 2 * hour])
  assert.deepEqual(startOptions(room, from, from + 3 * hour, 60, from + 100), [from + 2 * hour])
  assert.deepEqual(startOptions(room, from, from + hour, 90, from), [])
})

test("local midnight boundaries survive both daylight-saving transitions", () => {
  const original = process.env.TZ
  process.env.TZ = "America/New_York"
  try {
    for (const [day, hours] of [["2026-03-08", 23], ["2026-11-01", 25]]) {
      const a = dayAt(day, 0)
      const b = dayAt(day, 24)
      assert.equal(localDay(new Date(a)), day)
      assert.equal(b - a, hours * 3600000)
      assert.equal(startOptions({ occupied: [] }, a, b, 30, a).length, 2 * hours)
    }
  }
  finally {
    if (original === undefined)
      delete process.env.TZ
    else process.env.TZ = original
  }
})
