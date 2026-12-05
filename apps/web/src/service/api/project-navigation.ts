import type { Layout, NavigationSettings, Scope } from "@/utils/projectNavigation"
import { documentRequest } from "./research-documents"

export function getNavigation(id: string) {
  return documentRequest<NavigationSettings>({ url: `/projects/${id}/navigation` })
}
export function saveNavigation(id: string, scope: Scope, pinned: Layout, previous: Layout) {
  return documentRequest<{ pinned: Layout }>({
    method: "PUT",
    url: `/projects/${id}/navigation/${scope}`,
    data: { pinned, previous },
  })
}
