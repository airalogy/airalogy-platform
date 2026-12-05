<template>
  <content-layout :title="title" :tabs="tabs" show-tab-icons compact-header>
    <template #title><slot name="title" /></template>
    <template v-if="signedIn" #suffix>
      <div class="flex flex-wrap items-center justify-end gap-2">
        <slot name="actions" />
        <n-popover v-model:show="menu" trigger="click" placement="bottom-end" :show-arrow="false" @update:show="measure" @keydown.esc="dismissMenu">
          <template #trigger>
            <n-button ref="trigger" data-testid="project-more" :aria-expanded="menu" @keydown.esc="dismissMenu">{{ $t('common.more') }}</n-button>
          </template>
          <div ref="menuBody" class="more-list" @keydown.esc.stop="dismissMenu">
            <div class="more-sections">
              <div v-for="item in moreItems" :key="item.id" class="more-row">
                <router-link :to="destination(item.id)" :aria-current="active === item.id ? 'page' : undefined" @click="menu = false"><workspace-nav-icon :name="item.id" />{{ item.label }}</router-link>
                <n-button quaternary circle size="small" :disabled="!settings || busy" :aria-label="$t(pinned.includes(item.id) ? 'projectNav.unpinName' : 'projectNav.pinName', { name: item.label })" :title="$t(pinned.includes(item.id) ? 'projectNav.unpin' : 'projectNav.pin')" @click="quickPin(item.id)">
                  <unpin-icon v-if="pinned.includes(item.id)" aria-hidden="true" /><pin-icon v-else aria-hidden="true" />
                </n-button>
              </div>
              <div class="more-row"><router-link :to="{ ...destination('project-analysis'), query: { view: 'external', connect: '1' } }" @click="menu = false"><workspace-nav-icon name="external-access" />{{ $t('externalResearch.connectProject') }}</router-link></div>
              <div v-if="canShowSettings" class="more-row"><router-link :to="destination('project-settings')" @click="menu = false"><workspace-nav-icon name="project-settings" />{{ $t('page.project.tab.settings') }}</router-link></div>
            </div>
            <n-divider class="!my-1" />
            <button class="customize" type="button" @click="openEditor('personal')"><adjustments-icon aria-hidden="true" />{{ $t('projectNav.customize') }}</button>
            <p v-if="error && !editor" role="alert" class="mt-2 text-sm text-error">{{ error }}</p>
          </div>
        </n-popover>
        <slot name="after" />
      </div>
    </template>
  </content-layout>
  <navigation-editor v-if="editor && settings" :key="editor" :scope="editor" :initial="previous" :inherited="editor === 'default' ? platformLayout : settings.default ?? platformLayout" :items="items" :busy="busy" :error="error" @close="closeEditor" @save="persist(editor!, $event)" />
</template>

<script setup lang="ts">
import type { Layout, NavigationSettings, Scope, Section } from "@/utils/projectNavigation"
import { WorkspaceNavIcon } from "@/components/common/workspace-navigation-icons"
import ContentLayout from "@/layouts/content-layout/index.vue"
import { getNavigation, saveNavigation } from "@/service/api/project-navigation"
import { defaultNavigationKey, pinnedSections, platformLayout, projectSections, routeSection } from "@/utils/projectNavigation"
import { useClosableMessage } from "@airalogy/composables"
import { $t } from "@airalogy/shared/locales"
import AdjustmentsIcon from "~icons/tabler/adjustments-horizontal"
import PinIcon from "~icons/tabler/pin"
import UnpinIcon from "~icons/tabler/pinned-off"
import NavigationEditor from "./navigation-editor.vue"

const props = defineProps<{ project: Api.Project.MyProjectInfo, title: string, signedIn: boolean, canShowSettings: boolean, showOperations: boolean }>()
const route = useRoute()
const router = useRouter()
const message = useClosableMessage()
const trigger = ref<{ $el: HTMLElement }>()
const menuBody = ref<HTMLElement>()
const clipped = ref(new Set<string>())
const settings = shallowRef<NavigationSettings | null>(null)
const menu = ref(false)
const editor = ref<Scope | null>(null)
const previous = shallowRef<Layout>(null)
const busy = ref(false)
const error = ref("")
const active = computed(() => routeSection(route.name))
function allowed(id: Section) {
  if (!router.hasRoute(id))
    return false
  if (!props.signedIn)
    return id === "project-protocols"
  if (id === "project-operations")
    return props.showOperations
  if (id === "project-inventory")
    return Boolean(props.project.can_read_inventory)
  return true
}
const items = computed(() => projectSections.filter(([id]) => allowed(id)).map(([id, label]) => ({ id, label: $t(label) })))
const pinned = computed(() => pinnedSections(settings.value))
const tabs = computed(() => {
  const labels = new Map(items.value.map(item => [item.id, item.label]))
  const result: { name: string, tab: string }[] = pinned.value.filter(id => labels.has(id)).map(id => ({ name: id, tab: labels.get(id)! }))
  // A deep link still mounts the destination, including its own access and loading states.
  const current = projectSections.find(([id]) => id === active.value)
  if (props.signedIn && current && !result.some(item => item.name === current[0]))
    result.push({ name: current[0], tab: $t(current[1]) })
  if (props.canShowSettings && active.value === "project-settings")
    result.push({ name: "project-settings", tab: $t("page.project.tab.settings") })
  return result
})
const moreItems = computed(() => {
  const byId = new Map(items.value.map(item => [item.id, item]))
  const overflow = pinned.value.filter(id => clipped.value.has(id)).flatMap(id => byId.get(id) ?? [])
  return [...overflow, ...items.value.filter(item => !pinned.value.includes(item.id))]
})
function destination(name: Section | "project-settings") {
  return { name, params: { labUid: props.project.lab_uid, projectUid: props.project.uid } }
}
function measure() {
  const viewport = trigger.value?.$el.closest(".n-tabs-nav")?.querySelector(".n-tabs-nav-scroll-wrapper")
  if (!viewport)
    return
  const bounds = viewport.getBoundingClientRect()
  const hidden = new Set<string>()
  for (const tab of viewport.querySelectorAll<HTMLElement>(".n-tabs-tab[data-name]")) {
    const rect = tab.getBoundingClientRect()
    if (rect.left < bounds.left - 1 || rect.right > bounds.right + 1)
      hidden.add(tab.dataset.name!)
  }
  clipped.value = hidden
}
watch(menu, async (open) => {
  if (open) {
    await nextTick()
    menuBody.value?.querySelector<HTMLElement>("a,button")?.focus()
  }
})
function dismissMenu() {
  menu.value = false
  trigger.value?.$el.focus()
}
watchEffect((cleanup) => {
  const nav = trigger.value?.$el.closest(".n-tabs-nav")
  if (!nav || !menu.value)
    return
  const observer = new ResizeObserver(measure)
  observer.observe(nav)
  const viewport = nav.querySelector(".n-tabs-nav-scroll-wrapper")
  if (viewport)
    observer.observe(viewport)
  nav.addEventListener("scroll", measure, true)
  nextTick(measure)
  cleanup(() => {
    nav.removeEventListener("scroll", measure, true)
    observer.disconnect()
  })
})
let mounted = true
onUnmounted(() => {
  mounted = false
})
let loading: Promise<void> | undefined
function load() {
  loading ??= getNavigation(props.project.id).then((data) => {
    if (mounted)
      settings.value = data
  }).finally(() => {
    loading = undefined
  })
  return loading
}
async function openEditor(scope: Scope) {
  if (busy.value)
    return
  error.value = ""
  const openedFrom = route.path
  try {
    if (!settings.value)
      await load()
    if (!mounted || !settings.value || openedFrom !== route.path)
      return
    if (scope === "default" && (!settings.value.can_edit_default || route.name !== "project-settings"))
      return
    previous.value = settings.value[scope]
    editor.value = scope
    menu.value = false
  }
  catch {
    error.value = $t("projectNav.loadError")
    message.error(error.value)
  }
}
provide(defaultNavigationKey, {
  available: computed(() => settings.value?.can_edit_default ?? props.canShowSettings),
  open: () => { void openEditor("default") },
})
function closeEditor() {
  editor.value = null
  error.value = ""
  if (route.query.navigation)
    void router.replace({ path: route.path, query: { ...route.query, navigation: undefined }, hash: route.hash })
}
watch(() => [route.name, route.query.navigation] as const, ([, value]) => {
  editor.value = null
  if (props.signedIn && (value === "personal" || value === "default"))
    void openEditor(value)
}, { immediate: true })
onMounted(() => {
  if (props.signedIn)
    void load().catch(() => {})
})
async function persist(scope: Scope, value: Layout) {
  if (busy.value || !settings.value)
    return
  busy.value = true
  error.value = ""
  try {
    const expected = editor.value ? previous.value : settings.value[scope]
    const saved = await saveNavigation(props.project.id, scope, value, expected)
    if (!mounted)
      return
    settings.value = { ...settings.value, [scope]: saved.pinned }
    closeEditor()
    dismissMenu()
    message.success($t("projectNav.saved"))
  }
  catch (e) {
    if (!mounted)
      return
    const status = (e as { response?: { status?: number } }).response?.status
    error.value = $t(status === 409 ? "projectNav.conflict" : "projectNav.saveError")
    if (status === 409) {
      try {
        await load()
        previous.value = settings.value[scope]
      }
      catch { error.value = $t("projectNav.loadError") }
    }
  }
  finally { busy.value = false }
}
function quickPin(id: Section) {
  const next = pinned.value.includes(id) ? pinned.value.filter(key => key !== id) : [id, ...pinned.value]
  void persist("personal", next)
}
</script>

<style scoped>
.more-list { width: min(248px, 72vw); }
.more-sections { max-height: min(48dvh, 380px); overflow-y: auto; }
.more-row, .more-row a, .customize { display: flex; align-items: center; gap: 8px; }
.more-row a, .customize { padding: 8px; border-radius: 6px; flex: 1; text-align: left; color: inherit; }
.more-row a:hover, .customize:hover { background: var(--n-action-color, rgba(110,130,160,.1)); }
.more-row a[aria-current=page] { color: var(--primary-color); }
.customize { width: 100%; }
</style>
