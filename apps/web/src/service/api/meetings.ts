import type { AiraStage } from "../request/aira-stream"
import type { ProjectWork, WorkContent, WorkEvidence, WorkState } from "./project-work"
import { aimdBody } from "@/utils/aimdBody"
import { documentTimeZone } from "@/utils/documentBrowse"
import { airaSkillPath } from "@airalogy/shared/utils/aira-skills"
import { request } from "../request"
import { airaTurn } from "../request/aira-stream"
import { documentRequest } from "./research-documents"

export interface MeetingParticipant {
  user_id: string | null
  person_id?: string | null
  name: string
  organization: string
  attendance: "attended" | "invited" | "absent" | "unknown"
}
export interface MeetingAccess {
  user_id: string
  role: "viewer" | "commenter" | "editor"
}
export interface AgendaTopic {
  material_indexes?: number[]
  title: string
  speaker: string
  minutes: number | null
  decision: string
}
export interface MeetingAgenda {
  body: string
  goal: string
  topics: AgendaTopic[]
  materials: WorkEvidence[]
}
export function blankAgenda(): MeetingAgenda {
  return { body: "", goal: "", topics: [], materials: [] }
}
export interface RelatedMeeting {
  goal?: string
  id: string
  title: string
  scheduled_at: string | null
  status: MeetingContent["status"]
}
export interface MeetingContent {
  previous_id?: string
  agenda?: MeetingAgenda
  booking?: import("@/views/meetings/booking/booking").Booking | null
  title: string
  body: string
  body_format?: "md" | "aimd"
  status: "held" | "planned" | "cancelled"
  occurred_at: string | null
  scheduled_at: string | null
  time_precision: "date" | "datetime"
  time_zone: string
  visibility: "project" | "selected"
  participants: MeetingParticipant[]
  access: MeetingAccess[]
}
export interface Meeting extends MeetingContent {
  confirmation_due_at?: string
  assets?: MeetingAsset[]
  has_sources?: boolean
  previous_meeting?: RelatedMeeting
  next_meeting?: RelatedMeeting
  deliveries?: WorkEvidence[]
  can_prepare?: boolean
  id: string
  project_id: string
  revision: number
  created_at: string
  updated_at: string
  can_read_sources: boolean
  lab_id: string
  can_manage: boolean
  can_edit: boolean
  can_comment: boolean
  can_create_work: boolean
  work?: { relation: string, source_revision: number, item: ProjectWork }[]
}
export interface MeetingMember {
  avatar_url?: string | null
  id: string
  name: string
  username: string
  can_write: boolean
}
export type CommentKind = "comment" | "review" | "private"
export interface MeetingComment {
  kind: CommentKind
  reply_to?: string | null
  id: string
  body: string
  created_at: string
  author: { id: string, name: string, username: string }
}
export function meetingContent(m: MeetingContent): MeetingContent {
  return {
    agenda: m.agenda ? JSON.parse(JSON.stringify(m.agenda)) : blankAgenda(),
    ...(m.booking ? { booking: { ...m.booking } } : {}),
    title: m.title,
    body: aimdBody(m.body, m.body_format),
    body_format: "aimd",
    status: m.status,
    occurred_at: m.occurred_at,
    scheduled_at: m.scheduled_at,
    time_precision: m.time_precision,
    time_zone: m.time_zone,
    visibility: m.visibility,
    participants: m.participants.map(person => ({ ...person })),
    access: m.access.map(grant => ({ ...grant })),
  }
}
export function listMeetings(params: {
  project_id: string
  q?: string
  participant_id?: string
  person_id?: string
  status?: string
  date_from?: string
  date_to?: string
  time_zone: string
  page?: number
}) {
  return documentRequest<{ items: Meeting[], total: number, can_write: boolean }>({
    url: "/meetings",
    params,
  })
}
export const getMeeting = (id: string) => documentRequest<Meeting>({ url: `/meetings/${id}` })
export async function meetingMembers(projectId: string) {
  const result = await documentRequest<{ members: (MeetingMember & { display_name?: string })[] }>({
    url: "/meetings/members",
    params: { project_id: projectId },
  })
  return { members: result.members.map(member => ({ ...member, name: member.display_name || member.name || member.username })) }
}
function meetingPayload(content: MeetingContent) {
  const agenda = content.agenda
  if (!agenda)
    return content
  const materials = agenda.materials.some(m => m.available === false)
    ? undefined
    : agenda.materials.map(({ id, version, kind }) => ({ id, kind, version: version || "" }))
  return { ...content, agenda: { ...agenda, materials } }
}
export function agendaHistory(id: string, revision: number) {
  return documentRequest<MeetingAgenda>({ url: `/meetings/${id}/agenda/${revision}` })
}
export function prepareMeeting(meeting: Meeting, locale: string, purpose: "agenda" | "review", focus = "") {
  return documentRequest<Pick<MeetingAgenda, "goal" | "topics"> & { briefing: string }>({
    url: airaSkillPath("meeting-preparation", { meeting_id: meeting.id }),
    method: "POST",
    data: { purpose, focus, revision: meeting.revision, language: locale.startsWith("zh") ? "zh" : "en" },
    timeout: 95000,
    metadata: { noRetry: true, showError: false },
  })
}
export function saveMeeting(id: string, projectId: string, content: MeetingContent, revision?: number) {
  return documentRequest<Meeting>({
    url: revision ? `/meetings/${id}` : "/meetings",
    timeout: content.booking?.mode === "feishu" ? 90_000 : undefined,
    method: revision ? "PUT" : "POST",
    data: {
      ...meetingPayload(content),
      ...(revision ? { expected_revision: revision } : { id, project_id: projectId }),
    },
  })
}
export function meetingComments(id: string, page = 1) {
  return documentRequest<{ items: MeetingComment[], total: number }>({
    url: `/meetings/${id}/comments`,
    params: { page },
  })
}
export function addMeetingComment(id: string, requestId: string, body: string, kind: CommentKind = "comment", reply_to?: string) {
  return documentRequest({
    url: `/meetings/${id}/comments`,
    method: "POST",
    data: { id: requestId, body, kind, reply_to },
  })
}
export function linkMeetingWork(id: string, taskId: string, revision: number) {
  return documentRequest<Meeting>({
    url: `/meetings/${id}/work`,
    method: "POST",
    data: { task_id: taskId, expected_revision: revision },
  })
}
export function createMeetingAction(id: string, data: {
  id: string
  expected_revision: number
  title: string
  assignee_user_id: string | null
  planned_end: string | null
}) {
  return documentRequest<Meeting>({ url: `/meetings/${id}/actions`, method: "POST", data })
}

export interface MeetingActionDraft extends WorkContent { id: string }
export function saveMeetingActions(id: string, requestId: string, revision: number, actions: MeetingActionDraft[], existingWorkIds: string[] = []) {
  return documentRequest<Meeting>({ url: `/meetings/${id}/actions/batch`, method: "POST", data: { request_id: requestId, expected_revision: revision, actions, existing_work_ids: existingWorkIds } })
}

export function saveMeetingWithActions(id: string, projectId: string, content: MeetingContent, requestId: string, actions: MeetingActionDraft[], existingWorkIds: string[] = []) {
  return documentRequest<Meeting>({ url: "/meetings/with-actions", timeout: content.booking?.mode === "feishu" ? 90_000 : undefined, method: "POST", data: { meeting: { ...meetingPayload(content), id, project_id: projectId }, actions: { request_id: requestId, expected_revision: 1, actions, existing_work_ids: existingWorkIds } } })
}

export interface MeetingProposal {
  kind?: "agenda" | "minutes"
  title: string
  body: string
  occurred_on: string | null
  actions: string[]
}

export type LibraryKind = "paper" | "knowledge" | "protocol" | "analysis" | "record" | "document"
export interface AiraReference {
  kind: LibraryKind
  id: string
  current?: boolean
  revision?: number
  version?: number | null
  scope?: string
  project?: string
  title: string
}
export type SourceKind = LibraryKind | "meeting" | "work" | "log" | "project" | "external"
export interface ProjectTurn {
  user: string
  reply: string
  partial?: boolean
  sections?: { kind: "finding" | "suggestion" | "clarification", text: string, citations?: number[] }[]
  sources?: { title: string, href: string, kind?: SourceKind, basis?: "abstract" | "pdf" | "metadata", doi?: string, scope?: string, project?: string, revision?: number, version?: string, offsets?: number[], updated_at?: string, number?: number, state?: WorkState, due?: string, assignee?: string }[]
  retrieval?: {
    counts: Partial<Record<SourceKind, number>>
    libraries?: Partial<Record<SourceKind, number>>
    documents?: { href: string }
    work?: { href: string, total: number, done: number, cancelled: number }
  }
}

export interface MeetingConversation {
  private_draft?: import("@/components/aira/private-draft").DraftMeta
  contextWindow?: import("@airalogy/components/chat/modules/context-window").ContextUsage
  id: string
  project_id: string
  meeting_id: string | null
  mode: "draft" | "question"
  turns: ProjectTurn[]
  proposal: MeetingProposal | null
}

export function getMeetingConversation(id: string, signal: AbortSignal) {
  return documentRequest<MeetingConversation>({ url: `/meetings/aira/conversations/${id}`, signal })
}

export function requestProjectTurn(mode: MeetingConversation["mode"], projectId: string, message: string, conversationId: string, meetingId: string | null, expectedTurns: number, requestId: string, signal: AbortSignal, progress: (stage: AiraStage) => void, references: AiraReference[] = []) {
  return airaTurn<MeetingConversation>(airaSkillPath(mode === "draft" ? "project-conversation" : "project-question"), {
    project_id: projectId,
    message,
    conversation_id: conversationId,
    meeting_id: meetingId,
    expected_turns: expectedTurns,
    request_id: requestId,
    ...(mode === "question" ? { time_zone: documentTimeZone() } : {}),
    ...(mode === "question" && references.length ? { references: references.map(({ kind, id, version, current, revision }) => ({ kind, id, version, current, revision })) } : {}),
  }, signal, progress)
}

export type MaterialAudience = "invited" | "meeting" | "selected"
export type MeetingTab = "agenda" | "minutes" | "materials" | "sources"
export interface MeetingAsset {
  id: string
  meeting_id: string
  meeting_title: string
  filename: string
  kind: "file" | "document"
  size_bytes: number
  created_at: string
  audience: MaterialAudience
  own: boolean
  linked: boolean
}
export interface PendingMaterial {
  id: string
  file: File
  kind: MeetingAsset["kind"]
  audience: MaterialAudience
  recipients: string[]
}
export function uploadMeetingAsset(meeting: Meeting, item: PendingMaterial) {
  const data = new FormData()
  data.set("request_id", item.id)
  data.set("revision", String(meeting.revision))
  data.set("file", item.file)
  data.set("kind", item.kind)
  data.set("audience", item.audience)
  for (const id of item.recipients)
    data.append("recipients", id)
  return documentRequest<MeetingAsset>({ url: `/meetings/${meeting.id}/assets`, method: "POST", data })
}
export function meetingLibrary(project: string, kind: MeetingAsset["kind"], q: string, offset: number) {
  return documentRequest<{ items: MeetingAsset[], more: boolean }>({ url: "/meetings/assets/library", params: { project_id: project, kind, q, offset } })
}
function assetUrl(item: MeetingAsset) {
  return `/meetings/${item.meeting_id}/assets/${item.id}`
}
export async function fetchMeetingAsset(item: MeetingAsset) {
  const { data, error } = await request<Blob, "blob">({ url: assetUrl(item), responseType: "blob", metadata: { showError: false } })
  if (error || !data)
    throw error || new Error("Material unavailable")
  return data
}
export function setMaterialLink(item: MeetingAsset, linked: boolean) {
  return documentRequest<{ linked: boolean }>({ url: `${assetUrl(item)}/link`, method: "PUT", params: { linked } })
}
