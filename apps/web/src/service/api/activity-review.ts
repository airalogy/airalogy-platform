import { airaSkillPath } from "@airalogy/shared/utils/aira-skills"
import { documentRequest } from "./research-documents"

export interface Choice { id: string, name: string }
export interface Organization extends Choice { uid: string }
export interface Member extends Choice { username: string }
export interface ReviewScope { lab_id: string, project_id: string | null, unit_id?: number, include_descendants?: boolean }
export interface UnitMetrics {
  projects: number
  records: number
  meetings: number
  work: number
  finance: { books: number, inflow: number, outflow: number } | null
}
export interface UnitSummary { team: boolean, total: UnitMetrics, rows: (UnitMetrics & { id: number, name: string | null })[] }
export interface ReviewWindow extends ReviewScope {
  date_from: string
  date_to: string
  time_zone: string
  members: string[] | null
}
export interface ReviewSource {
  identity: string
  kind: string
  day: string
  member: string
  member_id: string
  project: string
  project_id: string | null
  title: string
  href: string
  relation: string
}
export type FindingCategory = "progress" | "blocker" | "help_requested" | "suggestion" | "observation"
export interface ReviewReport { findings: { category: FindingCategory, text: string, sources: ReviewSource[] }[], reviewed: number, total: number }
const prefix = "/aira/skills/activity-review"
function post<T>(url: string, data: object, signal?: AbortSignal, timeout?: number) {
  return documentRequest<T>({ url, method: "POST", data, signal, metadata: { noRetry: true, showError: false }, ...(timeout === undefined ? {} : { timeout }) })
}
export const reviewApi = {
  overview: (data: ReviewWindow, signal?: AbortSignal) => post<UnitSummary>(`${prefix}/unit-overview`, data, signal),
  organizations: (signal?: AbortSignal) => documentRequest<Organization[]>({ url: `${prefix}/organizations`, signal }),
  scope: (data: ReviewScope, signal?: AbortSignal) => post<{ members: Member[], projects: Organization[], can_review_team: boolean, ai_enabled: boolean }>(`${prefix}/scope`, data, signal),
  heatmap: (data: ReviewWindow, signal?: AbortSignal) => post<{ member_id: string, day: string, count: number }[]>(airaSkillPath("activity-heatmap"), data, signal),
  detail: (data: ReviewWindow, offset: number, signal?: AbortSignal) => post<{ items: ReviewSource[], has_more: boolean }>(`${prefix}/detail`, { ...data, offset }, signal),
  interpret: (data: ReviewWindow, question: string, locale: string, signal?: AbortSignal) => post<Pick<ReviewWindow, "project_id" | "date_from" | "date_to" | "members">>(`${prefix}/interpret`, { ...data, question, locale }, signal, 100_000),
  analyze: (data: ReviewWindow, question: string, locale: string, signal?: AbortSignal) => documentRequest<ReviewReport>({ url: airaSkillPath("activity-review"), method: "POST", data: { ...data, question, locale }, signal, metadata: { noRetry: true, showError: false }, timeout: 0 }),
}
