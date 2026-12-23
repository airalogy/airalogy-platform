import type { ComputedRef } from "vue"
import type { RouteLocationRaw } from "vue-router"
import { getNavigationPins, setNavigationPin } from "@/service/api/workspace"
import { useAuthStore } from "@/store/modules/auth"
import { useEventListener } from "@vueuse/core"

export interface NavigationEntry {
  key: string
  label: string
  to: RouteLocationRaw
  group?: string
  heading?: string
}

export function useNavigationPins(available: ComputedRef<NavigationEntry[]>) {
  const auth = useAuthStore()
  const keys = ref<string[]>([])
  const pinned = computed(() => keys.value.flatMap(key => available.value.filter(item => item.key === key)))
  const busy = ref(false)
  const error = ref<"load" | "save" | null>(null)
  let controller: AbortController | undefined

  async function sync(key?: string) {
    if (!auth.isLogin || !auth.userInfo.id || busy.value)
      return
    if (key && (error.value === "load" || !available.value.some(item => item.key === key)))
      return
    const request = new AbortController()
    controller = request
    busy.value = true
    try {
      const data = key
        ? await setNavigationPin(key, !keys.value.includes(key), request.signal)
        : await getNavigationPins(request.signal)
      if (!request.signal.aborted) {
        keys.value = data.pinned
        error.value = null
      }
    }
    catch {
      if (!request.signal.aborted)
        error.value = key ? "save" : "load"
    }
    finally {
      if (!request.signal.aborted)
        busy.value = false
    }
  }

  function refresh() {
    void sync()
  }
  watch(() => auth.isLogin && auth.userInfo.id, (_, __, cleanup) => {
    cleanup(() => controller?.abort())
    keys.value = []
    busy.value = false
    error.value = null
    refresh()
  }, { immediate: true })
  useEventListener("focus", refresh)

  return { pinned, busy, error, toggle: sync, refresh }
}
