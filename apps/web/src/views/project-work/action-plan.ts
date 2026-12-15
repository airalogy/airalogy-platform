import { localDocumentDate } from "@/utils/documentBrowse"

export interface ActionPlan {
  plan_week?: string | null
  long_term?: boolean
}
export interface Timing extends ActionPlan {
  planned_end?: string | null
}

export function monday(date = localDocumentDate(), offset = 0) {
  const time = new Date(`${date}T12:00:00`)
  time.setDate(time.getDate() - (time.getDay() + 6) % 7 + offset * 7)
  return localDocumentDate(time)
}

export function period(item: Timing, today = localDocumentDate()) {
  if (item.long_term)
    return "long"
  const date = item.plan_week || item.planned_end
  if (!date)
    return "unscheduled"
  const week = monday(date)
  if (week < monday(today))
    return "earlier"
  if (week === monday(today))
    return "this"
  return week === monday(today, 1) ? "next" : "later"
}

export function closed(state: string) {
  return state === "done" || state === "cancelled"
}
