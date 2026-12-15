/** Presentation only: every destination still enforces its existing API permissions. */
export const singleLabSharedEntries = [
  { name: "lab-knowledge", label: "page.singleLabWorkspace.knowledge" },
  { name: "lab-resources", label: "page.resourceLibrary.title" },
  { name: "lab-records", label: "page.singleLabWorkspace.log" },
] as const

export const singleLabManagementRoutes = new Set(["lab-members", "lab-organization", "lab-access", "lab-settings", "lab-groups"])

export function singleLabManagementEntries(structured: boolean, canManageLab: boolean) {
  return [
    { name: "lab-members", label: "page.labs.access.peopleAndTeams" },
    ...(structured ? [{ name: "lab-access", label: "page.labs.access.title" }] : []),
    ...(canManageLab ? [{ name: "lab-settings", label: "page.labs.settings" }] : []),
  ] as { name: App.Global.RouteNameKey, label: I18n.I18nKey }[]
}
