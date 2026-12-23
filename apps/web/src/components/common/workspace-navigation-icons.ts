import type { TabPaneProps } from "naive-ui/es/tabs"
import type { Component } from "vue"
import KnowledgeIcon from "~icons/tabler/book"
import LiteratureIcon from "~icons/tabler/books"
import OrganizationIcon from "~icons/tabler/building-community"
import OperationsIcon from "~icons/tabler/calculator"
import CalendarIcon from "~icons/tabler/calendar-event"
import DateIcon from "~icons/tabler/calendar-month"
import AnalysisIcon from "~icons/tabler/chart-bar"
import WorkIcon from "~icons/tabler/checklist"
import HubIcon from "~icons/tabler/compass"
import ProtocolsIcon from "~icons/tabler/file-description"
import DocumentsIcon from "~icons/tabler/files"
import ResourcesIcon from "~icons/tabler/flask"
import ProjectsIcon from "~icons/tabler/folders"
import WorkflowIcon from "~icons/tabler/hierarchy"
import HomeIcon from "~icons/tabler/home"
import OverviewIcon from "~icons/tabler/layout-dashboard"
import HelpIcon from "~icons/tabler/lifebuoy"
import MeetingsIcon from "~icons/tabler/messages"
import ResearchIcon from "~icons/tabler/microscope"
import DiaryIcon from "~icons/tabler/notebook"
import StockIcon from "~icons/tabler/package"
import MaterialsIcon from "~icons/tabler/paperclip"
import ConnectIcon from "~icons/tabler/plug-connected"
import SharedLogIcon from "~icons/tabler/report"
import ScenariosIcon from "~icons/tabler/route"
import SettingsIcon from "~icons/tabler/settings"
import AccessIcon from "~icons/tabler/shield-lock"
import CartIcon from "~icons/tabler/shopping-cart"
import StructureIcon from "~icons/tabler/sitemap"
import StarIcon from "~icons/tabler/star"
import PeopleIcon from "~icons/tabler/users"
import GroupsIcon from "~icons/tabler/users-group"
import { h } from "vue"

const icons = new Map<string, Component>([
  ["home", HomeIcon],
  ["my-work", WorkIcon],
  ["work-calendar", DateIcon],
  ["my-meetings", CalendarIcon],
  ["work-reports", SharedLogIcon],
  ["labs-my", OrganizationIcon],
  ["organization-management", OrganizationIcon],
  ["lab-management", OrganizationIcon],
  ["lab-projects", ProjectsIcon],
  ["project-dashboard", ProjectsIcon],
  ["project-starred", StarIcon],
  ["project-overview", OverviewIcon],
  ["lab-research-overview", OverviewIcon],
  ["projects-research-overview", OverviewIcon],
  ["lab-members", PeopleIcon],
  ["project-members", PeopleIcon],
  ["lab-groups", GroupsIcon],
  ["lab-organization", StructureIcon],
  ["lab-access", AccessIcon],
  ["lab-settings", SettingsIcon],
  ["project-settings", SettingsIcon],
  ["protocol-settings", SettingsIcon],
  ["lab-knowledge", LiteratureIcon],
  ["project-knowledge", KnowledgeIcon],
  ["project-literature", LiteratureIcon],
  ["knowledge-home", KnowledgeIcon],
  ["lab-resources", ResourcesIcon],
  ["lab-records", SharedLogIcon],
  ["project-records", DiaryIcon],
  ["protocol-records", DiaryIcon],
  ["profile-records", DiaryIcon],
  ["project-protocols", ProtocolsIcon],
  ["protocols-my", ProtocolsIcon],
  ["protocol-detail", ProtocolsIcon],
  ["project-documents", DocumentsIcon],
  ["research-documents", DocumentsIcon],
  ["project-work", WorkIcon],
  ["project-meetings", MeetingsIcon],
  ["protocol-discussions", MeetingsIcon],
  ["project-inventory", StockIcon],
  ["stock", StockIcon],
  ["purchases", CartIcon],
  ["project-materials", MaterialsIcon],
  ["project-analysis", AnalysisIcon],
  ["lab-finance", OperationsIcon],
  ["lab-operations", OperationsIcon],
  ["project-operations", OperationsIcon],
  ["project-research", ResearchIcon],
  ["project-workflows", WorkflowIcon],
  ["project-scenarios", ScenariosIcon],
  ["external-access", ConnectIcon],
  ["hub", HubIcon],
  ["help", HelpIcon],
])

function renderIcon(icon: Component) {
  return h(icon, { "aria-hidden": "true", "focusable": "false", "style": { width: "16px", height: "16px", flexShrink: 0 } })
}

export function WorkspaceNavIcon({ name }: { name: string }) {
  const icon = icons.get(name)
  return icon ? renderIcon(icon) : null
}

export function workspaceMenuIcon({ key }: { key?: string | number }) {
  return typeof key === "string" ? WorkspaceNavIcon({ name: key }) : null
}

export function workspaceTabLabel(pane: TabPaneProps) {
  const icon = typeof pane.name === "string" && icons.get(pane.name)
  const label = pane.tab
  if (!icon || label == null)
    return label
  return () => h("span", { class: "inline-flex items-center gap-1.5 whitespace-nowrap" }, [
    renderIcon(icon),
    typeof label === "function" ? label() : label,
  ])
}
