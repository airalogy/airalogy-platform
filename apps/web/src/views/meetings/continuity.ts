import type { Meeting, MeetingAgenda, MeetingContent } from "@/service/api/meetings"
import { blankAgenda } from "@/service/api/meetings"
import { defaultBooking } from "./booking/booking"

// Old revisions keep their typed topics and links. Convert only on an explicit text edit.
export function agendaText(plan: Pick<MeetingAgenda, "goal" | "topics"> & { body?: string }, unit: string) {
  const rows = plan.topics.map((row, i) => {
    const meta = [row.speaker, row.minutes && `${row.minutes} ${unit}`].filter(Boolean).join(" · ")
    const title = `${i + 1}. **${row.title}**${meta ? ` · ${meta}` : ""}`
    return [title, row.decision && `   ${row.decision}`].filter(Boolean).join("  \n")
  })
  return [plan.body, plan.goal, rows.join("\n")].filter(Boolean).join("\n\n")
}

export function setAgendaText(plan: MeetingAgenda, text: string) {
  plan.body = text
  plan.goal = ""
  plan.topics = []
}

export function nextTitle(title: string) {
  // Avoid incrementing dates, years or numbers that are part of product names.
  return title.replace(/((?:周会|例会|月会|会议|第|#|meeting\s|sync\s)\s*)(\d{1,3})(次|期)?$/i, (_, prefix, number, suffix) => prefix + String(Number(number) + 1).padStart(number.length, "0") + (suffix || ""))
}

export function followUp(source: Meeting, form: MeetingContent) {
  const date = new Date(source.scheduled_at || source.occurred_at || Date.now())
  if (!source.scheduled_at && source.time_precision === "date")
    date.setHours(9, 0, 0, 0)
  date.setDate(date.getDate() + 7)
  while (date.getTime() <= Date.now())
    date.setDate(date.getDate() + 7)
  const start = date.toISOString()
  const booking = defaultBooking(start)
  if (source.booking && source.scheduled_at) {
    const duration = Date.parse(source.booking.ends_at) - Date.parse(source.scheduled_at)
    if (duration > 0)
      booking.ends_at = new Date(date.getTime() + duration).toISOString()
  }
  // Carry roster suggestions only. No automatic grants, meeting links or room reservations.
  const agenda = blankAgenda()
  const section = source.body.match(/^#{1,6}\s*(?:[一二三四五六七八九十\d]+[、.．]\s*)?(?:下次(?:周会|会议)(?:安排|议程|议题)?|next meeting(?: agenda)?)[^\S\n]*\n([\s\S]*?)(?=^#{1,6}\s|(?![\s\S]))/im)
  if (section)
    agenda.body = section[1].trim()
  return {
    ...form,
    title: nextTitle(source.title),
    previous_id: source.id,
    scheduled_at: start,
    booking,
    agenda,
    participants: source.participants.filter(p => p.attendance !== "absent").map(p => ({
      name: p.name,
      organization: p.organization,
      user_id: p.user_id,
      person_id: p.person_id,
      attendance: "invited" as const,
    })),
    visibility: source.visibility,
  }
}
