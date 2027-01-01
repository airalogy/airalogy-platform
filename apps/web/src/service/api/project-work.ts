import type { MeetingLink } from "./my-work"
import { documentRequest } from "./research-documents"

export const workStates = [
  "pending",
  "in_progress",
  "on_hold",
  "blocked",
  "in_review",
  "done",
  "cancelled",
] as const
export const workSorts = ["updated_desc", "created_desc", "created_asc", "due", "updated_asc"] as const
export type WorkSort = (typeof workSorts)[number]
export const workKinds = ["requirement", "task", "bug", "milestone"] as const
export type WorkState = (typeof workStates)[number]
export interface WorkEvidence {
  kind:
    | "document"
    | "protocol"
    | "record"
    | "file"
    | "analysis"
    | "research_task"
    | "external"
    | "unavailable"
  id?: string
  version?: string
  label?: string
  href?: string
  protocol_uid?: string
  available?: boolean
}
export interface WorkContent {
  plan_week?: string | null
  long_term?: boolean
  title: string
  kind: (typeof workKinds)[number]
  state: WorkState
  goal: string
  acceptance: string
  priority: "low" | "normal" | "high" | "urgent"
  assignee_user_id: string | null
  collaborator_ids: string[]
  assignee_person_id: string | null
  collaborator_person_ids: string[]
  deadline_note: string
  planned_start: string | null
  planned_end: string | null
  blocker: string
  next_work_id: string | null
  planned_protocol: WorkEvidence | null
  next_step: string
  dependency_ids: string[]
  evidence: WorkEvidence[]
}
export interface WorkReference {
  id: string
  work_number?: number | null
  state: WorkState
  title: string
  assignee_name?: string | null
  href: string
}
export interface ProjectWork extends WorkContent {
  prerequisites?: (WorkReference | null)[]
  dependents?: WorkReference[]
  resume_state?: WorkState | null
  work_number?: number | null
  assignee_name?: string | null
  next_work_title?: string
  recordings?: WorkEvidence[]
  meetings?: MeetingLink[]
  people_snapshot?: { id: string, name: string, organization: string }[]
  id: string
  project_id: string
  revision: number
  created_by_user_id: string
  created_at: string
  updated_at: string
  completed_at?: string | null
  can_write?: boolean
  can_approve?: boolean
  project_name?: string
  project_uid?: string
  lab_uid?: string
}
export interface WorkEvent {
  id: string
  kind: "created" | "updated" | "comment" | "progress" | "decision" | "test" | "acceptance"
  actor: string | null
  actor_account?: { id: string, username: string } | null
  created_at: string
  payload: {
    external_connection?: string
    body?: string
    rationale?: string
    scope?: string
    outcome?: string
    occurred_at?: string | null
    reply_to?: string
    reply_preview?: { actor: string | null, body: string }
    supersedes?: string
    reason?: string
    state?: WorkState
    previous_state?: WorkState
    state_changed?: boolean
    schedule_changed?: boolean
    previous_plan?: Pick<WorkContent, "plan_week" | "long_term" | "planned_end">
    planned_end?: string | null
    plan_week?: string | null
    long_term?: boolean
    source_revision?: number
    snapshot?: ProjectWork
    evidence?: WorkEvidence[]
  }
}
export function blankWork(): WorkContent {
  return {
    title: "",
    kind: "task",
    state: "pending",
    goal: "",
    acceptance: "",
    priority: "normal",
    assignee_user_id: null,
    collaborator_ids: [],
    assignee_person_id: null,
    collaborator_person_ids: [],
    deadline_note: "",
    plan_week: null,
    long_term: false,
    planned_start: null,
    planned_end: null,
    blocker: "",
    next_step: "",
    planned_protocol: null,
    next_work_id: null,
    dependency_ids: [],
    evidence: [],
  }
}
export function workContent(item: WorkContent): WorkContent {
  const content = Object.fromEntries(
    Object.keys(blankWork()).map(key => [key, item[key as keyof WorkContent] ?? blankWork()[key as keyof WorkContent]]),
  ) as unknown as WorkContent
  // A linked account is projected for older readers. Keep one writable owner.
  if (content.assignee_person_id)
    content.assignee_user_id = null
  return content
}
export function evidencePayload(items: WorkEvidence[]) {
  return items
    .map(({ kind, id, version, label }) => ({
      kind,
      id,
      version: version || "",
      label: label || "",
    }))
}
export function listProjectWork(params: {
  project_id?: string
  state?: WorkState
  mine?: boolean
  person_id?: string
  assignee_id?: string
  overview_order?: boolean
  active_only?: boolean
  sort?: WorkSort
  group_hold?: boolean
  since?: string
  until?: string
  q?: string
  page?: number
  page_size?: number
}) {
  return documentRequest<{ items: ProjectWork[], total: number, can_write: boolean }>({
    url: "/project-work",
    params,
  })
}
export function getProjectWork(id: string) {
  return documentRequest<ProjectWork>({ url: `/project-work/${id}` })
}
export function saveProjectWork(
  item: WorkContent,
  id: string,
  projectId: string,
  revision: number,
  requestId: string,
  reason: string,
  follow?: { follow_from: string, source_revision: number },
) {
  return documentRequest<ProjectWork>({
    url: revision ? `/project-work/${id}` : "/project-work",
    method: revision ? "PUT" : "POST",
    data: {
      ...item,
      planned_protocol: item.planned_protocol?.kind === "unavailable" ? undefined : item.planned_protocol ? evidencePayload([item.planned_protocol])[0] : null,
      planned_start: item.planned_start || null,
      planned_end: item.planned_end || null,
      evidence: evidencePayload(item.evidence),
      ...(revision
        ? { expected_revision: revision, request_id: requestId, change_reason: reason }
        : { id, project_id: projectId, ...follow }),
    },
  })
}
export function scheduleProjectWork(id: string, data: {
  expected_revision: number
  request_id: string
  change_reason: string
  planned_end: string | null
  plan_week: string | null
  long_term: boolean
}) {
  return documentRequest<ProjectWork>({ url: `/project-work/${id}/schedule`, method: 'PATCH', data })
}

export function moveProjectWork(id: string, data: {
  state: WorkState
  expected_revision: number
  request_id: string
  change_reason: string
  blocker?: string
  acceptance?: string
}) {
  return documentRequest<ProjectWork>({ url: `/project-work/${id}/state`, method: "PATCH", data })
}

export async function projectWorkMembers(projectId: string) {
  const result = await documentRequest<{ members: { id: string, name: string, username: string, display_name?: string, avatar_url?: string | null }[] }>({
    url: "/project-work/members",
    params: { project_id: projectId },
  })
  return { members: result.members.map(member => ({ ...member, name: member.display_name || member.name || member.username })) }
}
export function projectWorkSources(projectId: string, kind: string, q = "") {
  return documentRequest<{ items: WorkEvidence[], limited: boolean }>({
    url: "/project-work/sources",
    params: { project_id: projectId, kind, q },
  })
}
export function projectWorkHistory(id: string, page = 1) {
  return documentRequest<{ events: WorkEvent[], total: number }>({
    url: `/project-work/${id}/activity`,
    params: { page },
  })
}
export function addWorkActivity(
  id: string,
  data: {
    request_id: string
    expected_revision: number
    kind: string
    body: string
    rationale: string
    scope: string
    outcome: string | null
    occurred_at: string | null
    reply_to?: string | null
    supersedes: string | null
    evidence: WorkEvidence[]
  },
) {
  return documentRequest<{ revision: number }>({
    url: `/project-work/${id}/activity`,
    method: "POST",
    data: { ...data, evidence: evidencePayload(data.evidence) },
  })
}
export function workDocumentSnapshot(projectId: string, id: string, version: string) {
  return documentRequest<{ snapshot: Record<string, unknown> }>({
    url: `/project-work/document-snapshot/${id}/${version}`,
    params: { project_id: projectId },
  })
}

export function workProtocolSnapshot(projectId: string, id: string, version: string) {
  return documentRequest<{ snapshot: Record<string, unknown> }>({
    url: `/project-work/protocol-snapshot/${id}/${encodeURIComponent(version)}`,
    params: { project_id: projectId },
  })
}
