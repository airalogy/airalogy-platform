import type { ReviewReport, ReviewSource } from "@/service/api/activity-review"

// Sources and model findings are plain text. Only Platform supplies links.
function plain(text: string) {
  return text.replace(/\s+/g, " ").trim().replace(/[\\\x60*_[\]{}<>!|~#]/g, "\\$&")
}

export function activityReportBody(
  scope: string,
  report: ReviewReport,
  labels: Record<"progress" | "blocker" | "plan" | "suggestion" | "evidence" | "verify", string>,
) {
  const sources = new Map<string, number>()
  const citations: string[] = []
  function cite(source: ReviewSource) {
    const key = JSON.stringify([source.kind, source.identity, source.member_id, source.relation, source.day])
    let index = sources.get(key)
    if (!index) {
      index = sources.size + 1
      sources.set(key, index)
      const text = plain([source.day, source.project, source.member, source.title].join(" · "))
      const link = /^\/(?!\/)[^\s\\<>()]+$/.test(source.href) ? `[${text}](${source.href})` : text
      citations.push(`- [${index}] · ${link}`)
    }
    return `[${index}]`
  }
  const sections: Record<"progress" | "blocker" | "plan", string[]> = { progress: [], blocker: [], plan: [] }
  for (const finding of report.findings) {
    if (!finding.sources.length)
      continue
    const section = ["plan", "suggestion"].includes(finding.category) ? "plan" : ["blocker", "help_requested"].includes(finding.category) ? "blocker" : "progress"
    const prefix = finding.category === "suggestion" ? `**${labels.suggestion}** ` : ""
    const refs = [...new Set(finding.sources.map(cite))].join(" ")
    sections[section].push(`- ${prefix}${plain(finding.text)} ${refs}`)
  }
  const parts = [plain(scope)]
  for (const key of ["progress", "blocker", "plan"] as const)
    parts.push(`## ${labels[key]}`, sections[key].join("\n") || `- ${labels.verify}`)
  if (citations.length)
    parts.push(`## ${labels.evidence}`, citations.join("\n"))
  return { body: parts.join("\n\n"), count: sources.size }
}
