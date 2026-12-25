import { airaSkillPath } from "@airalogy/shared/utils/aira-skills"
import { fetchBlobContent } from "./common"
import { documentRequest } from "./research-documents"

export interface TranscriptDraft { body: string, actions: string[] }

export function draftTranscriptMinutes(identity: string, locale: string, signal?: AbortSignal) {
  return documentRequest<TranscriptDraft>({ url: airaSkillPath("meeting-transcript-draft", { identity }), method: "POST", params: { locale: locale.startsWith("zh") ? "zh" : "en" }, signal, timeout: 0, metadata: { noRetry: true, showError: false } })
}

export interface Person {
  id: string
  name: string
  username: string
}
export interface Cue {
  segment_id: string
  start: number | null
  end: number | null
  text: string
  speaker: string
  account_id?: string | null
  account_name?: string | null
}
export interface Source {
  audio: boolean
  transcript: { revision: number, filename: string, cues: Cue[], linked_usernames?: Record<string, string> } | null
}
export interface Room {
  booking?: import("@/views/meetings/booking/booking").Booking | null
  booking_status?: "planned" | "held" | "cancelled" | null
  projects?: { id: string, name: string, path: string }[]
  attendees?: Person[]
  id: string
  title: string
  body: string
  body_format: "md" | "aimd"
  lab_id?: string
  occurred_at?: string
  revision: number
  project_ids: string[]
  participants: string[]
  shared_with: string[]
  can_manage: boolean
  can_read_sources: boolean
}
export interface Task {
  resume_state?: string | null
  work_number?: number | null
  assignee_name?: string | null
  plan_week?: string | null
  long_term?: boolean
  id: string
  title: string
  description: string
  due: string | null
  state: string
  assignee_id: string | null
  assignee_person_id?: string | null
  audience: string
  revision: number
  href?: string
  can_update?: boolean
}
export interface Options {
  people: Person[]
  projects: { id: string, name: string }[]
}
export const spaceUrl = (id: string) => `/meeting-workspace/rooms/${id}`
export function workspaceGet<T>(url: string, params?: Record<string, unknown>) {
  return documentRequest<T>({ url, params })
}
export function workspaceSave<T>(url: string, method: "PUT" | "POST" | "PATCH", data: unknown, timeout?: number) {
  return documentRequest<T>({ url, method, data, timeout })
}
export function roomOptions(id: string, project?: string) {
  return workspaceGet<Options>(`/meeting-workspace/organizations/${id}/options`, project ? { project_id: project } : undefined)
}
export async function sourceFile(id: string, path: string) {
  const blob = await fetchBlobContent(`${spaceUrl(id)}/${path}`)
  if (!blob)
    throw new Error("Download failed")
  return blob
}
