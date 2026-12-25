<script setup lang="ts">
import type { Shortcut, useWorkspaceShortcuts } from "@/composables/useWorkspaceShortcuts"
import { WorkspaceNavIcon } from "@/components/common/workspace-navigation-icons"
import { shortcutGroup, shortcutKey } from "@/composables/useWorkspaceShortcuts"
import { PinnedResourceType as Kind } from "@/service/api/pinned-items"
import { useInstanceStore } from "@/store/modules/instance"
import { useMediaQuery, useStorage } from "@vueuse/core"
import ChevronIcon from "~icons/tabler/chevron-down"
import DotsIcon from "~icons/tabler/dots"
import DraftIcon from "~icons/tabler/file-pencil"
import PinIcon from "~icons/tabler/pin"
import PinFilled from "~icons/tabler/pin-filled"
import PlusIcon from "~icons/tabler/plus"
import XIcon from "~icons/tabler/x"
import { useI18n } from "vue-i18n"
import SidebarPinPicker from "./sidebar-pin-picker.vue"

const props = defineProps<{ shortcuts: ReturnType<typeof useWorkspaceShortcuts> }>()
defineEmits<{ navigate: [] }>()
const { t, locale } = useI18n()
const { owner, current, frequent, pinned, resume, busy, failed, hide, pin, unpin, move, refresh } = props.shortcuts
const instance = useInstanceStore()
const route = useRoute()
const touch = useMediaQuery("(max-width: 800px), (hover: none), (pointer: coarse)")
const compact = useMediaQuery("(max-height: 900px)")
type Group = ReturnType<typeof shortcutGroup>
// Reuse the existing account's project and unfinished-work disclosure preferences.
const closed = useStorage(computed(() => `airalogy.sidebar.sections.${owner.value}`), { resume: false })
const projectsClosed = useStorage(computed(() => `airalogy.sidebar.projects.${owner.value}`), false)
const expanded = reactive({ projects: false, quick: false })
const adding = ref<Group>()
const icons = ["", "labs-my", "project-dashboard", "protocols-my", "profile-records", "research-documents", "project-work"]
function group(key: Group, recent: Shortcut[], limit: number) {
  const fixed = pinned.value.filter(item => shortcutGroup(item) === key)
  const slots = Math.max(1, limit - fixed.length)
  const projects = key === "projects"
  return {
    key,
    title: t(projects ? "page.home.desk.frequent" : "sidebar.quick"),
    add: t(projects ? "sidebar.addProject" : "sidebar.add"),
    closed: projects ? projectsClosed.value : closed.value.resume,
    count: fixed.length + recent.length,
    fixed: fixed.length,
    canExpand: recent.length > slots,
    rows: [...fixed, ...(expanded[key] ? recent : recent.slice(0, slots))],
  } as const
}
const groups = computed(() => [
  group("projects", frequent.value, compact.value ? 3 : 4),
  group("quick", resume.value, compact.value ? 2 : 3),
])
function setClosed(key: Group, value: boolean) {
  if (key === "projects")
    projectsClosed.value = value
  else
    closed.value.resume = value
}
function projectColor(id: string) {
  const value = Array.from(id).reduce((n, char) => (n * 31 + char.charCodeAt(0)) >>> 0, 0)
  return ["#397bea", "#139284", "#9869dc", "#ca8235", "#5a73c1"][value % 5]
}
function projectParams(item: Shortcut) {
  return typeof item.to === "object" && "params" in item.to ? item.to.params : undefined
}
function selected(item: Shortcut) {
  if (item.kind !== Kind.Project)
    return !!current.value && shortcutKey(current.value) === shortcutKey(item)
  const params = projectParams(item)
  return !!params && route.params.projectUid === params.projectUid && (!route.params.labUid || route.params.labUid === params.labUid)
}
function subtitle(item: Shortcut) {
  if (item.kind === Kind.Project) {
    const params = projectParams(item)
    return [!instance.isSingleLab && params?.labUid, params?.projectUid].filter(Boolean).join(" / ")
  }
  if (item.draft && item.time) {
    const date = new Date(item.time)
    const format: Intl.DateTimeFormatOptions = date.toDateString() === new Date().toDateString()
      ? { hour: "2-digit", minute: "2-digit", hour12: false }
      : { month: "numeric", day: "numeric" }
    return [t("sidebar.draft"), `#${item.draft.slice(-5)}`, date.toLocaleString(locale.value, format)].join(" · ")
  }
  return [t(`sidebar.type${item.kind}`), item.project].filter(Boolean).join(" · ")
}
function label(item: Shortcut) {
  return [item.title, subtitle(item)].filter(Boolean).join(" · ")
}
function options(item: Shortcut, index: number, fixed: number) {
  if (item.pin) {
    return [
      { key: "up", label: t("sidebar.up"), disabled: busy.value || index === 0 },
      { key: "down", label: t("sidebar.down"), disabled: busy.value || index === fixed - 1 },
      { key: "unpin", label: t("sidebar.unpin"), disabled: busy.value },
    ]
  }
  return [
    { key: "pin", label: t(item.local ? "sidebar.syncFirst" : "sidebar.pin"), disabled: item.local || busy.value },
    ...(item.kind === Kind.Project ? [] : [{ key: "hide", label: t("sidebar.hide") }]),
  ]
}
function manage(action: string, item: Shortcut) {
  if (action === "pin") {
    adding.value = undefined
    setClosed(shortcutGroup(item), false)
    void pin(item)
  }
  else if (action === "hide") {
    hide(item)
  }
  else if (action === "unpin") {
    void unpin(item)
  }
  else {
    void move(item, action === "up" ? -1 : 1)
  }
}
watch(owner, () => {
  adding.value = undefined
  expanded.projects = expanded.quick = false
})
</script>

<template>
  <section
    v-for="section in groups" :key="section.key" class="shortcut-group" :aria-label="section.title"
    :data-testid="section.key === 'projects' ? 'sidebar-frequent' : 'sidebar-quick'"
  >
    <div class="group-header">
      <button type="button" class="toggle" :aria-expanded="!section.closed" @click="setClosed(section.key, !section.closed)">
        <chevron-icon aria-hidden="true" :class="{ rotated: section.closed }" />{{ section.title }}
      </button>
      <slot v-if="current && shortcutGroup(current) === section.key" />
      <button
        type="button" class="action" data-testid="add-shortcut" :title="section.add" :aria-label="section.add"
        aria-haspopup="dialog" :aria-expanded="adding === section.key" @click="adding = section.key"
      >
        <plus-icon aria-hidden="true" />
      </button>
    </div>
    <template v-if="!section.closed">
      <div
        v-for="(item, index) in section.rows" :key="shortcutKey(item)" class="shortcut"
        :class="{ selected: selected(item), separator: section.fixed && index === section.fixed }"
        :data-kind="item.kind" :data-pinned="!!item.pin"
      >
        <router-link class="destination" :to="item.to" :title="label(item)" :aria-label="label(item)" @click="$emit('navigate')">
          <span v-if="item.kind === Kind.Project" class="project-mark" :style="{ background: projectColor(item.id) }" />
          <draft-icon v-else-if="item.draft" class="draft-icon" />
          <workspace-nav-icon v-else :name="icons[item.kind]!" />
          <span class="text">
            <span class="truncate">{{ item.title }}</span>
            <small v-if="item.kind >= Kind.Record || (item.kind === Kind.Project && section.rows.some(other => other.id !== item.id && other.title === item.title))" class="truncate">{{ subtitle(item) }}</small>
          </span>
        </router-link>
        <pin-filled v-if="item.pin" class="pin-mark" :aria-label="t('sidebar.pinned')" />
        <n-dropdown
          v-if="item.pin || touch" trigger="click" :options="options(item, index, section.fixed)"
          @select="manage($event, item)"
        >
          <button
            type="button" class="action subtle" data-testid="shortcut-menu" aria-haspopup="menu"
            :aria-label="`${t(item.pin ? 'sidebar.manage' : 'common.more')} · ${item.title}`" :title="t(item.pin ? 'sidebar.manage' : 'common.more')"
          >
            <dots-icon aria-hidden="true" />
          </button>
        </n-dropdown>
        <template v-else>
          <button
            type="button" class="action subtle" data-testid="shortcut-pin" :disabled="item.local || busy"
            :aria-label="`${t(item.local ? 'sidebar.syncFirst' : 'sidebar.pin')} · ${item.title}`"
            :title="t(item.local ? 'sidebar.syncFirst' : 'sidebar.pin')" @click="manage('pin', item)"
          >
            <pin-icon aria-hidden="true" />
          </button>
          <button
            v-if="item.kind !== Kind.Project" type="button" class="action subtle" data-testid="shortcut-hide"
            :aria-label="`${t('sidebar.hide')} · ${item.title}`" :title="t('sidebar.hide')" @click="hide(item)"
          >
            <x-icon aria-hidden="true" />
          </button>
        </template>
      </div>
      <button v-if="section.canExpand" class="secondary" type="button" :aria-expanded="expanded[section.key]" @click="expanded[section.key] = !expanded[section.key]">
        {{ t(expanded[section.key] ? 'sidebar.less' : 'sidebar.all', { count: section.count }) }}
      </button>
    </template>
  </section>
  <button v-if="failed" class="secondary" type="button" @click="refresh">{{ t('sidebar.retry') }}</button>
  <sidebar-pin-picker
    v-if="adding" :group="adding" :shortcuts="shortcuts" :subtitle="subtitle"
    @choose="manage('pin', $event)" @close="adding = undefined"
  />
</template>

<style scoped>
.shortcut-group { padding-top: 9px; margin-top: 10px; border-top: 1px solid #e1e7f1; }
.group-header, .shortcut, .action, .toggle, .destination { display: flex; align-items: center; }
button { border: none; padding: 0; background: none; cursor: pointer; font: inherit; color: inherit; }
button:disabled { opacity: .45; cursor: default; }
.group-header { color: #596d88; font-size: 12px; margin: 0 2px 3px; }
.toggle { flex: 1; gap: 6px; min-height: 30px; font-weight: 600; padding-left: 5px; text-align: left; }
.toggle svg { width: 14px; height: 14px; flex: none; }
.rotated { transform: rotate(-90deg); }
.action { width: 28px; height: 30px; justify-content: center; border-radius: 6px; color: #61738e; flex: none; }
.action svg, .draft-icon { flex: none; width: 16px; height: 16px; }
.action:enabled:hover { background: #dce7f7; color: #165bb7; }
.shortcut { position: relative; padding-right: 2px; border-radius: 8px; min-height: 36px; }
.shortcut:hover, .shortcut:focus-within { background: #eaf0f9; }
.shortcut.selected { color: #115ed2; background: #e2edff; }
.separator { margin-top: 8px; }
.separator::before { content: ""; position: absolute; inset: -5px 10px auto; height: 1px; background: #e1e7f1; }
.destination { flex: 1; min-width: 0; padding: 7px 0 7px 12px; gap: 10px; color: inherit; font-size: 13px; line-height: 19px; }
.project-mark { flex: none; width: 9px; height: 9px; border-radius: 3px; margin-inline: 3px; }
.draft-icon { color: #1a6cd4; }
.pin-mark { width: 14px; height: 14px; color: #5176aa; flex: none; margin-inline: 6px; }
.text { display: grid; min-width: 0; gap: 2px; }
small, .secondary { color: #60718a; font-size: 12px; line-height: 17px; }
.secondary { padding: 6px 12px; }
.toggle:hover, .secondary:hover { color: #165bb7; }
@media (min-width: 801px) and (hover: hover) and (pointer: fine) {
  .shortcut:not(:hover, :focus-within) .subtle { position: absolute; right: 0; opacity: 0; pointer-events: none; }
  .shortcut:is(:hover, :focus-within) .pin-mark { display: none; }
  .shortcut:not(:hover, :focus-within) .destination { padding-right: 8px; }
}
@media (max-width: 800px), (hover: none), (pointer: coarse) {
  .shortcut, .toggle, .action, .secondary { min-height: 44px; }
  .action { width: 44px; }
  .text small { white-space: normal; overflow-wrap: anywhere; }
}
@media (max-height: 900px) {
  .shortcut-group { margin-top: 6px; padding-top: 5px; }
  .destination { padding-block: 5px; }
  .secondary { padding-block: 2px; }
}
</style>
