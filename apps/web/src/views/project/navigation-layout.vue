<template>
  <content-layout :title="title" :tabs="tabs" show-tab-icons compact-header wrapper-class="project-tabs size-full min-w-0 flex-1">
    <template #title><slot name="title" /></template>
    <template v-if="signedIn" #suffix>
      <div class="project-nav-tools flex items-center gap-2">
        <div class="project-nav-actions flex flex-wrap items-center justify-end gap-2">
          <slot name="actions" />
          <slot name="after" />
        </div>
        <n-popover v-model:show="menu" trigger="click" placement="bottom-end" :show-arrow="false" @keydown.esc="dismissMenu">
          <template #trigger>
            <n-button ref="trigger" class="project-nav-more" size="small" data-testid="project-more" :aria-expanded="menu" @keydown.esc="dismissMenu">{{ $t('common.more') }}</n-button>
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
import { useOrganizationModules } from "@/store/modules/organizationModules"
import { defaultNavigationKey, pinnedSections, platformLayout, projectSections } from "@/utils/projectNavigation"
import { useClosableMessage } from "@airalogy/composables"
import { $t } from "@airalogy/shared/locales"
import AdjustmentsIcon from "~icons/tabler/adjustments-horizontal"
import PinIcon from "~icons/tabler/pin"
import UnpinIcon from "~icons/tabler/pinned-off"
import NavigationEditor from "./navigation-editor.vue"

const props = defineProps<{ project: Api.Project.MyProjectInfo, title: string, signedIn: boolean, canShowSettings: boolean, showOperations: boolean }>()
const features = useOrganizationModules()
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
const active = computed(() => route.name)
function allowed(id: Section) {
  if (!features.allows(id) || !router.hasRoute(id))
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
  if (props.signedIn && current && features.allows(current[0]) && !result.some(item => item.name === current[0]))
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
// Aira and the project permissions can arrive after the tab bar first renders.
// Keep the selection in view on layout changes without fighting manual scrolling.
watch([trigger, active, tabs], ([button, current], _, cleanup) => {
  const nav = button?.$el.closest(".n-tabs-nav")
  const content = nav?.querySelector<HTMLElement>(".n-tabs-nav-scroll-content")
  const scroll = content?.parentElement
  if (!content || !scroll)
    return

  const sections = Array.from(content.querySelectorAll<HTMLElement>(".n-tabs-tab[data-name]"))
  const selected = sections.find(tab => tab.dataset.name === current)
  const reveal = () => {
    if (!selected)
      return
    const bounds = scroll.getBoundingClientRect()
    const rect = selected.getBoundingClientRect()
    if (rect.left >= bounds.left && rect.right <= bounds.right)
      return
    // Start on a whole label, keeping as many preceding sections as fit.
    const first = sections.find(tab => tab.getBoundingClientRect().left >= rect.right - bounds.width) ?? selected
    scroll.scrollLeft += first.getBoundingClientRect().left - bounds.left
  }
  const resize = new ResizeObserver(reveal)
  resize.observe(scroll)
  resize.observe(content)
  reveal()

  // Use the same visibility boundary for the strip and the More menu.
  const overflow = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      const tab = entry.target as HTMLElement
      const id = tab.dataset.name!
      const hidden = entry.intersectionRatio < 0.99
      tab.toggleAttribute("data-clipped", hidden)
      if (hidden)
        clipped.value.add(id)
      else
        clipped.value.delete(id)
    }
  }, { root: scroll, threshold: 0.99 })
  for (const tab of sections)
    overflow.observe(tab)
  cleanup(() => {
    resize.disconnect()
    overflow.disconnect()
  })
}, { flush: "post" })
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
.more-row a:focus-visible, .customize:focus-visible { outline: 2px solid var(--primary-color); outline-offset: -2px; }
@media (pointer: coarse) {
  .more-row a, .more-row .n-button, .customize { min-height: 40px; }
  .more-row .n-button { min-width: 40px; }
}
</style>

<style>
/* Target only the outer project strip, leaving tabs inside each page alone. */
.project-tabs {
  container: project-tabs / inline-size;
}
/* Leave room for contextual actions before moving whole tabs to More. */
.project-tabs > .n-tabs-nav > .n-tabs-nav-scroll-wrapper {
  --n-tab-font-size: 16px;
  --n-tab-gap: 12px;
  --n-tab-padding: 10px 0;
}
.project-tabs > .n-tabs-nav .n-tabs-tab {
  min-height: 44px;
}
.project-tabs > .n-tabs-nav .n-tabs-bar {
  height: 3px;
}
@container project-tabs (max-width: 460px) {
  .project-tabs > .n-tabs-nav .n-tabs-tab__label svg { display: none; }
}
@container project-tabs (max-width: 760px) {
  .project-tabs > .n-tabs-nav:has(.project-nav-actions > :nth-child(2)) {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    column-gap: 10px;
    > .n-tabs-nav__suffix, .project-nav-tools {
      display: contents;
    }
  }
  .project-nav-actions {
    grid-column: 1 / -1;
    grid-row: 1;
    padding-block: 4px;
  }
  .project-tabs > .n-tabs-nav > .n-tabs-nav-scroll-wrapper {
    grid-row: 2;
    grid-column: 1;
    min-width: 0;
    --n-tab-font-size: 14px;
    --n-tab-gap: 11px;
    &::before, &::after { opacity: .4; }
  }
  .project-nav-more {
    grid-row: 2;
    grid-column: 2;
  }
}
@media (pointer: coarse) {
  .project-nav-tools .n-button { min-height: 40px; }
}
/* A label belongs either in the strip or in More, including at tablet widths. */
.project-tabs > .n-tabs-nav .n-tabs-tab[data-clipped]:not(.n-tabs-tab--active):not(:focus-within) {
  pointer-events: none;
  .n-tabs-tab__label { visibility: hidden; }
}
</style>
