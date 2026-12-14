import type { RouteRecordRaw } from "vue-router"

export type RootNameKey = "root"
export type AuthRouteNameKey = "auth" | "login" | "sign-up" | "forget-password" | "instance-setup" | "join-lab" | "password-reset"
export type UserProfileNameKey = "user-profile" | "user-profile" | "profile-settings" | "profile-groups" | "profile-questions" | "profile-answers" | "profile-starred" | "profile-protocols" | "profile-records"
export type HomeNameKey = "home" | "my-work" | "activity-review"
export type HelpNameKey = "help-center"
export type ResearchNameKey = "research-tasks" | "research-work-items" | "research-work-item-detail" | "research-approvals" | "research-notifications" | "research-task-detail"
export type KnowledgeNameKey = "knowledge-home"
export type ProjectsNameKey = "projects" | "project-dashboard" | "projects-research-overview" | "project-starred"
export type LabsNameKey = "labs" | "labs-my" | "labs-public"
export type LabInfoNameKey = "lab-projects" | "lab-knowledge" | "lab-records" | "lab-research-overview" | "lab-finance" | "lab-operations" | "lab-resources" | "lab-members" | "lab-groups" | "lab-organization" | "lab-teams" | "lab-access" | "lab-settings"
export type GroupsNameKey = "lab-group-projects" | "lab-group-members" | "lab-group-settings"
export type ProjectInfoNameKey = "project-meetings" | "project-inventory" | "project-work" | "project-overview" | "project-documents" | "project-literature" | "project-materials" | "project-protocols" | "project-knowledge" | "project-research" | "project-workflows" | "project-scenarios" | "project-analysis" | "project-records" | "project-operations" | "project-members" | "project-settings"
export type ProtocolNameKey = "protocols" | "protocols-my"
export type ProtocolInfoNameKey = "protocol-info" | "protocol-discussion-detail" | "protocol-discussion-edit" | "protocol-records" | "protocol-detail" | "protocol-discussions" | "protocol-settings" | "protocol-record-report" | "protocol-info-apply-protocol"
export type ProtocolRecordNameKey = "add-protocol-record" | "add-protocol-record-from-workflow"
export type AuthorizeNameKey = "authorize"
export type ExceptionNameKey = "not-found" | "no-permission" | "server-error" | "path-not-found" | "403" | "404" | "500" | "lab-not-found" | "project-not-found" | "protocol-not-found"
export type HubNameKey = "hub" | "hub-list" | "hub-detail" | "hub-search" | "hub-publish" | "hub-detail-protocol" | "hub-detail-record" | "hub-detail-discussion"
export type AdminNameKey = "admin" | "admin-dashboard" | "admin-analytics" | "admin-users" | "admin-users-list" | "admin-user-roles" | "admin-permissions" | "admin-content" | "admin-system"
export type AdminMenuNameKey = "admin-overview" | "admin-analytics" | "admin-users-list" | "admin-user-roles" | "admin-permissions" | "admin-labs" | "admin-projects" | "admin-protocols" | "admin-settings" | "admin-logs" | "admin-monitoring"
export type SearchNameKey =
  | "search"
  | "search-index"
  | "search-protocol"
  | "search-record"
  | "search-discussion"
export type DemoNameKey = "organization-demo"

export type RouteNameKey = "guest-workspace" | "shared-publication" | "research-documents" | "research-document-detail" | RootNameKey | HomeNameKey | HelpNameKey | ResearchNameKey | KnowledgeNameKey | AuthRouteNameKey | UserProfileNameKey | ProjectsNameKey | LabsNameKey | LabInfoNameKey | GroupsNameKey | ProjectInfoNameKey | ProtocolNameKey | ProtocolInfoNameKey | ProtocolRecordNameKey | AuthorizeNameKey | ExceptionNameKey | HubNameKey | SearchNameKey | DemoNameKey | "protocol-editor" | "protocol-editor-playground" | "excel-editor" | AdminNameKey | AdminMenuNameKey | "global-chat"

export type CustomRoute<T extends RouteNameKey = RouteNameKey> = RouteRecordRaw & {
  name?: T
  // path: string
  // redirect?: string
  // meta: {
  //   title: string
  //   i18nKey?: string
  //   icon?: string
  //   constant?: boolean
  //   order?: number
  // }
  children?: CustomRoute[]
}
