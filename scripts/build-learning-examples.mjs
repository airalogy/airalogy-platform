import { mkdir, readFile, writeFile } from "node:fs/promises"
import { createRequire } from "node:module"
import { fileURLToPath } from "node:url"

const root = new URL("../", import.meta.url)
const { zipSync, strToU8 } = createRequire(new URL("apps/web/package.json", root))("fflate")
const out = new URL("docs/public/demos/examples/", root)
await mkdir(out, { recursive: true })
const aimd = await readFile(new URL("packages/components/src/monaco-editor/templates/first-record-zh.aimd", root), "utf8")
const toml = "[airalogy_protocol]\nid = \"demo_first_record\"\nname = \"演示：样本观察（虚构数据）\"\nversion = \"0.1.0\"\n"
const files = {
  "protocol.aimd": aimd,
  "protocol.toml": toml,
  "records-template.csv": "\uFEFFvar.sample_label,var.observation_count,var.notes\r\n",
  "records-invalid.csv": "\uFEFFvar.sample_label,var.observation_count,var.notes\r\nDEMO-101,#REF!,故意错误的虚构示例\r\nDEMO-102,12,虚构演示数据\r\n",
  "records-corrected.csv": "\uFEFFvar.sample_label,var.observation_count,var.notes\r\nDEMO-101,0,虚构演示数据\r\nDEMO-102,12,虚构演示数据\r\n",
  "meeting-note.aimd": "# 演示：样品观察讨论\n\n> 虚构数据，仅供入门演示。\n\n## 观察\nDEMO-001 的观察数量为 12。\n\n## 决定及依据\n先核对录入值，再开始下一轮观察。\n\n## 下一步\n整理观察表，准备下一次讨论。\n",
}
await Promise.all(Object.entries(files).map(([name, text]) => writeFile(new URL(name, out), text)))
const archive = zipSync({ "protocol.aimd": strToU8(aimd), "protocol.toml": strToU8(toml) }, { level: 9, mtime: new Date("2020-01-01T00:00:00Z") })
await writeFile(new URL("first-record-protocol.zip", out), archive)
console.log(`Learning examples: ${fileURLToPath(out)}`)

const analysisAimd = "# 虚构样本读数\n\n仅供软件教学，不构成科研结论。\n\n样本编号：{{var|sample_id: str}}\n\n分组：{{var|group: str}}\n\n读数：{{var|measurement: float, ge=0}}\n"
const analysisToml = "[airalogy_protocol]\nid=\"aira_analysis\"\nname=\"Aira 分析演示\"\nversion=\"0.1.0\"\n"
await writeFile(new URL("analysis-protocol.zip", out), zipSync({ "protocol.aimd": strToU8(analysisAimd), "protocol.toml": strToU8(analysisToml) }, { level: 9, mtime: new Date("2020-01-01T00:00:00Z") }))
await writeFile(new URL("analysis-records.csv", out), `\uFEFFvar.sample_id,var.group,var.measurement\r\n${[10, 12, 14, 16, 18, 20].map((value, index) => `DEMO-${index + 1},${index < 3 ? "A" : "B"},${value}\r\n`).join("")}`)

const cellExample = new URL("docs/public/manual/cell-viability/", root)
const cellProtocol = {}
for (const name of ["protocol.aimd", "protocol.toml"])
  cellProtocol[name] = new Uint8Array(await readFile(new URL(name, cellExample)))
await writeFile(new URL("cell-viability.zip", cellExample), zipSync(cellProtocol, { level: 9, mtime: new Date(2020, 0, 1) }))

const bytes = name => readFile(new URL(name, cellExample))
const nuclei = {}
for (const name of ["protocol.aimd", "protocol.toml"])
  nuclei[name] = new Uint8Array(await bytes(`nuclei/${name}`))
const zipOptions = { level: 9, mtime: new Date(2020, 0, 1) }
const pack = { "nuclei.zip": zipSync(nuclei, zipOptions) }
for (const name of ["cell-viability.zip", "B01-reader.csv", "B02-reader.csv", "imaging-N01.csv", "课题交接.md"])
  pack[name] = new Uint8Array(await bytes(name))
const rows = name => new TextDecoder().decode(pack[name]).trim().split(/\r?\n/).slice(1).map(row => row.split(","))
const atpRows = []
for (const name of ["B01-reader.csv", "B02-reader.csv"]) {
  const plate = rows(name)
  const mean = (group) => {
    const values = plate.filter(row => row[2] === group).map(row => Number(row[3]))
    return values.reduce((total, value) => total + value, 0) / values.length
  }
  const blank = mean("blank")
  const reference = mean("vehicle") - blank
  for (const [plateId, well, condition, raw] of plate) {
    if (condition === "C-17")
      atpRows.push([plateId, well, raw, 100 * (Number(raw) - blank) / reference, name])
  }
}
const csv = (header, data) => strToU8([header, ...data.map(row => row.join(",")), ""].join("\r\n"))
pack["atp-records.csv"] = csv("var.plate_id,var.well,var.raw_rlu,var.relative_signal,var.source_file", atpRows)
pack["nuclei-records.csv"] = csv("var.plate_id,var.well,var.condition,var.nuclei_count,var.source_file", rows("imaging-N01.csv").map(row => [...row, "imaging-N01.csv"]))
await writeFile(new URL("c17-discovery.zip", cellExample), zipSync(pack, zipOptions))
