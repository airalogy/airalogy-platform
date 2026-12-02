<template>
  <section
    data-testid="app-shell-header"
    class="platform-header mx-auto h-full min-w-0 w-full flex items-center px-2 sm:px-4"
    :class="isContainer ? 'container' : ''"
    :style="containerStyle"
  >
    <global-logo
      class="platform-brand shrink-0" data-testid="platform-brand" aria-label="Airalogy"
      :to="{ name: authStore.isLogin ? 'home' : 'root' }" :compact="isMobile && showOrganizationIdentity"
    />
    <router-link
      v-if="showOrganizationIdentity"
      :to="{ name: 'home' }"
      class="organization-identity min-w-0 flex items-center gap-1.5"
      :title="organizationName"
      data-testid="single-lab-identity"
    >
      <n-avatar v-if="workspaceInfo?.logo_url" :src="workspaceInfo.logo_url" :size="24" object-fit="contain" color="transparent" class="shrink-0" />
      <span class="truncate text-sm">{{ organizationName }}</span>
    </router-link>
    <template v-if="authStore.isLogin">
      <global-menu :label="currentSectionLabel">
        <template v-if="isMobile" #extra>
          <n-dropdown trigger="click" :options="discoveryOptions" :render-icon="workspaceMenuIcon" @select="handleSelect">
            <n-button quaternary>{{ $t('common.more') }}</n-button>
          </n-dropdown>
        </template>
      </global-menu>
      <n-dropdown v-if="!isMobile" trigger="click" :options="moreOptions" :render-icon="workspaceMenuIcon" @select="handleSelect">
        <n-button :theme-overrides="buttonThemeOverrides" :aria-current="inMore ? 'page' : undefined" data-testid="workspace-more">
          {{ $t('common.more') }}
        </n-button>
      </n-dropdown>
    </template>
    <div class="header-actions" data-testid="workspace-actions">
      <template v-if="authStore.isLogin">
        <global-add-new />
        <n-button
          v-if="instanceStore.aiEnabled && (!isMobile || aira?.context.value)" :theme-overrides="buttonThemeOverrides"
          :aria-expanded="inChat ? undefined : aira?.expanded.value" :aria-current="inChat ? 'page' : undefined" data-testid="header-aira"
          @click="openAira($event.currentTarget as HTMLElement)"
        >
          Aira
        </n-button>
        <n-button
          v-if="!isMobile && showOrganizationManagement" class="management-entry" :theme-overrides="buttonThemeOverrides"
          :aria-current="inManagement ? 'page' : undefined" data-testid="organization-management-entry"
          :aria-label="$t('page.singleLabWorkspace.management')" :title="$t('page.singleLabWorkspace.management')"
          @click="handleSelect('organization-management')"
        >
          <template #icon><workspace-nav-icon name="organization-management" /></template>
          <span class="management-label">{{ $t('page.singleLabWorkspace.management') }}</span>
        </n-button>
      </template>
      <div role="group" :aria-label="$t('icon.lang')" data-testid="header-language-switch" class="header-languages">
        <button
          v-for="(option, index) in otherLanguages" :key="index" type="button"
          :lang="option.key" class="language-button"
          @click="appStore.changeLocale(option.key)"
        >
          <icon-ion-language aria-hidden="true" focusable="false" />
          {{ option.label }}
        </button>
      </div>
      <user-avatar v-if="authStore.isLogin" :extra-options="accountOptions" @select-extra="handleSelect" />
      <template v-else>
        <n-button :theme-overrides="buttonThemeOverrides" @click="routerPushByKey('login')">{{ $t('common.login') }}</n-button>
        <n-button v-if="instanceStore.signupMode === 'open'" type="primary" @click="routerPushByKey('sign-up')">{{ $t('common.signup') }}</n-button>
      </template>
    </div>
  </section>
</template>

<script setup lang="ts">
import type { DropdownOption } from "naive-ui"
import { workspaceMenuIcon, WorkspaceNavIcon } from "@/components/common/workspace-navigation-icons"
import { useBasicLayout } from "@/composables"
import { useOrganizationTranslation } from "@/composables/useOrganizationTranslation"

import { useRouterPush } from "@/composables/useRouterPush"
import { useSingleLabWorkspace } from "@/composables/useSingleLabWorkspace"
import { useWorkspaceAira } from "@/composables/useWorkspaceAira"
import GlobalAddNew from "@/layouts/modules/global-add-new/index.vue"
import GlobalMenu from "@/layouts/modules/global-menu/index.vue"
import { readOps } from "@/service/api/project-operations"
import { useAppStore } from "@/store/modules/app"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"
import { singleLabManagementEntries, singleLabManagementRoutes, singleLabSharedEntries } from "@/utils/singleLabWorkspace"
import { workspaceDestination } from "@/utils/workspaceNavigation"
import { useMediaQuery } from "@vueuse/core"
import UserAvatar from "./components/user-avatar.vue"
import { buttonThemeOverrides } from "./constants"

defineOptions({ name: "GlobalHeader" })

const props = withDefaults(defineProps<IProps>(), {
  showLogo: true,
  showMenu: false,
  showMenuToggler: false,
})

const { t: $t } = useOrganizationTranslation()

const { isMobile } = useBasicLayout()
const wide = useMediaQuery("(min-width: 1280px)")
const aira = useWorkspaceAira()
interface IProps {
  showLogo?: boolean
  showMenu?: boolean
  showMenuToggler?: boolean
  isContainer?: boolean
  maxWidth?: number
}

const containerStyle = computed(() =>
  props.isContainer && props.maxWidth
    ? { maxWidth: `${props.maxWidth}px` }
    : undefined,
)

const authStore = useAuthStore()
const instanceStore = useInstanceStore()
const { info: workspaceInfo, canManageLab } = useSingleLabWorkspace()
const organizationName = computed(() => workspaceInfo.value?.name || instanceStore.lab?.name || "")
const showOrganizationIdentity = computed(() =>
  Boolean(authStore.isLogin && instanceStore.isSingleLab && instanceStore.lab && (
    workspaceInfo.value?.logo_url || instanceStore.lab.uid !== "airalogy" || organizationName.value.trim().toLowerCase() !== "airalogy"
  )),
)
const showOrganizationManagement = computed(() => authStore.isLogin && instanceStore.isSingleLab && Boolean(instanceStore.lab) && canManageLab.value)
const appStore = useAppStore()
const { routerPushByKey } = useRouterPush()

const route = useRoute()
const inChat = computed(() => route.name === "global-chat")
const inManagement = computed(() => instanceStore.isSingleLab && singleLabManagementRoutes.has(String(route.name)))
const currentSectionLabel = computed(() => {
  if (inChat.value)
    return $t("common.allChats")
  if (inManagement.value) {
    if (!canManageLab.value)
      return $t("page.labs.members")
    return $t(instanceStore.usesOrganizationVocabulary ? "common.organizationNav" : "common.lab")
  }
  return undefined
})
function openAira(trigger?: HTMLElement) {
  if (inChat.value) {
    document.querySelector<HTMLElement>('[data-testid="chat-input"] [contenteditable="true"]')?.focus()
    return
  }
  aira?.open(trigger)
}
const financeEnabled = ref(false)
const financeRefresh = ref(0)
function refreshFinance() {
  financeRefresh.value++
}
onMounted(() => window.addEventListener("operations-settings-changed", refreshFinance))
onUnmounted(() => window.removeEventListener("operations-settings-changed", refreshFinance))
watch([() => instanceStore.isSingleLab ? instanceStore.lab?.id : null, () => authStore.userInfo.id, financeRefresh], async ([org, user], _, cleanup) => {
  let active = true
  cleanup(() => {
    active = false
  })
  financeEnabled.value = false
  if (!org || !user)
    return
  try {
    const r = await readOps<{ finance_enabled: boolean }>(`/organizations/${org}/access`)
    if (active)
      financeEnabled.value = r.finance_enabled
  }
  catch { /* Optional organization feature */ }
}, { immediate: true })
const discoveryOptions = computed<DropdownOption[]>(() => [
  ...(!instanceStore.isSingleLab ? [{ label: $t("common.hub"), key: "hub" }] : []),
  ...(instanceStore.isSingleLab && instanceStore.lab
    ? [
        ...(financeEnabled.value ? [{ label: $t("page.finance.title"), key: "lab-finance" }] : []),
        ...singleLabSharedEntries.map(entry => ({ label: $t(entry.label), key: entry.name })),
        ...(!canManageLab.value
          ? [{
              label: $t("page.singleLabWorkspace.membersAccess"),
              key: "lab-management",
              children: singleLabManagementEntries(instanceStore.isStructuredLab, false).map(entry => ({ label: $t(entry.label), key: entry.name })),
            }]
          : []),
        { type: "divider" as const, key: "workspace-divider" },
      ]
    : []),
  { label: $t("page.help.title"), key: "help" },
])
const otherLanguages = computed(() => appStore.localeOptions.filter(option => option.key !== appStore.locale))

const secondaryEntries = computed<DropdownOption[]>(() => [
  { key: "profile-records", label: $t("page.recordDiary.tab") },
  ...(!instanceStore.isSingleLab ? [{ key: "labs-my", label: $t("common.labsLabel") }] : []),
])
const moreOptions = computed(() => wide.value
  ? [...secondaryEntries.value, { type: "divider" as const, key: "secondary-divider" }, ...discoveryOptions.value]
  : discoveryOptions.value)
const inMore = computed(() => !inManagement.value && wide.value && secondaryEntries.value.some(item => item.key === workspaceDestination(String(route.name))))
const accountOptions = computed<DropdownOption[]>(() => [
  ...(isMobile.value && instanceStore.aiEnabled && !aira?.context.value ? [{ label: "Aira", key: "aira" }] : []),
  ...(isMobile.value && showOrganizationManagement.value ? [{ label: $t("page.singleLabWorkspace.management"), key: "organization-management", icon: () => workspaceMenuIcon({ key: "organization-management" }) }] : []),
])
async function handleSelect(key: string | number) {
  const workspaceEntries = [...singleLabSharedEntries, ...singleLabManagementEntries(instanceStore.isStructuredLab, canManageLab.value)]
  const entry = workspaceEntries.find(item => item.name === key)
  if (instanceStore.isSingleLab && instanceStore.lab && entry) {
    await routerPushByKey(entry.name, { params: { labUid: instanceStore.lab.uid } })
    return
  }
  switch (key) {
    case "lab-finance":
      if (financeEnabled.value && instanceStore.lab)
        await routerPushByKey("lab-finance", { params: { labUid: instanceStore.lab.uid } })
      break
    case "organization-management":
      if (showOrganizationManagement.value && instanceStore.lab)
        await routerPushByKey("lab-members", { params: { labUid: instanceStore.lab.uid } })
      break
    case "labs-my":
    case "hub":
      await routerPushByKey(key)
      break
    case "profile-records":
      await routerPushByKey(key, { params: { username: authStore.userInfo.username } })
      break
    case "aira":
      openAira(document.querySelector<HTMLElement>('[data-testid="account-menu"]') || undefined)
      break
    case "help":
      await routerPushByKey("help-center")
      break
  }
}
</script>

<style scoped>
.platform-header { gap: 0.25rem; color: #354962; }
.header-actions { display: flex; flex: none; align-items: center; gap: 0.5rem; margin-inline-start: auto; padding-inline-start: 0.75rem; }
.header-languages { display: inline-flex; align-items: center; }
.language-button {
  display: inline-flex; align-items: center; justify-content: center; gap: 4px;
  min-width: 44px; min-height: 44px; padding: 0 6px; border: 0; border-radius: 6px;
  background: transparent; color: inherit; font: inherit; white-space: nowrap; cursor: pointer;
}
.language-button svg { width: 16px; height: 16px; flex: none; }
.language-button:hover { color: #165bb7; background: #e6effc; }
.platform-brand { display: inline-flex; align-items: center; min-height: 44px; padding: 0; margin-right: 0.5rem; color: #183453; }
.platform-brand :deep(svg) { display: block; width: 106px; height: 29px; }
.organization-identity { max-width: 10rem; border-left: 1px solid #c7d5e4; padding-left: 0.75rem; margin-right: 0.5rem; color: inherit; }
.platform-header :deep(:focus-visible) { outline: 2px solid #165bb7; outline-offset: 2px; }
.platform-header :deep(.n-button[aria-current="page"]) { color: #165bb7; box-shadow: inset 0 -2px #165bb7; border-radius: 0; font-weight: 600; }
@media (max-width: 1279px) {
  .platform-header :deep(.workspace-nav) { flex: 0 1 auto; max-width: 40vw; }
  .platform-header :deep(.workspace-nav__trigger) { width: auto; }
}
@media (min-width: 640px) and (max-width: 1023px) {
  .management-label { display: none; }
  .management-entry :deep(.n-button__icon) { margin: 0; }
}
@media (max-width: 639px) {
  .platform-header :deep(.workspace-nav__trigger) { width: auto; padding-inline: 4px; }
  .platform-header :deep(.workspace-nav__trigger .n-button__icon) { width: 12px; height: 12px; margin-left: 3px; font-size: 12px; }
  .language-button { padding-inline: 2px; }
  .header-actions { gap: 2px; padding-inline-start: 0; }
  .platform-header { gap: 2px; }
  .platform-brand { margin-right: 2px; }
  .platform-brand :deep(svg) { width: 88px; height: 24px; }
  .platform-brand:has(+ .organization-identity) :deep(svg) { width: 26px; height: 26px; }
  .organization-identity { max-width: clamp(3rem, calc(50vw - 6.5rem), 6rem); padding-left: 0.375rem; margin-right: 0.125rem; }
  .platform-header :deep(.n-button) { min-height: 44px; }
}
@media (max-width: 374px) {
  .language-button svg { display: none; }
}
</style>
