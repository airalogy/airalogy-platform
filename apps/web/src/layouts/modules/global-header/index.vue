<template>
  <section
    data-testid="app-shell-header"
    class="platform-header mx-auto h-full min-w-0 w-full flex items-center px-2 sm:px-4"
    :class="isContainer ? 'container' : ''"
    :style="containerStyle"
  >
    <define-actions>
      <global-add-new :rail="rail" :reports="pinned.some(entry => entry.key === 'work-reports')" />
      <n-button
        v-if="aira?.available.value ?? instanceStore.aiEnabled" :theme-overrides="buttonThemeOverrides"
        :aria-expanded="inChat ? undefined : aira?.expanded.value" :aria-current="inChat ? 'page' : undefined" data-testid="header-aira"
        aria-label="Aira" :title="rail ? undefined : 'Aira'" @click="openAira($event.currentTarget as HTMLElement)"
      >
        <sparkles-icon v-if="!mobile" aria-hidden="true" />
        <span>Aira</span>
      </n-button>
    </define-actions>
    <define-language>
      <div role="group" :aria-label="$t('icon.lang')" data-testid="header-language-switch" class="header-languages">
        <button
          v-for="(option, index) in otherLanguages" :key="index" type="button"
          :lang="option.key" :title="rail ? undefined : option.label" :aria-label="option.label" class="language-button"
          @click="appStore.changeLocale(option.key)"
        >
          <icon-ion-language aria-hidden="true" focusable="false" />
          <span v-if="!rail || !authStore.isLogin">{{ option.label }}</span>
        </button>
      </div>
    </define-language>
    <define-pin>
      <button
        v-if="current" type="button" class="sidebar-toggle pin-current" data-testid="pin-current"
        :aria-pressed="!!active" :disabled="busy || currentLocal"
        :title="rail ? undefined : pinLabel" :aria-label="pinLabel" @click="toggleCurrent"
      >
        <pin-filled v-if="active" /><pin-icon v-else />
      </button>
    </define-pin>
    <global-logo v-if="!authStore.isLogin" data-testid="platform-brand" class="platform-brand" aria-label="Airalogy" :to="{ name: 'root' }" />
    <template v-else>
      <template v-if="mobile">
        <button
          ref="menuTrigger" type="button" class="sidebar-toggle" data-testid="workspace-menu-trigger"
          :aria-expanded="drawer" :aria-label="$t('sidebar.open')" :title="$t('sidebar.open')" @click="drawer = true"
        >
          <menu-icon />
        </button>
        <global-logo class="platform-brand mobile-brand" :compact="true" aria-label="Airalogy" :to="{ name: 'home' }" />
        <span class="section-label truncate" data-testid="workspace-location">{{ currentSectionLabel }}</span>
        <span v-if="previewLabel" class="preview-mobile" :title="previewLabel">{{ $t("common.footer.localShort") }}</span>
        <reuse-pin />
      </template>
      <define-more>
        <workspace-more
          :entries="navigationEntries" :pinned="pinned" :active-key="activeExtra" :mobile="mobile"
          :busy="navigationBusy" :error="pinError" @retry="refresh" @toggle="toggle"
          @close="closeMore" @navigate="moreOpen = false; drawer = false"
        />
      </define-more>
      <define-sidebar>
        <aside
          class="workspace-sidebar" :class="{ 'workspace-sidebar--rail': rail }" data-testid="workspace-sidebar" :aria-label="$t('common.workspace')"
          @pointerover="showRailHint" @pointerout="leaveRailItem" @focusin="showRailHint" @focusout="hideRailHint"
          @pointerdown="hideRailHint" @click="hideRailHint" @scroll.capture="hideRailHint"
        >
          <n-tooltip
            v-if="rail && railHint" trigger="manual" show placement="right" :x="railHint.x" :y="railHint.y"
            :animated="false" :show-arrow="false"
            :theme-overrides="{ color: '#24344f', borderRadius: '6px', padding: '5px 9px', boxShadow: '0 2px 8px #12244324' }"
            style="pointer-events: none; font-size: 13px; line-height: 18px"
          >
            <span data-testid="rail-hint" aria-hidden="true">{{ railHint.label }}</span>
          </n-tooltip>
          <div class="sidebar-brand">
            <global-logo class="platform-brand" data-testid="platform-brand" aria-label="Airalogy" :to="{ name: 'home' }" :compact="rail" @click="drawer = false" />
            <button v-if="!rail" class="sidebar-toggle" type="button" data-testid="collapse-sidebar" :aria-label="$t(mobile ? 'common.close' : 'sidebar.collapse')" :title="$t(mobile ? 'common.close' : 'sidebar.collapse')" @click="mobile ? drawer = false : $emit('toggleRail')">
              <x-icon v-if="mobile" /><panel-close v-else />
            </button>
          </div>
          <div class="sidebar-tools">
            <div v-if="previewLabel" class="preview-badge" data-testid="local-preview" :title="previewLabel">
              <span aria-hidden="true" />
              <span :class="{ 'sr-only': rail }">{{ previewLabel }}</span>
            </div>
            <button v-if="rail" type="button" class="side-action" data-testid="workspace-menu-trigger" :aria-label="$t('sidebar.open')" @click="$emit('toggleRail')">
              <panel-open />
            </button>
            <label v-if="units.units.length && !rail" class="sidebar-organization scope-switch">
              <n-avatar v-if="workspaceInfo?.logo_url" :src="workspaceInfo.logo_url" :size="24" object-fit="contain" color="transparent" class="shrink-0" />
              <workspace-nav-icon v-else name="labs-my" />
              <span class="min-w-0 flex-1">
                <span v-if="showOrganizationIdentity" class="block truncate" data-testid="single-lab-identity">{{ organizationName }}</span>
                <span class="aira-type-caption block truncate text-primary" :title="unitLabel">{{ units.selected ? units.displayLabel(units.selected) : unitLabel }}</span>
              </span>
              <scope-icon aria-hidden="true" />
              <select :value="units.selected ?? ''" :aria-label="$t('page.labs.access.unitWorkspace')" data-testid="scope-switch" @change="switchUnit">
                <option value="">{{ $t("page.labs.access.unitAll") }}</option>
                <option v-for="option in units.options" :key="option.value" :value="option.value">{{ option.label }}</option>
              </select>
            </label>
            <router-link
              v-else-if="showOrganizationIdentity && !rail" :to="{ name: 'home' }"
              class="sidebar-organization" :title="organizationName" data-testid="single-lab-identity"
              @click="drawer = false"
            >
              <n-avatar v-if="workspaceInfo?.logo_url" :src="workspaceInfo.logo_url" :size="24" object-fit="contain" color="transparent" class="shrink-0" />
              <workspace-nav-icon v-else name="labs-my" />
              <span class="truncate">{{ organizationName }}</span>
            </router-link>
            <div v-if="!mobile" class="sidebar-actions" data-testid="workspace-actions">
              <reuse-actions />
            </div>
          </div>
          <div class="sidebar-scroll">
            <reuse-more v-if="mobile && moreOpen" />
            <template v-else>
              <global-menu vertical :rail="rail" :pinned="pinned" :active-extra="activeExtra" @navigate="drawer = false">
                <template #extra>
                  <n-popover
                    :show="!mobile && moreOpen" trigger="click" placement="right-start" :show-arrow="false"
                    :style="{ padding: 0, borderRadius: '12px' }" @update:show="setMore"
                  >
                    <template #trigger>
                      <button
                        type="button" class="side-action more-trigger" :aria-label="$t('common.more')" data-testid="workspace-more"
                        :aria-expanded="moreOpen" :aria-current="inMore ? 'page' : undefined"
                        @keydown.esc.prevent="closeMore" @keydown.down.prevent="setMore(true)"
                      >
                        <dots-icon /><span v-if="!rail">{{ $t('common.more') }}</span>
                      </button>
                    </template>
                    <reuse-more v-if="!mobile" />
                  </n-popover>
                </template>
              </global-menu>
              <sidebar-shortcuts v-if="!rail" :shortcuts="shortcuts" @navigate="drawer = false">
                <reuse-pin v-if="!mobile" />
              </sidebar-shortcuts>
              <reuse-pin v-else-if="current" />
              <button v-else type="button" class="side-action mt-2" :aria-label="$t('sidebar.pinned')" @click="$emit('toggleRail')">
                <pin-icon />
              </button>
            </template>
          </div>
          <div class="sidebar-bottom">
            <button
              v-if="showOrganizationManagement" type="button" class="side-action"
              :aria-current="inManagement ? 'page' : undefined" data-testid="organization-management-entry"
              :aria-label="$t('page.singleLabWorkspace.management')" :title="rail ? undefined : $t('page.singleLabWorkspace.management')"
              @click="handleSelect('organization-management')"
            >
              <workspace-nav-icon name="organization-management" />
              <span v-if="!rail">{{ $t(instanceStore.usesOrganizationVocabulary ? 'common.organizationNav' : 'page.singleLabWorkspace.management') }}</span>
            </button>
            <reuse-language v-if="!mobile" />
            <button
              type="button" class="side-action sidebar-about" data-testid="workspace-about" aria-haspopup="dialog"
              :aria-label="$t('common.footer.about')" :title="rail ? undefined : aboutTitle" @click="openAbout"
            >
              <info-icon aria-hidden="true" />
              <template v-if="!rail">
                <span>{{ $t("common.footer.about") }}</span>
                <span v-if="systemInfo && !error" class="sidebar-version aira-type-caption truncate">{{ versionLabel }}</span>
              </template>
            </button>
            <user-avatar v-if="!mobile" sidebar :rail="rail" class="sidebar-account" @select-extra="handleSelect" />
          </div>
        </aside>
      </define-sidebar>
      <n-drawer v-if="mobile" v-model:show="drawer" :close-on-esc="!moreOpen" placement="left" width="min(310px, 88vw)">
        <reuse-sidebar />
      </n-drawer>
      <teleport v-else-if="!appStore.fullContent" to="body">
        <div class="sidebar-anchor" :class="{ 'sidebar-anchor--rail': rail }">
          <reuse-sidebar />
        </div>
      </teleport>
      <workspace-about v-model:show="showAbout" @after-leave="restoreMenuFocus" />
    </template>
    <div v-if="mobile || !authStore.isLogin" class="header-actions" data-testid="workspace-actions">
      <reuse-actions v-if="authStore.isLogin && mobile" />
      <reuse-language v-if="!authStore.isLogin || mobile" />
      <user-avatar v-if="authStore.isLogin && mobile" :extra-options="accountOptions" @select-extra="handleSelect" />
      <template v-else-if="!authStore.isLogin">
        <n-button :theme-overrides="buttonThemeOverrides" @click="routerPushByKey('login')">
          {{ $t('common.login') }}
        </n-button>
        <n-button v-if="instanceStore.signupMode === 'open'" type="primary" @click="routerPushByKey('sign-up')">
          {{ $t('common.signup') }}
        </n-button>
      </template>
    </div>
  </section>
</template>

<script setup lang="ts">
import type { NavigationEntry } from "@/composables/useNavigationPins"
import type { DropdownOption } from "naive-ui"
import { workspaceMenuIcon, WorkspaceNavIcon } from "@/components/common/workspace-navigation-icons"
import { useNavigationPins } from "@/composables/useNavigationPins"
import { useOrganizationTranslation } from "@/composables/useOrganizationTranslation"
import { useRouterPush } from "@/composables/useRouterPush"
import { useSingleLabWorkspace } from "@/composables/useSingleLabWorkspace"
import { useSystemVersion } from "@/composables/useSystemVersion"
import { useUnitWorkspace } from "@/composables/useUnitWorkspace"
import { useWorkspaceAira } from "@/composables/useWorkspaceAira"
import { workspaceShortcutsKey } from "@/composables/useWorkspaceShortcuts"
import GlobalAddNew from "@/layouts/modules/global-add-new/index.vue"
import GlobalMenu from "@/layouts/modules/global-menu/index.vue"
import { readOps } from "@/service/api/project-operations"
import { useAppStore } from "@/store/modules/app"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"
import { useOrganizationModules } from "@/store/modules/organizationModules"
import { singleLabManagementEntries, singleLabManagementRoutes, singleLabSharedEntries } from "@/utils/singleLabWorkspace"
import { workspaceDestination } from "@/utils/workspaceNavigation"
import { createReusableTemplate, onKeyStroke, useEventListener } from "@vueuse/core"
import DotsIcon from "~icons/tabler/dots"
import InfoIcon from "~icons/tabler/info-circle"
import PanelClose from "~icons/tabler/layout-sidebar-left-collapse"
import PanelOpen from "~icons/tabler/layout-sidebar-left-expand"
import MenuIcon from "~icons/tabler/menu-2"
import PinIcon from "~icons/tabler/pin"
import PinFilled from "~icons/tabler/pin-filled"
import ScopeIcon from "~icons/tabler/selector"
import SparklesIcon from "~icons/tabler/sparkles"
import XIcon from "~icons/tabler/x"
import SidebarShortcuts from "./components/sidebar-shortcuts.vue"
import UserAvatar from "./components/user-avatar.vue"
import WorkspaceAbout from "./components/workspace-about.vue"
import WorkspaceMore from "./components/workspace-more.vue"
import { buttonThemeOverrides } from "./constants"

defineOptions({ name: "GlobalHeader" })
const props = withDefaults(defineProps<IProps>(), {
  showLogo: true,
  showMenu: false,
  showMenuToggler: false,
})
defineEmits<{ toggleRail: [] }>()
const features = useOrganizationModules()
const { t: $t } = useOrganizationTranslation()

const [DefineActions, ReuseActions] = createReusableTemplate()
const [DefineLanguage, ReuseLanguage] = createReusableTemplate()
const [DefinePin, ReusePin] = createReusableTemplate()
const [DefineMore, ReuseMore] = createReusableTemplate()
const [DefineSidebar, ReuseSidebar] = createReusableTemplate()
const drawer = ref(false)
const moreOpen = ref(false)
const menuTrigger = ref<HTMLButtonElement | null>(null)
const showAbout = ref(false)
const { systemInfo, versionLabel, error } = useSystemVersion()
const aboutTitle = computed(() => [$t("common.footer.about"), versionLabel.value].join(" · "))

function openAbout() {
  drawer.value = false
  showAbout.value = true
}

function restoreMenuFocus() {
  menuTrigger.value?.focus({ preventScroll: true })
}

const shortcuts = inject(workspaceShortcutsKey)!
const { current, currentTitle, active, busy } = shortcuts
const currentLocal = computed(() => !!current.value && "local" in current.value && !!current.value.local)
const pinLabel = computed(() => {
  const action = $t(currentLocal.value ? "sidebar.syncFirst" : active.value ? "sidebar.unpin" : "sidebar.pin")
  return [action, currentTitle.value].filter(Boolean).join(" · ")
})
function toggleCurrent() {
  if (active.value)
    void shortcuts.unpin(active.value)
  else if (current.value)
    void shortcuts.pin(current.value)
}
const aira = useWorkspaceAira()
interface IProps {
  rail: boolean
  mobile: boolean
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
const previewDay = import.meta.env.DEV && import.meta.env.VITE_PREVIEW_DAY
const previewLabel = computed(() => {
  if (!previewDay)
    return ""
  if (import.meta.env.VITE_PRIVATE_PREVIEW === "1")
    return $t("common.footer.privatePreview", { day: previewDay })
  const local = $t(appStore.locale === "en-US" && previewDay !== "demo" ? "common.footer.localShort" : "common.footer.localDevelopment")
  return previewDay === "demo" ? local : [local, $t("common.footer.previewSnapshot", { day: previewDay })].join(" · ")
})

const { routerPushByKey } = useRouterPush()
const route = useRoute()
const router = useRouter()
const units = useUnitWorkspace()
const unitLabel = computed(() => units.selected === null ? $t("page.labs.access.unitAll") : units.label(units.selected))
function switchUnit(event: Event) {
  const value = (event.target as HTMLSelectElement).value
  const id = value === "" ? null : Number(value)
  units.select(id)
  drawer.value = false
  void router.push({ name: "project-dashboard", query: { unit: id ?? undefined } })
}
// A single floating label also covers nested dropdown triggers and shortcuts.
const railHint = ref<{ label: string, x: number, y: number } | null>(null)
const railControl = "a[aria-label], button[aria-label]"

function showRailHint(event: PointerEvent | FocusEvent) {
  if (!props.rail || moreOpen.value || !(event.target instanceof Element))
    return
  const item = event.target.closest(railControl)
  const label = item?.getAttribute("aria-label")
  if (!item || !label || (event.relatedTarget instanceof Node && item.contains(event.relatedTarget)))
    return
  if (event instanceof PointerEvent ? event.pointerType === "touch" : !item.matches(":focus-visible"))
    return
  const rect = item.getBoundingClientRect()
  railHint.value = { label, x: rect.right + 10, y: rect.top + rect.height / 2 }
}

function hideRailHint() {
  railHint.value = null
}

function leaveRailItem(event: PointerEvent) {
  if (!railHint.value || !(event.target instanceof Element))
    return
  if (!(event.relatedTarget instanceof Node) || !event.target.closest(railControl)?.contains(event.relatedTarget))
    hideRailHint()
}

onKeyStroke("Escape", () => {
  hideRailHint()
  if (moreOpen.value)
    closeMore()
})
useEventListener("resize", hideRailHint)
watch(() => props.rail, hideRailHint)
watch(() => props.mobile, () => {
  drawer.value = false
})
watch([() => route.fullPath, () => authStore.userInfo.id], () => {
  drawer.value = false
  showAbout.value = false
  hideRailHint()
})
const inChat = computed(() => route.name === "global-chat")
const inManagement = computed(() => instanceStore.isSingleLab && singleLabManagementRoutes.has(String(route.name)))
function openAira(trigger?: HTMLElement) {
  if (inChat.value) {
    document.querySelector<HTMLElement>("[data-testid=\"chat-input\"] [contenteditable=\"true\"]")?.focus()
    return
  }
  aira?.toggle(trigger)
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
const navigationEntries = computed<NavigationEntry[]>(() => {
  const entries: NavigationEntry[] = [
    { key: "work-calendar", label: $t("workCenter.calendar"), to: { name: "my-work", query: { view: "calendar" } } },
    { key: "my-meetings", label: $t("page.home.workspace.section.meetings"), to: { name: "my-work", query: { view: "meetings", scope: "mine", period: "all" } } },
    { key: "work-reports", label: $t("writing.reportCollection"), to: { name: "my-work", query: { view: "reports" } } },
    { key: "knowledge-home", label: $t("page.knowledge.title"), to: { name: "knowledge-home" } },
    { key: "profile-records", label: $t("page.recordDiary.tab"), to: { name: "profile-records", params: { username: authStore.userInfo.username } } },
  ]
  if (!instanceStore.isSingleLab) {
    entries.push({ key: "hub", label: $t("common.hub"), to: { name: "hub" }, group: "shared" })
  }
  else if (instanceStore.lab) {
    const params = { labUid: instanceStore.lab.uid }
    entries.push(
      { key: "stock", label: $t("moduleCenter.names.inventory"), to: { name: "lab-resources", params: { ...params, section: "inventory" } }, group: "shared" },
      { key: "purchases", label: $t("moduleCenter.names.procurement"), to: { name: "lab-resources", params: { ...params, section: "procurement" } }, group: "shared" },
    )
    if (financeEnabled.value)
      entries.push({ key: "lab-finance", label: $t("page.finance.title"), to: { name: "lab-finance", params }, group: "shared" })
    for (const { name, label } of singleLabSharedEntries)
      entries.push({ key: name, label: $t(name === "lab-resources" ? "sidebar.resourceLibrary" : label), to: { name, params }, group: "shared" })
    if (!canManageLab.value) {
      for (const { name, label } of singleLabManagementEntries(instanceStore.isStructuredLab, false)) {
        entries.push({ key: name, label: $t(label), to: { name, params }, group: "members", heading: $t("page.singleLabWorkspace.membersAccess") })
      }
    }
  }
  entries.push({ key: "help", label: $t("page.help.title"), to: { name: "help-center" }, group: "help" })
  return entries.filter(item => features.allows(item.key))
})

const { pinned, busy: navigationBusy, error: pinError, toggle, refresh } = useNavigationPins(navigationEntries)
const activeExtra = computed(() => {
  if (route.name === "my-work") {
    if (route.query.task || route.query.view === "todos")
      return undefined
    const key = route.query.view === "calendar" ? "work-calendar" : route.query.view === "reports" ? "work-reports" : "my-meetings"
    return pinned.value.some(entry => entry.key === key) ? key : undefined
  }
  if (route.name === "lab-resources" && ["inventory", "procurement"].includes(String(route.params.section))) {
    const key = route.params.section === "inventory" ? "stock" : "purchases"
    if (features.allows(key))
      return key
  }
  if (route.name === "help-center")
    return "help"
  return navigationEntries.value.find(item => item.key === route.name)?.key
})
const currentSectionLabel = computed(() => {
  if (inChat.value)
    return $t("common.allChats")
  if (route.name === "my-work" && route.query.view === "shared" && !route.query.task)
    return $t("page.myWork.title")
  const extra = navigationEntries.value.find(entry => entry.key === activeExtra.value)
  if (extra)
    return extra.label
  if (inManagement.value) {
    if (!canManageLab.value)
      return $t("page.labs.members")
    return $t(instanceStore.usesOrganizationVocabulary ? "common.organizationNav" : "common.lab")
  }
  const section = workspaceDestination(String(route.name))
  switch (section) {
    case "home": return $t("route.home")
    case "my-work": return $t("workCenter.title")
    case "project-dashboard": return $t("common.projectsLabel")
    case "protocols-my": return $t("common.protocolsLabel")
    case "research-documents": return $t("page.documentUx.documents")
    case "knowledge-home": return $t("page.knowledge.title")
    case "profile-records": return $t("page.recordDiary.tab")
    case "labs-my": return $t("common.labsLabel")
    default: return $t("common.workspace")
  }
})
const inMore = computed(() => !!activeExtra.value && !pinned.value.some(item => item.key === activeExtra.value))
function setMore(show: boolean) {
  hideRailHint()
  moreOpen.value = show
  if (props.mobile && show)
    nextTick(() => document.querySelector(".workspace-sidebar .sidebar-scroll")?.scrollTo(0, 0))
}
function closeMore() {
  setMore(false)
  nextTick(() => document.querySelector<HTMLElement>(".workspace-sidebar .more-trigger")?.focus())
}
watch([drawer, () => props.mobile, () => props.rail, () => route.fullPath, () => authStore.userInfo.id], () => {
  moreOpen.value = false
})
const otherLanguages = computed(() => appStore.localeOptions.filter(option => option.key !== appStore.locale))

const accountOptions = computed<DropdownOption[]>(() => [
  ...(props.mobile && showOrganizationManagement.value ? [{ label: $t("page.singleLabWorkspace.management"), key: "organization-management", icon: () => workspaceMenuIcon({ key: "organization-management" }) }] : []),
])
async function handleSelect(key: string | number) {
  drawer.value = false
  if (key === "organization-management" && showOrganizationManagement.value && instanceStore.lab)
    await routerPushByKey("lab-members", { params: { labUid: instanceStore.lab.uid } })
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
.section-label { color: #203753; font-size: 15px; font-weight: 600; padding: 0 4px; }
.sidebar-anchor { position: fixed; inset: 0 auto 0 0; width: 232px; z-index: 100; }
.sidebar-anchor--rail { width: 64px; }
.workspace-sidebar {
  display: flex; flex-direction: column; height: 100%; min-height: 0; box-sizing: border-box;
  background: #f6f8fc; color: #354962; border-right: 1px solid #dfe6f0; font-size: 14px;
}
.sidebar-brand { display: flex; flex: none; align-items: center; justify-content: space-between; height: 56px; padding: 0 12px 0 20px; }
.sidebar-toggle, .side-action {
  display: inline-flex; color: #536782; background: transparent; border: 0; cursor: pointer;
  align-items: center; border-radius: 8px; font: inherit; gap: 11px;
}
.sidebar-toggle { width: 36px; height: 36px; flex: none; justify-content: center; padding: 0; }
.sidebar-toggle svg { width: 18px; height: 18px; }
.pin-current[aria-pressed="true"] { color: #1968dd; }
.sidebar-toggle:disabled { opacity: .5; cursor: default; }
.sidebar-toggle:enabled:hover, .side-action:hover { background: #e6eefb; color: #135ec5; }
.preview-badge, .preview-mobile {
  display: flex; align-items: center; gap: 6px; color: #91400c; font-size: 12px; line-height: 17px;
  font-weight: 600; padding: 5px 8px; border-radius: 7px; background: #fff3db;
}
.preview-badge { margin-bottom: 8px; justify-content: center; }
.preview-badge span:first-child { background: #de730c; border-radius: 50%; width: 7px; height: 7px; flex: none; }
.preview-mobile { flex-shrink: 0; padding: 3px 5px; }
.sidebar-tools { flex: none; padding: 8px 10px 0; }
.sidebar-scroll { flex: 1 1 auto; overflow-y: auto; overscroll-behavior: contain; padding: 0 10px 14px; scrollbar-width: thin; }
.scope-switch { position: relative; min-width: 0; }
.scope-switch select { position: absolute; width: 100%; height: 100%; inset: 0; opacity: 0; cursor: pointer; }
.scope-switch:focus-within { outline: 2px solid #2563eb; }
.sidebar-organization { display: flex; align-items: center; gap: 10px; padding: 11px; background: white; border: 1px solid #dce5f1; border-radius: 10px; color: #203753; margin-bottom: 12px; font-weight: 600; }
.side-action { width: 100%; min-height: 38px; padding: 0 12px; font-weight: 500; color: inherit; text-align: start; }
.side-action svg { width: 16px; height: 16px; flex: none; }
.side-action[aria-current] { color: #115ed2; background: #e2edff; }
.sidebar-actions { display: flex; align-items: center; gap: 6px; margin-bottom: 10px; }
.sidebar-actions :deep(.n-button) { flex: 1 1 auto; min-height: 36px; border-radius: 8px; font-weight: 500; }
.sidebar-actions :deep([data-testid="header-aira"] .n-button__content) { gap: 6px; color: #185dbd; font-weight: 600; }
.sidebar-actions :deep([data-testid="header-aira"]) { background-color: white; box-shadow: inset 0 0 0 1px #c3d8f6; }
.sidebar-actions :deep([data-testid="header-aira"]:hover) { background-color: #e6efff; }
.sidebar-actions :deep([data-testid="header-aira"][aria-expanded="true"]),
.sidebar-actions :deep([data-testid="header-aira"][aria-current]) { background-color: #1764d6; box-shadow: none; }
.sidebar-actions :deep([data-testid="header-aira"]:is([aria-expanded="true"], [aria-current]) .n-button__content) { color: white; }
.workspace-sidebar--rail .sidebar-actions :deep([data-testid="header-aira"]) { min-height: 46px; }
.workspace-sidebar--rail .sidebar-actions :deep([data-testid="header-aira"] .n-button__content) { flex-direction: column; gap: 3px; font-size: 11px; }
.sidebar-actions :deep(svg) { width: 17px; height: 17px; }
.workspace-sidebar--rail .sidebar-actions { margin: 6px 0; flex-direction: column; }
.workspace-sidebar--rail .sidebar-actions :deep(.n-button) { width: 100%; padding: 0; min-height: 40px; }
.workspace-sidebar--rail .sidebar-actions :deep([data-testid="global-create-trigger"] .n-button__content) { display: none; }
.workspace-sidebar--rail .sidebar-actions :deep(.n-button__icon) { margin: 0; }
.workspace-sidebar .pin-current { width: 28px; height: 28px; }
.workspace-sidebar .pin-current svg { width: 15px; height: 15px; }
.workspace-sidebar--rail .pin-current { width: 100%; height: 40px; }
.sidebar-bottom .header-languages { display: flex; }
.sidebar-bottom .language-button { width: 100%; justify-content: flex-start; padding: 0 12px; min-height: 36px; gap: 11px; }
.workspace-sidebar--rail .language-button { justify-content: center; padding: 0; }
.sidebar-bottom { padding: 8px 10px max(10px, env(safe-area-inset-bottom)); border-top: 1px solid #dfe6f0; }
.sidebar-about span:first-of-type { flex: none; }
.sidebar-version { margin-inline-start: auto; min-width: 0; color: #536782; font-variant-numeric: tabular-nums; }
.sidebar-account { width: 100%; padding: 6px 8px; color: inherit; border-radius: 8px; }
.sidebar-account:hover { background: #e6eefb; }
.workspace-sidebar--rail .sidebar-brand, .workspace-sidebar--rail .side-action { justify-content: center; padding: 0; }
.workspace-sidebar--rail .platform-brand { margin: 0; }
.workspace-sidebar--rail .platform-brand :deep(svg) { width: 30px; height: 30px; }
.workspace-sidebar--rail .sidebar-account { padding: 6px 0; }
.workspace-sidebar :deep(:focus-visible), .platform-header :deep(:focus-visible) { outline: 2px solid #165bb7; outline-offset: -2px; }
@media (min-width: 801px) and (max-height: 480px) {
  .workspace-sidebar { overflow-y: auto; }
  .sidebar-scroll { min-height: 88px; }
}
@media (max-width: 800px) {
  .sidebar-toggle, .side-action { min-height: 44px; }
  .platform-header { gap: 0; }
  .header-actions { gap: 2px; padding-inline-start: 0; }
  .language-button { padding: 0 3px; }
  .platform-header .platform-brand { margin: 0; }
  .platform-header .platform-brand :deep(svg) { max-width: 90px; height: 26px; width: auto; }
  .platform-header :deep(.n-button) { min-height: 44px; }
  .header-actions :deep([data-testid="header-aira"]) { min-width: 44px; padding: 0 5px; font-weight: 600; color: #185dbd; border-radius: 8px; }
}
@media (max-width: 420px) {
  .language-button svg, .mobile-brand { display: none; }
  .platform-header .header-actions :deep([data-testid="global-create-trigger"]) { width: 40px; padding: 0; }
  .platform-header .header-actions :deep([data-testid="global-create-trigger"] .n-button__content) { display: none; }
  .platform-header .header-actions :deep([data-testid="global-create-trigger"] .n-button__icon) { margin: 0; }
  .section-label { font-size: 13px; }
  .sidebar-toggle { width: 32px; }
  .pin-current { width: 28px; }
}
@media (max-width: 360px) {
  .platform-header { padding-inline: 3px; }
  .section-label { padding-inline: 2px; }
}
@media (min-width: 801px) and (max-height: 900px) {
  .sidebar-brand { height: 48px; }
  .sidebar-tools { padding-top: 4px; }
  .sidebar-organization { padding-block: 8px; margin-bottom: 8px; }
  .sidebar-actions { margin-bottom: 6px; }
  .sidebar-bottom { padding-block: 4px; }
  .workspace-sidebar:not(.workspace-sidebar--rail) .side-action { min-height: 33px; }
}
</style>
