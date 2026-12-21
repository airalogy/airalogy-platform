import type { SystemVersion } from "@/service/api/instance"
import { $t } from "@/locales"
import { fetchSystemVersion } from "@/service/api/instance"
import { computed, onMounted, readonly, ref, shallowRef } from "vue"

const systemInfo = shallowRef<SystemVersion | null>(null)
const loading = ref(false)
const error = ref(false)
let request: Promise<void> | undefined

/** Runtime identity is shared by the sidebar, About dialog and public footer for this page session. */
export function useSystemVersion() {
  function load() {
    if (!request) {
      loading.value = true
      request = (async () => {
        try {
          const result = await fetchSystemVersion()
          systemInfo.value = result.data ?? null
          error.value = !systemInfo.value?.version
        }
        catch {
          error.value = true
        }
        finally {
          loading.value = false
        }
      })()
    }
    return request
  }
  onMounted(load)
  const versionLabel = computed(() => {
    if (error.value)
      return $t("common.footer.versionUnavailable")
    const version = systemInfo.value?.version
    if (!version)
      return $t("common.footer.versionLoading")
    return version === "development" ? $t("common.footer.developmentBuild") : `v${version.replace(/^v/, "")}`
  })
  const buildLabel = computed(() => {
    if (import.meta.env.DEV)
      return $t("common.footer.localDevelopment")
    return systemInfo.value?.dirty ? $t("page.about.systemInfo.dirtyBuild") : ""
  })
  return { systemInfo: readonly(systemInfo), loading: readonly(loading), error: readonly(error), versionLabel, buildLabel }
}
