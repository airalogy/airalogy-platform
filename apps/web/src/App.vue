<template>
  <n-config-provider
    :theme-overrides="themeStore.naiveTheme"
    :locale="naiveLocale"
    :date-locale="naiveDateLocale"
    inline-theme-disabled
    class="h-full"
  >
    <app-provider>
      <router-view v-slot="{ Component }">
        <component :is="Component" :key="route.name === 'protocol-editor' ? route.path : undefined" />
      </router-view>
    </app-provider>
  </n-config-provider>
</template>

<script setup lang="ts">
import { DEFAULT_LOCALE } from "@/locales"
import { naiveDateLocales, naiveLocales } from "@/locales/naive"
import { useAppStore } from "@/store/modules/app"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"
import { useOrganizationModules } from "@/store/modules/organizationModules"
import { useThemeStore } from "@airalogy/composables/theme"

defineOptions({
  name: "App",
})
const features = useOrganizationModules()
const themeStore = useThemeStore()
const authStore = useAuthStore()
const appStore = useAppStore()
const instanceStore = useInstanceStore()
const route = useRoute()
watch([() => instanceStore.isSingleLab ? instanceStore.organization?.uid : route.params.labUid, () => authStore.token], ([uid, token]) => {
  const organizationUid = token && typeof uid === "string" ? uid : ""
  void instanceStore.loadOrganizationAI(organizationUid)
  void features.load(organizationUid)
}, { immediate: true })

const naiveLocale = computed(() => naiveLocales[appStore.locale] || naiveLocales[DEFAULT_LOCALE])
const naiveDateLocale = computed(() => naiveDateLocales[appStore.locale] || naiveDateLocales[DEFAULT_LOCALE])

onMounted(async () => {
  window.addEventListener("focus", features.refresh)
  window.addEventListener("operations-settings-changed", features.refresh)
  await authStore.getUserAvatar()
})
onUnmounted(() => {
  window.removeEventListener("focus", features.refresh)
  window.removeEventListener("operations-settings-changed", features.refresh)
})
</script>

<style lang="sass">
.n-message .n-message__content
  max-height: 80vh
  word-break: break-all
  overflow-y: auto
</style>
