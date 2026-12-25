import type { WorkReference } from "./project-work"
import { documentTimeZone } from "@/utils/documentBrowse"
import { documentRequest } from "./research-documents"

export interface MeetingLink { href?: string, id: string, title: string, relation: "created" | "discussed" }
interface WorkEntry { id: string, title: string, project: string, href: string }
export interface AgendaEntry extends WorkEntry {
  ends_at?: string | null
  confirmation_due_at?: string | null
  at: string | null
  day: string | null
  time_precision: "date" | "datetime"
  status: "held" | "planned" | "cancelled"
  open_count: number
}
export interface TodoEntry extends WorkEntry {
  prerequisites?: (WorkReference | null)[]
  dependents?: WorkReference[]
  section?: "urgentReview" | "overdue" | "today" | "thisWeek" | "other" | "hold"
  work_number?: number | null
  plan_week?: string | null
  long_term?: boolean
  due: string | null
  status: string
  assignee: string | null
  kind: string
  meetings: (MeetingLink & { href: string })[]
}
export function loadTodoCount(signal: AbortSignal) {
  return documentRequest<{ total: number }>({ url: "/my-work", params: { view: "badge" }, signal })
}

export type HomeFocus = "all" | "today" | "review" | "overdue"
export function loadHomeWork(focus: HomeFocus, signal?: AbortSignal) {
  return documentRequest<{ personal?: Pick<PersonalEvent, "id" | "title" | "all_day" | "starts_at">[], meetings: AgendaEntry[], todos: TodoEntry[], total: number }>({
    url: "/my-work",
    signal,
    params: { view: "home", focus, time_zone: documentTimeZone() },
  })
}

export type Scope = "mine" | "managed" | "visible"
export type Period = "all" | "upcoming" | "past" | "undated"
export type WorkView = "meetings" | "shared" | "todos"
interface WorkQuery { unit_lab_id?: string, unit_id?: number, include_descendants?: boolean, include_shared?: boolean, focus?: string, scope: Scope, period: Period, project_id?: string, page: number }
export function loadWorkPage(view: WorkView, query: WorkQuery) {
  return documentRequest<{ items: (AgendaEntry | TodoEntry)[], has_more: boolean }>({
    url: "/my-work",
    params: { ...query, view, time_zone: documentTimeZone() },
  })
}
export function loadWorkProjects(scope: Scope) {
  return documentRequest<{ projects: { id: string, name: string }[] }>({ url: "/my-work", params: { view: "projects", scope } })
}

export interface PersonalEvent {
  id: string
  title: string
  note: string
  starts_at: string
  ends_at: string
  all_day: boolean
  revision: number
}
export interface CalendarPage {
  meetings: AgendaEntry[]
  todos: (TodoEntry & { starts_on?: string | null, due_at?: string | null })[]
  personal: PersonalEvent[]
  has_more: boolean
}
export function loadCalendar(date_from: string, date_to: string, projects: string[], page: number, signal: AbortSignal) {
  return documentRequest<CalendarPage>({
    url: "/my-work/calendar",
    params: { date_from, date_to, project_ids: projects.join(",") || undefined, page, time_zone: documentTimeZone() },
    signal,
  })
}
const personalUrl = "/my-work/calendar/personal"
export function savePersonalEvent(data: Omit<PersonalEvent, "id" | "revision">, event?: PersonalEvent) {
  return documentRequest<PersonalEvent>(event
    ? { url: `${personalUrl}/${event.id}`, method: "put", data: { ...data, expected_revision: event.revision } }
    : { url: personalUrl, method: "post", data })
}
export function deletePersonalEvent(event: PersonalEvent) {
  return documentRequest<{ id: string }>({
    url: `${personalUrl}/${event.id}`,
    method: "delete",
    params: { expected_revision: event.revision },
  })
}
