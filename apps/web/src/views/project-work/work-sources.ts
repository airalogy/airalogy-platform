import type { MeetingLink } from "@/service/api/my-work"
import type { WorkEvidence } from "@/service/api/project-work"

// Only a readable source meeting can take the place of its pinned document.
// Keep the saved evidence intact for editing, history and access checks.
export function groupWorkSources(meetings: MeetingLink[], evidence: WorkEvidence[]) {
  const byId = new Map<string, MeetingLink>()
  for (const meeting of meetings) {
    if (!byId.has(meeting.id) || meeting.relation === "created")
      byId.set(meeting.id, meeting)
  }
  const related = evidence.filter(item =>
    item.kind !== "document" || !item.id || !item.version || item.available === false
    || byId.get(item.id)?.relation !== "created",
  )
  const rows = [...byId.values()]
    .sort((a, b) => Number(b.relation === "created") - Number(a.relation === "created"))
  return { meetings: rows, related }
}
