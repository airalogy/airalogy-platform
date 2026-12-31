import { request } from "@/service/request"
import { organizationUid } from "@/service/request/organization"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"

interface Account {
  id?: string | number
  name?: string | null
  username?: string | null
}
interface Identity {
  name: string | null
  organization: string | null
}

// Coalesce only concurrent lookups. Do not persist directory data across visits.
const pending = new Map<string, Promise<Identity | null>>()

async function resolveIdentity(viewer: string, target: string, uid: string) {
  const key = JSON.stringify([viewer, target, uid])
  const existing = pending.get(key)
  if (existing)
    return existing
  const lookup = request<Identity>({
    url: "/users/display-name",
    params: { user_id: target, organization_uid: uid || undefined },
  }).then(({ data }) => data ?? null).finally(() => pending.delete(key))
  pending.set(key, lookup)
  return lookup
}

export function useNameScope(resourceUid?: () => string | undefined) {
  const instance = useInstanceStore()
  const route = useRoute()
  const uid = computed(() => {
    if (instance.isSingleOrganization)
      return ""
    const context = resourceUid?.() || route.params.labUid || (route.params.username && route.query.organization)
    return typeof context === "string" && context ? context : organizationUid.value
  })
  const profileQuery = computed(() => uid.value ? { organization: uid.value } : undefined)
  return { uid, profileQuery }
}

export function useAccountName(profile?: () => Account | null | undefined) {
  const auth = useAuthStore()
  const instance = useInstanceStore()
  const { uid, profileQuery } = useNameScope()
  const account = computed(() => profile ? profile() : auth.userInfo)
  const identity = shallowRef<Identity | null>(null)
  const assigned = computed(() => identity.value?.name || "")
  const organization = computed(() => identity.value?.organization)
  const accountName = computed(() => assigned.value || account.value?.name?.trim() || account.value?.username || "")

  watch([() => auth.userInfo.id, () => account.value?.id, uid, () => instance.isSingleOrganization], async ([viewer, target, scope, single], _, onCleanup) => {
    identity.value = null
    if (!viewer || !target || (!scope && !single))
      return
    let stale = false
    onCleanup(() => {
      stale = true
    })
    const result = await resolveIdentity(String(viewer), String(target), scope)
    if (!stale)
      identity.value = result
  }, { immediate: true, flush: "sync" })

  return { accountName, assigned, organization, profileQuery }
}
