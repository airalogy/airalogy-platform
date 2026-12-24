import { downloadBlob } from "./downloadBlob"

// Keep a draft local until Save. The API accepts older clients and MCP writes
// with the same import rules, verified by tests/fixtures/aimd-import.json.
const reserved = new Set(["assigner", "collectors", "connectors", "fig", "media", "quiz", "refs", "workflow"])

function examples(line: string) {
  if (!line.includes("{{"))
    return line
  const tokens = /`+|\{\{[ \t]*(?:var(?:_table)?|step|check|task|ref_(?:step|var|fig|media)|cite)[ \t]*\|/g
  const lastEnd = line.lastIndexOf("}}")
  let cursor = 0
  let ticks = 0
  let result = ""
  for (const match of line.matchAll(tokens)) {
    const start = match.index!
    if (start < cursor)
      continue
    if (match[0].startsWith("`")) {
      if (!ticks)
        ticks = match[0].length
      else if (ticks === match[0].length)
        ticks = 0
      continue
    }
    if (ticks)
      continue
    const end = start >= lastEnd ? -1 : line.indexOf("}}", start + match[0].length)
    result += line.slice(cursor, start)
    if (end === -1 || line.slice(start, end).includes("`")) {
      result += "`{{`"
      cursor = start + 2
    }
    else {
      cursor = end + 2
      result += `\`${line.slice(start, cursor)}\``
    }
  }
  return result + line.slice(cursor)
}

export function aimdBody(body: string, source?: string) {
  if (source !== "md")
    return body
  let fence = ""
  return body.split(/(?<=\n)|(?<=\r)(?!\n)/).map((line) => {
    const match = /^([ \t>]*)(~{3,}|`{3,})[ \t]*([^ \t\r\n]*)/.exec(line)
    if (fence) {
      if (match?.[2]?.startsWith(fence) && !line.slice(match[1]!.length + match[2].length).trim())
        fence = ""
      return line
    }
    if (!match)
      return examples(line)
    fence = match[2]!
    if (!reserved.has(match[3]!.toLowerCase()))
      return line
    const start = match[0].length - match[3]!.length
    return `${line.slice(0, start)}text ${line.slice(start)}`
  }).join("")
}

export async function importAimdBody(file: File) {
  if (file.size > 800000 || !/\.(?:md|aimd)$/i.test(file.name))
    return
  try {
    const text = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer())
    const body = aimdBody(text, file.name.toLowerCase().endsWith(".md") ? "md" : "aimd")
    if (!body.includes("\0") && Array.from(body).length <= 200000)
      return body
  }
  catch {
    // The caller keeps the existing draft and displays a localized error.
  }
}

export function downloadAimd({ body, body_format, title }: { body: string, body_format?: string, title: string }) {
  const name = title.trim().replace(/\.(?:aimd|md)$/i, "") || "document"
  downloadBlob(new Blob([aimdBody(body, body_format)], { type: "text/plain;charset=utf-8" }), `${name}.aimd`)
}
