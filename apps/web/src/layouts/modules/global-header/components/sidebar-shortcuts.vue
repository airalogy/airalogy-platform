<script setup lang="ts">
import type { Shortcut, useWorkspaceShortcuts } from "@/composables/useWorkspaceShortcuts"
import { WorkspaceNavIcon } from "@/components/common/workspace-navigation-icons"
import { shortcutKey } from "@/composables/useWorkspaceShortcuts"
import { PinnedResourceType as Kind } from "@/service/api/pinned-items"
import { useMediaQuery, useStorage } from "@vueuse/core"
import ChevronIcon from "~icons/tabler/chevron-down"
import DotsIcon from "~icons/tabler/dots"
import DraftIcon from "~icons/tabler/file-pencil"
import PinIcon from "~icons/tabler/pin"
import PlusIcon from "~icons/tabler/plus"
import XIcon from "~icons/tabler/x"
import { useI18n } from "vue-i18n"

const props = defineProps<{ shortcuts: ReturnType<typeof useWorkspaceShortcuts> }>()
defineEmits<{ navigate: [] }>()
const { t, locale } = useI18n()
const { owner, current, choices, frequent, pinned, resume, busy, failed, hide, pin, unpin, move, refresh } = props.shortcuts
const closed = useStorage(computed(() => `airalogy.sidebar.sections.${owner.value}`), { resume: false, pinned: false })
const projectsClosed = useStorage(computed(() => `airalogy.sidebar.projects.${owner.value}`), false)
const route = useRoute()
const compactHeight = useMediaQuery("(max-height: 900px)")
const previewLimit = computed(() => compactHeight.value ? 2 : 3)
const more = ref(false)
const adding = ref(false)
const query = ref("")
const icons = ["", "labs-my", "project-dashboard", "protocols-my", "profile-records", "research-documents", "project-work"]
const groups = computed(() => [
  { key: "pinned" as const, items: pinned.value },
  { key: "resume" as const, items: more.value ? resume.value : resume.value.slice(0, previewLimit.value) },
])
function projectColor(id: string) {
  const value = Array.from(id).reduce((n, char) => (n * 31 + char.charCodeAt(0)) >>> 0, 0)
  return ["#397bea", "#139284", "#9869dc", "#ca8235", "#5a73c1"][value % 5]
}
function subtitle(item: Shortcut) {
  const kind = t(`sidebar.type${item.kind}`)
  if (item.draft && item.time) {
    const date = new Date(item.time)
    const format: Intl.DateTimeFormatOptions = date.toDateString() === new Date().toDateString()
      ? { hour: "2-digit", minute: "2-digit", hour12: false }
      : { month: "numeric", day: "numeric" }
    return [t("sidebar.draft"), `#${item.draft.slice(-5)}`, date.toLocaleString(locale.value, format)].join(" · ")
  }
  return [kind, item.project].filter(Boolean).join(" · ")
}
function label(item: Shortcut) {
  return [item.title, subtitle(item)].filter(Boolean).join(" · ")
}
const hits = computed(() => choices.value.filter(c => label(c).toLowerCase().includes(query.value.trim().toLowerCase())))
function manage(action: string, item: Shortcut) {
  if (action === "unpin")
    void unpin(item)
  else
    void move(item, action === "up" ? -1 : 1)
}
function choose(item: Shortcut) {
  adding.value = false
  closed.value.pinned = false
  void pin(item)
}
</script>

<template>
  <section v-if="frequent.length" class="shortcut-group" data-testid="sidebar-frequent">
    <div class="group-header">
      <button type="button" class="toggle" :aria-expanded="!projectsClosed" @click="projectsClosed = !projectsClosed">
        <chevron-icon :class="{ rotated: projectsClosed }" />{{ t('page.home.desk.frequent') }}
      </button>
    </div>
    <template v-if="!projectsClosed">
      <router-link
        v-for="project in frequent" :key="project.id"
        :class="{ selected: route.params.projectUid === project.uid && (!route.params.labUid || route.params.labUid === project.lab_uid) }"
        :title="project.name" class="quick-project"
        :to="{ name: 'project-overview', params: { projectUid: project.uid, labUid: project.lab_uid } }" @click="$emit('navigate')"
      >
        <span class="project-mark" :style="{ background: projectColor(project.id) }" />
        <span class="truncate">{{ project.name }}</span>
      </router-link>
    </template>
  </section>
  <template v-for="group in groups" :key="group.key">
    <section v-if="group.items.length || group.key === 'pinned'" class="shortcut-group" :data-testid="`sidebar-${group.key}`">
      <div class="group-header">
        <button type="button" class="toggle" :aria-expanded="!closed[group.key]" @click="closed[group.key] = !closed[group.key]">
          <chevron-icon :class="{ rotated: closed[group.key] }" />{{ t(`sidebar.${group.key}`) }}
        </button>
        <slot v-if="group.key === 'pinned'" />
        <n-popover v-if="group.key === 'pinned'" v-model:show="adding" trigger="click" placement="bottom-start" :show-arrow="false" :width="290" @update:show="query = ''">
          <template #trigger>
            <button type="button" class="action" :title="t('sidebar.add')" :aria-label="t('sidebar.add')" :aria-expanded="adding"><plus-icon /></button>
          </template>
          <div class="picker" @keydown.esc.stop="adding = false">
            <strong>{{ t('sidebar.add') }}</strong>
            <n-input v-model:value="query" size="small" clearable :placeholder="t('sidebar.search')" />
            <div v-if="hits.length" class="results">
              <button v-for="item in hits" :key="shortcutKey(item)" class="result" type="button" :disabled="busy" :title="label(item)" @click="choose(item)">
                <span class="truncate">{{ item.title }}</span>
                <small class="truncate">{{ subtitle(item) }}</small>
              </button>
            </div>
            <small v-else>{{ t(query ? 'sidebar.noMatches' : 'sidebar.tip') }}</small>
          </div>
        </n-popover>
      </div>
      <template v-if="!closed[group.key]">
        <div
          v-for="(item, index) in group.items" :key="shortcutKey(item)"
          class="shortcut" :class="{ selected: current && shortcutKey(current) === shortcutKey(item) }"
          :data-kind="item.kind"
        >
          <router-link class="destination" :to="item.to" :title="label(item)" :aria-label="label(item)" @click="$emit('navigate')">
            <draft-icon v-if="item.draft" class="draft-icon" />
            <workspace-nav-icon v-else :name="icons[item.kind]!" />
            <span class="text">
              <span class="truncate">{{ item.title }}</span>
              <small v-if="item.kind >= Kind.Record" class="truncate">{{ subtitle(item) }}</small>
            </span>
          </router-link>
          <template v-if="group.key === 'resume'">
            <button type="button" class="action subtle" :disabled="item.local || busy" :aria-label="t('sidebar.pin')" :title="t(item.local ? 'sidebar.syncFirst' : 'sidebar.pin')" @click="choose(item)"><pin-icon /></button>
            <button type="button" class="action subtle" :aria-label="t('sidebar.hide')" :title="t('sidebar.hide')" @click="hide(item)"><x-icon /></button>
          </template>
          <n-dropdown
            v-else trigger="click" :options="[
              { key: 'up', label: t('sidebar.up'), disabled: busy || index === 0 },
              { key: 'down', label: t('sidebar.down'), disabled: busy || index === group.items.length - 1 },
              { key: 'unpin', label: t('sidebar.unpin'), disabled: busy },
            ]" @select="manage($event, item)"
          >
            <button type="button" class="action subtle" :aria-label="`${t('sidebar.manage')} · ${item.title}`" :title="t('sidebar.manage')"><dots-icon /></button>
          </n-dropdown>
        </div>
        <button v-if="group.key === 'resume' && resume.length > previewLimit" class="secondary" type="button" @click="more = !more">{{ t(more ? 'sidebar.less' : 'sidebar.all', { count: resume.length }) }}</button>
        <button v-if="group.key === 'pinned' && failed" class="secondary" type="button" @click="refresh">{{ t('sidebar.retry') }}</button>
        <p v-else-if="group.key === 'pinned' && !group.items.length" class="empty">{{ t('sidebar.tip') }}</p>
      </template>
    </section>
  </template>
</template>

<style scoped>
.quick-project { display:flex; align-items:center; gap:12px; min-height:34px; padding:0 12px; border-radius:8px; color:inherit; }
.quick-project:hover, .quick-project.selected { color:#125bbb; background:#e6effc; }
.project-mark { flex:none; width:9px; height:9px; border-radius:3px; margin-inline:3px; }
@media(max-width:800px) { .quick-project { min-height:44px; } }
.shortcut-group { padding-top: 10px; margin-top: 12px; border-top: 1px solid #e1e7f1; }
.group-header, .shortcut, .action, .toggle, .destination { display: flex; align-items: center; }
button { border: none; padding: 0; background: none; cursor: pointer; font: inherit; color: inherit; }
button:disabled { opacity: .45; cursor: default; }
.group-header { color: #596d88; font-size: 12px; margin: 0 2px 3px; }
.toggle { flex: 1; gap: 6px; min-height: 30px; font-weight: 600; padding-left: 5px; }
.toggle svg { width: 14px; height: 14px; }
.rotated { transform: rotate(-90deg); }
.action { width: 26px; height: 30px; justify-content: center; border-radius: 6px; color: #61738e; flex: none; }
.action svg, .draft-icon { flex: none; width: 16px; height: 16px; }
.action:enabled:hover { background: #dce7f7; color: #165bb7; }
.shortcut { padding-right: 2px; border-radius: 8px; min-height: 36px; }
.shortcut:hover, .shortcut:focus-within, .result:hover { background: #eaf0f9; }
.shortcut.selected { color: #115ed2; background: #e2edff; }
.destination { flex: 1; min-width: 0; padding: 8px 0 8px 12px; gap: 10px; color: inherit; font-size: 13px; line-height: 19px; }
.draft-icon { color: #1a6cd4; }
.text, .picker, .result { display: grid; min-width: 0; gap: 2px; }
small, .empty, .secondary { color: #60718a; font-size: 12px; line-height: 17px; }
.empty { margin: 0; padding: 3px 10px 6px; line-height: 1.6; }
.secondary { padding: 6px 12px; }
.toggle:hover, .secondary:hover { color: #165bb7; }
.picker { gap: 10px; width: 100%; }
.results { max-height: min(40vh, 340px); overflow-y: auto; }
.result { text-align: left; padding: 7px; width: 100%; border-radius: 6px; }
@media (min-width: 801px) and (hover: hover) and (pointer: fine) {
  .shortcut { position: relative; }
  .shortcut:not(:hover, :focus-within) .subtle { position: absolute; right: 0; opacity: 0; pointer-events: none; }
  .shortcut:not(:hover, :focus-within) .destination { padding-right: 8px; }
}
@media (max-width: 800px), (pointer: coarse) {
  .shortcut, .toggle, .action { min-height: 44px; }
  .action { width: 36px; }
  .text small { white-space: normal; overflow-wrap: anywhere; }
}
@media (min-width: 801px) and (max-height: 900px) {
  .shortcut-group { margin-top: 6px; padding-top: 5px; }
  .destination { padding-block: 5px; }
  .secondary { padding-block: 2px; }
}
</style>
