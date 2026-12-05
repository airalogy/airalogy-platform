import type { ComputedRef, InjectionKey } from "vue"

// The order of this catalog is the starting layout for existing projects.
export const projectSections = [
  ["project-overview", "page.researchDocuments.overview"],
  ["project-protocols", "page.project.tab.protocols"],
  ["project-documents", "page.documentUx.documents"],
  ["project-literature", "page.knowledge.literature"],
  ["project-work", "page.project.tab.work"],
  ["project-meetings", "page.meetings.title"],
  ["project-members", "page.project.members"],
  ["project-materials", "page.researchDocuments.materials"],
  ["project-knowledge", "page.knowledge.title"],
  ["project-inventory", "page.stock.projectUsage"],
  ["project-analysis", "page.analysis.title"],
  ["project-operations", "page.project.tab.operations"],
  ["project-workflows", "page.workflowDefinitions.title"],
  ["project-scenarios", "page.scenarioKits.workbench"],
  ["project-records", "page.recordDiary.tab"],
] as const

export type Section = typeof projectSections[number][0]
export type Scope = "personal" | "default"
export type Layout = Section[] | null
export interface NavigationSettings {
  default: Layout
  personal: Layout
  can_edit_default: boolean
}
const initiallyInMore = new Set<Section>(["project-operations", "project-workflows", "project-scenarios", "project-records"])
export const platformLayout = projectSections.map(([id]) => id).filter(id => !initiallyInMore.has(id))
export function pinnedSections(settings?: NavigationSettings | null) {
  return settings?.personal ?? settings?.default ?? platformLayout
}
export function routeSection(name: unknown) {
  return name === "project-research" ? "project-work" : name
}

export const defaultNavigationKey: InjectionKey<{
  available: ComputedRef<boolean>
  open: () => void
}> = Symbol("project-default-navigation")
