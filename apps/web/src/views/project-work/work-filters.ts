import type { WorkSort, WorkState } from "@/service/api/project-work"
import type { ScheduleRow } from "@/utils/workSchedule"
import { workSorts, workStates } from "@/service/api/project-work"
import { localDay, shiftDay } from "@/utils/workSchedule"

export const ranges = ["allTime", "today", "week", "month", "custom"] as const
export type Range = typeof ranges[number]
export type WorkFilter = WorkState | "active" | "all"
export interface Preferences {
  state: WorkFilter
  mine: boolean
  person: string | null
  view: string
  sort: WorkSort
  range: Range
  start: string
  end: string
}

export function preferencesKey(user?: string, project?: string) {
  return user && project ? `work:filters:v1:${user}:${project}` : ""
}

export function storedPreferences(key: string): Preferences {
  let data: Partial<Preferences> = {}
  try {
    data = (key && JSON.parse(localStorage.getItem(key) || "{}")) || {}
  }
  catch { /* Storage may be disabled. */ }
  const today = localDay(new Date())
  const start = validDay(data.start) ? data.start : today
  const end = validDay(data.end) ? data.end : today
  return {
    state: data.state && ["active", "all", ...workStates].includes(data.state) ? data.state : "active",
    mine: data.mine === true,
    person: typeof data.person === "string" && /^(?:user|person):[\da-f-]{36}$/i.test(data.person) ? data.person : null,
    view: data.view && ["list", "board", "plan", "dependencies", "team"].includes(data.view) ? data.view : "list",
    sort: data.sort && workSorts.includes(data.sort) ? data.sort : "updated_desc",
    range: data.range && ranges.includes(data.range) && start <= end ? data.range : "allTime",
    start,
    end,
  }
}

function validDay(value?: string): value is string {
  return !!value && /^[1-9]\d{3}-\d{2}-\d{2}$/.test(value)
    && Number.isFinite(Date.parse(value)) && shiftDay(value, 0) === value
}

export interface DateFilter {
  sort: WorkSort
  since?: string
  until?: string
}

export function dateFilter(sort: WorkSort, range: Range, start: string, end: string, now = new Date()): DateFilter | null {
  if (range === "allTime")
    return { sort }
  const today = localDay(now)
  if (range !== "custom") {
    start = shiftDay(today, { today: 0, week: -6, month: -29 }[range])
    end = today
  }
  if (!validDay(start) || !validDay(end) || start > end || end === "9999-12-31")
    return null
  // Deadlines are calendar dates. Creation and update times are instants.
  const midnight = (day: string) => new Date(`${day}T00:00:00${sort === "due" ? "Z" : ""}`).toISOString()
  return { sort, since: midnight(start), until: midnight(shiftDay(end, 1)) }
}

export function filterSchedule(rows: ScheduleRow[], filter: DateFilter) {
  const { sort, since, until } = filter
  const stamp = (r: ScheduleRow) => sort === "due" ? r.planned_end : sort.startsWith("created") ? r.created_at : r.updated_at
  const from = since ? Date.parse(since) : -Infinity
  const to = until ? Date.parse(until) : Infinity
  return rows.filter((row) => {
    const value = stamp(row)
    if (!value)
      return !since && !until
    const instant = Date.parse(value)
    return instant >= from && instant < to
  }).sort((a, b) => {
    const left = stamp(a)
    const right = stamp(b)
    if (!left || !right)
      return Number(!left) - Number(!right) || a.id.localeCompare(b.id)
    return (Date.parse(left) - Date.parse(right)) * (sort.endsWith("asc") || sort === "due" ? 1 : -1) || a.id.localeCompare(b.id)
  })
}
