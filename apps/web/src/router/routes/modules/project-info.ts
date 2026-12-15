import type { CustomRoute, ProjectInfoNameKey } from "#/page-route"
import type { RouteMeta } from "vue-router"

// Common path pattern for project routes
const PROJECT_PATH = "/orgs/:labUid([\\w-]+)/projects/:projectUid([\\w-_]+)"

// Common meta configuration for project routes
function createProjectMeta(title: string, i18nKey: I18n.I18nKey = "page.project.diary"): RouteMeta {
  return {
    i18nKey,
    title,
    hideInMenu: true,
  }
}

export const projectInfoRoute: CustomRoute<ProjectInfoNameKey> = {
  path: PROJECT_PATH,
  meta: { ...createProjectMeta("Project Info", "page.labs.projects"), allowGuest: true },
  redirect: { name: "project-overview" },
  component: () => import("@/views/project/layout.vue"),
  children: [
    { path: "inventory", name: "project-inventory", meta: { ...createProjectMeta("Project inventory usage", "page.stock.projectUsage"), allowGuest: false }, component: () => import("@/views/project/inventory.vue") },
    { path: "operations", name: "project-operations", meta: { title: "Project operations", i18nKey: "page.operations.book", allowGuest: false }, component: () => import("@/views/project-operations/book.vue") },
    { path: "meetings", name: "project-meetings", meta: { ...createProjectMeta("Meetings", "page.meetings.title"), allowGuest: false }, component: () => import("@/views/meetings/index.vue") },
    { path: "work", name: "project-work", meta: { ...createProjectMeta("R&D Work", "page.projectWork.title"), allowGuest: false }, component: () => import("@/views/project-work/index.vue") },
    {
      path: "overview",
      name: "project-overview",
      meta: { ...createProjectMeta("Project Overview", "page.researchDocuments.overview"), allowGuest: true },
      component: () => import("@/views/research-documents/project-workspace.vue"),
    },
    {
      path: "documents",
      name: "project-documents",
      meta: { ...createProjectMeta("Research Documents", "page.researchDocuments.title"), allowGuest: false },
      component: () => import("@/views/research-documents/project-workspace.vue"),
    },
    {
      path: "materials",
      name: "project-materials",
      meta: { ...createProjectMeta("Research Materials", "page.researchDocuments.materials"), allowGuest: false },
      component: () => import("@/views/research-documents/project-workspace.vue"),
    },
    {
      path: "scenarios",
      name: "project-scenarios",
      meta: { ...createProjectMeta("Scenario Workbench", "page.scenarioKits.workbench"), allowGuest: false },
      component: () => import("@/views/scenario-kits/index.vue"),
    },
    {
      path: "protocols",
      name: "project-protocols",
      meta: { ...createProjectMeta("Project Work Protocols", "page.project.protocols"), allowGuest: true },
      component: () => import("@/views/project/protocols.vue"),
    },
    {
      path: "records",
      name: "project-records",
      meta: { ...createProjectMeta("Project Records", "page.recordDiary.tab"), allowGuest: false },
      component: () => import("@/views/record-diary/index.vue"),
    },
    {
      path: "literature",
      name: "project-literature",
      meta: { ...createProjectMeta("Project Literature Library", "page.knowledge.projectLibrary"), allowGuest: false },
      component: () => import("@/views/knowledge/index.vue"),
    },
    {
      path: "knowledge",
      name: "project-knowledge",
      meta: { ...createProjectMeta("Project Knowledge", "page.knowledge.projectKnowledge"), allowGuest: false },
      component: () => import("@/views/knowledge/index.vue"),
    },
    {
      path: "research",
      name: "project-research",
      meta: { ...createProjectMeta("Research automation", "page.research.projectTitle"), allowGuest: false },
      component: () => import("@/views/research/index.vue"),
    },
    {
      path: "workflows",
      name: "project-workflows",
      meta: { ...createProjectMeta("Project Workflows", "page.workflowDefinitions.title"), allowGuest: false },
      component: () => import("@/views/workflow-definitions/index.vue"),
    },
    {
      path: "analysis",
      name: "project-analysis",
      meta: { ...createProjectMeta("Project Analysis", "page.analysis.title"), allowGuest: false },
      component: () => import("@/views/analysis/index.vue"),
    },
    {
      path: "members",
      name: "project-members",
      meta: { ...createProjectMeta("Project Team", "page.project.members"), allowGuest: false },
      component: () => import("@/views/project/members.vue"),
    },
    {
      path: "settings",
      name: "project-settings",
      meta: { ...createProjectMeta("Project Settings", "page.project.settings"), allowGuest: false },
      component: () => import("@/views/project/settings.vue"),
    },
  ],
}
