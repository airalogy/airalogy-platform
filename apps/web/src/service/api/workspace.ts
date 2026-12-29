import { baseURL } from "@/service/request"
import { localStg } from "@/utils/storage"
import { documentRequest } from "./research-documents"

export interface ProjectVisitInput {
  kind: "project" | "protocol" | "recording" | "record" | "document" | "editor"
  section?: "meetings" | "records" | "work" | "overview" | "protocols" | "documents" | "materials" | "knowledge" | "literature"
  project_id?: string
  lab_uid?: string
  project_uid?: string
  protocol_uid?: string
  protocol_version?: string
  resource_id?: string
  record_version?: number
}
export interface WorkspaceProject {
  id: string
  uid: string
  name: string
  lab_uid: string
  lab_name: string
  visited_at: string | null
  pinned_id: number | null
  target: null | {
    kind: ProjectVisitInput["kind"]
    section?: ProjectVisitInput["section"]
    title: string | null
    protocol_id?: string
    protocol_version?: string
    record_number?: number
    finished?: boolean
    route: { name: "project-meetings" | "project-records" | "project-work" | "project-overview" | "project-protocols" | "project-documents" | "project-materials" | "project-knowledge" | "project-literature" | "research-document-detail" | "protocol-detail" | "protocol-editor" | "protocol-record-report", params: Record<string, string>, query?: Record<string, string> }
  }
}

let pendingVisit: Promise<unknown> = Promise.resolve()
export function captureProjectVisit(input: ProjectVisitInput) {
  const token = localStg.get("token")
  if (!token)
    return
  // Separate from route-cancelled reads so a quick return Home still records the visit.
  pendingVisit = pendingVisit.catch(() => {}).then(async () => {
    if (localStg.get("token") !== token)
      return
    const response = await fetch(`${baseURL.replace(/\/$/, "")}/workspace/project-visits`, {
      method: "POST",
      headers: { "Auth-Token": token, "Content-Type": "application/json" },
      body: JSON.stringify(input),
      keepalive: true,
      signal: AbortSignal.timeout(5000),
    })
    if (response.ok && localStg.get("token") === token) {
      const { project } = await response.json()
      if (project && localStg.get("token") === token)
        window.dispatchEvent(new CustomEvent("workspace-visit", { detail: project }))
    }
  }).catch(() => {})
}

export async function recentProjectWorkspaces() {
  await pendingVisit
  return documentRequest<{ items: WorkspaceProject[] }>({ url: "/workspace/recent-projects" })
}
export function unfinishedWorkspaceItems(includeHome: boolean) {
  return documentRequest<{ items: WorkspaceProject[], home_items?: WorkspaceProject[] }>({
    url: "/workspace/unfinished-work",
    params: includeHome ? { include_home: true } : undefined,
  })
}
export function resolveDraftDestinations(protocol_ids: string[]) {
  return documentRequest<{ items: WorkspaceProject[] }>({ url: "/workspace/draft-destinations", method: "POST", data: { protocol_ids } })
}

export function getNavigationPins(signal: AbortSignal) {
  return documentRequest<{ pinned: string[] }>({ url: "/workspace/navigation", signal })
}

export function setNavigationPin(entry: string, pinned: boolean, signal: AbortSignal) {
  return documentRequest<{ pinned: string[] }>({
    url: "/workspace/navigation",
    method: "PUT",
    data: { entry, pinned },
    signal,
  })
}
