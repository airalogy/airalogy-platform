import { documentRequest } from "./research-documents"

export interface ProjectPerson {
  id: string
  project_id: string
  name: string
  organization: string
  user_id: string | null
  revision: number
  display_name?: string
  assigned_count?: number
  work_count?: number
  collaboration_count?: number
  can_edit?: boolean
}
export interface ProjectDirectory {
  people: ProjectPerson[]
  can_manage_accounts: boolean
  can_write: boolean
}

// Share reads within one render of a batch of action rows. The router cancels
// outstanding requests on navigation, so never share them across renders.
const pending = new Map<string, Promise<ProjectDirectory>>()
export function listProjectPeople(projectId: string) {
  const current = pending.get(projectId)
  if (current)
    return current
  const request = documentRequest<ProjectDirectory>({ url: "/project-people", params: { project_id: projectId } })
  pending.set(projectId, request)
  queueMicrotask(() => pending.delete(projectId))
  return request
}
export function createProjectPerson(projectId: string, id: string, name: string, organization: string) {
  return documentRequest<ProjectPerson>({ url: "/project-people", method: "POST", data: { project_id: projectId, id, name, organization } })
}
export function updateProjectPerson(person: ProjectPerson, userId: string | null) {
  return documentRequest<ProjectPerson>({ url: `/project-people/${person.id}`, method: "PUT", data: { name: person.name, organization: person.organization, user_id: userId, expected_revision: person.revision } })
}

export interface ProjectTeam {
  additional_members: { id: string, name: string, username: string, display_name?: string, avatar_url?: string | null }[]
  participants: Pick<ProjectPerson, "id" | "name" | "organization">[]
}

export function getProjectTeam(projectId: string) {
  return documentRequest<ProjectTeam>({ url: "/project-people/team", params: { project_id: projectId } })
}

export interface ProjectMemberCandidate {
  id: string
  username: string
  display_name: string
}

export function getProjectMemberCandidates(projectId: string, q: string, page: number) {
  return documentRequest<{ users: ProjectMemberCandidate[], has_more: boolean }>({
    url: `/projects/${projectId}/member-candidates`,
    params: { q, page },
  })
}

export function addOrganizationProjectMembers(projectId: string, members: { user_id: string, role: number }[]) {
  return documentRequest<{ added: number, already_members: number }>({
    url: `/projects/${projectId}/organization-members`,
    method: "POST",
    data: members,
  })
}
