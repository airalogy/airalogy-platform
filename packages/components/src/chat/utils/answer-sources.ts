import { parseAiralogyId } from "@airalogy/shared/utils"

export interface PageProtocol {
  id?: string | null
  canonicalId?: string | null
  version?: string
}

interface AnswerSource {
  key: string
  current: boolean
  title: string
  text: string
  url?: string
  protocol?: { labUid: string, projectUid: string, protocolUid: string, version: string }
}

function webUrl(value: unknown) {
  if (typeof value !== "string")
    return
  try {
    const url = new URL(value)
    if (["http:", "https:"].includes(url.protocol))
      return url.href
  }
  catch { /* Some historical sources are excerpts without a URL. */ }
}

// Old search responses contain HTML. Read only their text and first web link.
function searchExcerpt(value: string) {
  if (!/<[a-z][\s\S]*>/i.test(value))
    return { text: value.trim(), url: webUrl(value.trim()), label: undefined }
  const template = document.createElement("template")
  template.innerHTML = value
  template.content.querySelectorAll("script,style").forEach(node => node.remove())
  const link = template.content.querySelector("a[href]")
  return { text: template.content.textContent?.trim() || "", url: webUrl(link?.getAttribute("href")), label: link?.textContent?.trim() }
}

export function answerSources(content: string | null | undefined, page?: PageProtocol): AnswerSource[] {
  if (!content)
    return []
  let payload
  try {
    payload = JSON.parse(content)
  }
  catch {
    return []
  }
  const sources = new Map<string, AnswerSource>()
  for (const list of [payload?.airalogy_protocols, payload?.search_results]) {
    if (!Array.isArray(list))
      continue
    for (const item of list) {
      if (!item || (typeof item !== "object" && typeof item !== "string"))
        continue
      const id = typeof item.id === "string" ? item.id : ""
      const canonical = typeof item.canonical_id === "string" ? item.canonical_id : id
      const parsed = parseAiralogyId(canonical)
      const protocol = parsed?.type === "protocol"
        ? { labUid: parsed.lab, projectUid: parsed.project, protocolUid: parsed.node, version: Object.values(parsed.version).join(".") }
        : undefined
      const { text, url, label } = typeof item === "string"
        ? searchExcerpt(item)
        : {
            text: typeof item.markdown === "string" ? item.markdown.trim() : typeof item.content === "string" ? item.content.trim() : "",
            url: webUrl(item.url),
            label: undefined,
          }
      const current = !!page && (
        (!!page.id && id === `airalogy.id.protocol.${page.id}`) || (!!page.canonicalId && canonical === page.canonicalId)
      ) && (!protocol || !page.version || page.version === protocol.version)
      const title = (typeof item.title === "string" && item.title.trim()) || /^# (.+)$/m.exec(text)?.[1]?.trim() || protocol?.protocolUid || label || (url && new URL(url).hostname) || ""
      const key = canonical || url || text
      if (key && !sources.has(key))
        sources.set(key, { key, current, title, text, url, protocol })
    }
  }
  return [...sources.values()]
}
