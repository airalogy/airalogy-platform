import { request } from "@/service/request"
import { defineStore } from "pinia"
import { ref, shallowRef } from "vue"

export interface ModuleItem {
  key: string
  group: string
  permission: string
  layer: "core" | "module" | "kit" | "integration"
  control: "switch" | "fixed" | "settings"
  entries: string[]
  ready: boolean
  requested: boolean
  enabled: boolean
  missing: string[]
}
interface Catalog {
  organization_id: string
  uid: string
  can_manage: boolean
  unavailable_entries: string[]
  revision: number
  items: ModuleItem[]
}

// Controls discovery only. Resource permissions and organization write policy live in the API.
export const useOrganizationModules = defineStore("organization-modules", () => {
  const catalog = shallowRef<Catalog>()
  const failed = ref(false)
  const saving = ref("")
  let scope = ""
  let sequence = 0

  function enabled(key: string) {
    return catalog.value?.items.find(item => item.key === key)?.enabled ?? true
  }

  function allows(entry: string) {
    return !catalog.value?.unavailable_entries?.includes(entry)
      && !catalog.value?.items.some(item => !item.enabled && item.entries.includes(entry))
  }

  async function refresh() {
    if (!scope || saving.value)
      return
    const current = ++sequence
    const { data } = await request<Catalog>({
      url: `/organizations/uid/${encodeURIComponent(scope)}/modules`,
      metadata: { showError: false },
    })
    if (current !== sequence)
      return
    failed.value = data?.uid !== scope
    if (data?.uid === scope)
      catalog.value = data
  }

  function load(uid: string) {
    ++sequence
    scope = uid
    catalog.value = undefined
    saving.value = ""
    failed.value = false
    return refresh()
  }

  async function change(key: string, value: boolean, revision: number) {
    const previous = catalog.value
    if (!previous?.can_manage || saving.value)
      return
    if (previous.revision !== revision)
      return "conflict"
    saving.value = key
    const current = ++sequence
    const { data } = await request<Catalog>({
      url: `/organizations/${previous.organization_id}/modules/${key}`,
      method: "PUT",
      data: { enabled: value, revision },
      metadata: { showError: false },
    })
    if (current !== sequence)
      return
    saving.value = ""
    if (data?.uid === scope) {
      catalog.value = data
      failed.value = false
      return "saved"
    }
    await refresh()
    if (scope === previous.uid)
      return catalog.value?.revision !== revision ? "conflict" : "error"
  }

  return { catalog, failed, saving, enabled, allows, change, load, refresh }
})
