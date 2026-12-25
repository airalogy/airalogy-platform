import type { WorkContent, WorkState } from "@/service/api/project-work"

export interface ScheduleRow {
  created_at?: string
  updated_at?: string
  work_number?: number | null
  id: string
  revision: number
  title: string
  state: WorkState
  kind?: WorkContent["kind"]
  planned_start: string | null
  planned_end: string | null
  dependency_ids: string[]
  assignee_user_id: string | null
  assignee_person_id: string | null
  collaborator_ids: string[]
  collaborator_person_ids: string[]
}
export interface ScheduleChange {
  id: string
  revision: number
  start: string | null
  end: string | null
  dependencies: string[]
}
export function localDay(date: Date) {
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
}
export function shiftDay(day: string, offset: number) {
  return new Date(Date.parse(`${day}T00:00:00Z`) + offset * 86400000).toISOString().slice(0, 10)
}
export type DragSide = "left" | "right" | "move"

export type ScheduleDates = Pick<ScheduleChange, "start" | "end">

// A one-day span is only the Frappe positioning anchor for an open-ended item.
// The editor, preview and PATCH payload always retain the original nullable dates.
export function timelineSpan(start: string | null, end: string | null) {
  if (start && end)
    return { start, end, shape: "range" } as const
  if (end)
    return { start: end, end, shape: "due" } as const
  if (start)
    return { start, end: start, shape: "start" } as const
  return null
}

export function isOverdue(state: WorkState, end: string | null, today: string) {
  return !!end && end < today && state !== "done" && state !== "cancelled"
}

/** Move only known dates. Pull the open grip outwards to explicitly set a missing date. */
export function dragSchedule(start: string | null, end: string | null, side: DragSide, delta: number): ScheduleDates {
  if (!start && end) {
    if (side === "left")
      return { start: delta < 0 ? shiftDay(end, delta) : null, end }
    return { start, end: shiftDay(end, delta) }
  }
  if (start && !end) {
    if (side === "right")
      return { start, end: delta > 0 ? shiftDay(start, delta) : null }
    return { start: shiftDay(start, delta), end }
  }
  if (!start || !end)
    return { start, end }
  // Dates are inclusive. Dragging past the opposite grip leaves a one-day item.
  const span = (Date.parse(end) - Date.parse(start)) / 86400000
  return {
    start: side === "right" ? start : shiftDay(start, side === "left" ? Math.min(span, delta) : delta),
    end: side === "left" ? end : shiftDay(end, side === "right" ? Math.max(-span, delta) : delta),
  }
}

/** Only reschedule reachable successors whose existing dates actually conflict. */
export function scheduleImpact(rows: ScheduleRow[], edit: ScheduleChange): ScheduleChange[] {
  if (edit.start && edit.end && edit.end < edit.start)
    throw new Error("dates")
  const graph = new Map(
    rows.map(r => [
      r.id,
      {
        id: r.id,
        revision: r.revision,
        start: r.planned_start,
        end: r.planned_end,
        dependencies: r.dependency_ids,
      },
    ]),
  )
  graph.set(edit.id, edit)
  const complete = new Set<string>()
  const visiting = new Set<string>()
  const original = rows.find(r => r.id === edit.id)
  const changed = new Set<string>(original?.planned_end !== edit.end ? [edit.id] : [])
  const result = [edit]
  function visit(id: string) {
    if (complete.has(id))
      return
    if (visiting.has(id))
      throw new Error("cycle")
    const row = graph.get(id)
    if (!row)
      throw new Error("missing")
    visiting.add(id)
    row.dependencies.forEach(visit)
    if (id !== edit.id && row.start && row.end && row.dependencies.some(p => changed.has(p))) {
      const ends = row.dependencies.map(p => graph.get(p)?.end || "").sort()
      const last = ends.at(-1)
      if (last && last >= row.start) {
        const offset = (Date.parse(last) - Date.parse(row.start)) / 86400000 + 1
        row.start = shiftDay(row.start, offset)
        row.end = shiftDay(row.end, offset)
        result.push(row)
        changed.add(id)
      }
    }
    visiting.delete(id)
    complete.add(id)
  }
  for (const row of rows) visit(row.id)
  return result
}
