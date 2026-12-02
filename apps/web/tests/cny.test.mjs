/* eslint-disable test/no-import-node-test */
import assert from "node:assert/strict"
import { Buffer } from "node:buffer"
import { readFileSync } from "node:fs"
import test from "node:test"
import ts from "typescript"

const source = readFileSync(new URL("../src/utils/cny.ts", import.meta.url), "utf8")
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext },
})
const { toFen } = await import(`data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`)

test("Vue numeric inputs and textual CNY amounts produce exact integer fen", () => {
  assert.equal(toFen(18.25), 1825)
  assert.equal(toFen(0.29), 29)
  assert.equal(toFen("18.20"), 1820)
  assert.equal(toFen(0), 0)
  for (const value of ["", -1, 1.009, "2e3", Infinity])
    assert.throws(() => toFen(value))
})
