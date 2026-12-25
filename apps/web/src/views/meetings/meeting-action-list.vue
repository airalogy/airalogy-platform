<script setup lang="ts">
import type { Task } from "@/service/api/meeting-workspace"
import type { Meeting, MeetingMember } from "@/service/api/meetings"
import type { ProjectPerson } from "@/service/api/project-people"
import type { ProjectWork } from "@/service/api/project-work"
import type { DependencyItem } from "@/views/project-work/dependency-graph"
import PersonAvatar from "@/components/common/person-avatar.vue"
import { localDocumentDate } from "@/utils/documentBrowse"
import ActionPanel from "@/views/project-work/action-panel.vue"
import { closed, period } from "@/views/project-work/action-plan"
import ActionStatus from "@/views/project-work/action-status.vue"
import { onDetachedUndo } from "@/views/project-work/completion"
import DependencyStatus from "@/views/project-work/dependency-status.vue"
import CalendarIcon from "~icons/tabler/calendar-event"
import BranchIcon from "~icons/tabler/git-branch"
import RowsIcon from "~icons/tabler/list"
import ListIcon from "~icons/tabler/list-check"
import LockIcon from "~icons/tabler/lock"
import ExpandIcon from "~icons/tabler/maximize"
import MessageIcon from "~icons/tabler/message-circle"
import { defineAsyncComponent } from "vue"
import { useI18n } from "vue-i18n"

const props = defineProps<{
  meeting?: Meeting
  members?: MeetingMember[]
  people?: ProjectPerson[]
  tasks: Task[]
  loaded: boolean
}>()
const emit = defineEmits<{ saved: [item: ProjectWork], refresh: [] }>()
const route = useRoute()
const router = useRouter()
const DependencyGraph = defineAsyncComponent(() => import("../project-work/dependency-graph.vue"))
const graph = computed({
  get: () => Boolean(props.meeting && route.query.actions === "dependencies"),
  set: (value: boolean) => {
    void router.replace({
      name: "project-meetings",
      params: route.params,
      query: { ...route.query, actions: value ? "dependencies" : undefined },
    })
  },
})
const actions = ref<HTMLElement>()
const loadingHeight = ref("")
const graphSpace = ref<HTMLElement>()
const dialogBody = ref<HTMLElement>()
const expanded = ref(false)
const reservedHeight = ref("")
function expandGraph() {
  // Keep the reading position while the same interactive graph moves into the dialog.
  reservedHeight.value = `${graphSpace.value?.offsetHeight ?? 0}px`
  expanded.value = true
}
// Only a direct link to a graph should locate the action panel on page load.
let locateGraph = graph.value
function graphMounted() {
  requestAnimationFrame(() => {
    loadingHeight.value = ""
  })
  if (!locateGraph)
    return
  locateGraph = false
  requestAnimationFrame(() => actions.value?.scrollIntoView({ block: "start", behavior: "instant" }))
}
const { t, locale } = useI18n()
const tr = (key: string) => t(`page.actions.${key}`)
const filter = ref("all")
const owner = ref<string | null>(null)
const active = ref<{ id: string, restricted: boolean }>()
const showClosed = ref(false)
const rows = computed(() => {
  const linked = (props.meeting?.work ?? []).map(({ item }) => {
    const person = props.people?.find(p => p.id === item.assignee_person_id)
    const account = item.assignee_user_id || person?.user_id
    const member = props.members?.find(m => m.id === account)
    const name = person?.display_name || person?.name || item.assignee_name || item.people_snapshot?.find(p => p.id === item.assignee_person_id)?.name
      || member?.name || member?.username || t(account ? "page.projectWork.formerMember" : "page.projectWork.unassigned")
    const collaborators = [
      ...(item.collaborator_ids || []).map((id) => {
        const user = props.members?.find(m => m.id === id)
        return user?.name || user?.username || t("page.projectWork.formerMember")
      }),
      ...(item.collaborator_person_ids || []).map((id) => {
        const contact = props.people?.find(p => p.id === id)
        return contact?.display_name || contact?.name || item.people_snapshot?.find(p => p.id === id)?.name || t("page.projectWork.formerMember")
      }),
    ]
    return {
      item,
      collaborators: collaborators.join(locale.value.startsWith("zh") ? "、" : ", "),
      task: undefined as Task | undefined,
      name,
      avatar: member?.avatar_url,
      key: account || item.assignee_person_id || "none",
      group: item.state === "on_hold" ? "on_hold" : closed(item.state) ? "closed" : period(item),
    }
  })
  const ids = new Set(linked.map(row => row.item.id))
  const extra = props.tasks.filter(task => !ids.has(task.id)).map((task) => {
    const item = {
      id: task.id,
      title: task.title,
      work_number: task.work_number,
      prerequisites: undefined,
      state: task.state,
      planned_end: task.due,
      plan_week: task.plan_week,
      long_term: task.long_term,
      assignee_user_id: task.assignee_id,
      assignee_person_id: task.assignee_person_id || null,
      deadline_note: "",
      next_step: "",
      blocker: "",
    }
    const member = props.members?.find(m => m.id === task.assignee_id)
    return {
      item,
      task,
      collaborators: "",
      name: task.assignee_name || member?.name || t("page.projectWork.unassigned"),
      avatar: member?.avatar_url,
      key: task.assignee_id || task.assignee_person_id || "none",
      group: item.state === "on_hold" ? "on_hold" : closed(item.state) ? "closed" : period(item),
    }
  })
  return [...linked, ...extra]
})
const owners = computed(() => Array.from(new Map(rows.value.map(r => [r.key, { label: r.name, value: r.key }])).values()))
watch([owners, () => props.loaded], ([values, loaded]) => {
  if (loaded && !values.some(option => option.value === owner.value))
    owner.value = null
})
const selected = computed(() => rows.value.filter(r => !owner.value || r.key === owner.value))
const done = computed(() => selected.value.filter(r => r.item.state === "done").length)
const cancelled = computed(() => selected.value.filter(r => r.item.state === "cancelled").length)
const counts = computed(() => {
  const all = selected.value.length
  const complete = done.value + cancelled.value
  return { all, open: all - complete, closed: complete }
})
const groups = computed(() => ["earlier", "this", "next", "later", "long", "unscheduled", "on_hold", "closed"]
  .filter(key => filter.value === "all" || (filter.value === "closed") === (key === "closed"))
  .map(key => ({ key, entries: selected.value.filter(r => r.group === key) }))
  .filter(group => group.entries.length))
// Reserve space while the lazy layout loads. Otherwise a short meeting can
// clamp the page scroll offset for one frame when the list unmounts.
watch(graph, (show) => {
  loadingHeight.value = show && actions.value && groups.value.length ? `${actions.value.offsetHeight}px` : ""
})
const graphItems = computed(() => {
  const linked = new Map<string, DependencyItem>()
  for (const { item, task, name, collaborators } of rows.value) {
    linked.set(item.id, {
      id: item.id,
      title: item.title,
      work_number: item.work_number,
      state: item.state,
      owner: [name, collaborators].filter(Boolean).join(" · "),
      due: item.planned_end,
      restricted: !!task && task.audience !== "project",
      parents: "dependency_ids" in item ? item.dependency_ids : [],
    })
  }
  // Only add references returned by the meeting itself. A project graph may
  // contain unrelated work and is never fetched from a meeting.
  for (const { item } of rows.value) {
    for (const ref of item.prerequisites || []) {
      if (ref && !linked.has(ref.id))
        linked.set(ref.id, { ...ref, owner: ref.assignee_name || t("page.projectWork.unassigned"), parents: [], external: true })
    }
  }
  return [...linked.values()]
})
function follow(id: string) {
  expanded.value = false
  const task = rows.value.find(row => row.item.id === id)?.task
  active.value = { id, restricted: !!task && task.audience !== "project" }
}
function openItem(id: string) {
  expanded.value = false
  const task = rows.value.find(row => row.item.id === id)?.task
  void router.push(task
    ? task.href || { name: "my-work", query: { task: id } }
    : { name: "project-work", params: route.params, query: { item: id } })
}
onDetachedUndo(saved)
function saved(item: ProjectWork | Task) {
  if ("project_id" in item && props.meeting?.work?.some(w => w.item.id === item.id))
    emit("saved", item)
  else if (props.tasks.some(task => task.id === item.id))
    emit("refresh")
}
</script>

<template>
  <div ref="actions" class="actions" :style="{ minHeight: loadingHeight }">
    <header>
      <h2 class="aira-type-section-title">
        <list-icon />{{ t("page.meetings.actions") }} <span class="count">{{ rows.length }}</span>
      </h2>
      <div v-if="meeting && rows.length" class="switch view-switch" role="group" :aria-label="t('page.projectWork.view')">
        <button type="button" :aria-pressed="!graph" data-testid="meeting-view-list" @click="graph = false">
          <rows-icon />{{ t("page.projectWork.views.list") }}
        </button>
        <button type="button" :aria-pressed="graph" data-testid="meeting-view-dependencies" @click="graph = true">
          <branch-icon />{{ t("page.projectWork.graphView") }}
        </button>
      </div>
      <slot name="tools" />
    </header>
    <slot />
    <template v-if="!rows.length">
      <p v-if="loaded" class="aira-type-meta mt-3">
        {{ t("page.meetings.noLinkedWork") }}
      </p>
    </template>
    <template v-else>
      <div v-if="rows.length" class="progress">
        <span class="track" aria-hidden="true"><span :style="{ width: `${done / Math.max(1, counts.all - cancelled) * 100}%` }" /></span>
        {{ t("page.actions.progress", { done, total: counts.all - cancelled }) }}
        <span v-if="cancelled"> · {{ t("page.actions.dropped", { n: cancelled }) }}</span>
      </div>
      <div class="toolbar">
        <div class="switch" role="group" :aria-label="tr('statusFilter')">
          <button v-for="(count, key) in counts" :key="key" type="button" :aria-pressed="filter === key" @click="filter = key">
            {{ tr(key) }} <span>{{ count }}</span>
          </button>
        </div>
        <n-select v-model:value="owner" clearable filterable :placeholder="tr('owners')" :aria-label="tr('owners')" size="small" :options="owners" class="owner-filter" />
      </div>
      <p v-if="!groups.length" class="aira-type-meta">
        {{ tr("nothing") }}
      </p>
      <div v-else-if="graph" ref="graphSpace" :style="{ minHeight: expanded ? reservedHeight : undefined }">
        <n-modal
          v-model:show="expanded" preset="card" class="meeting-graph-dialog"
          :title="t('page.projectWork.graphView')" :aria-label="t('page.projectWork.graphView')"
          :style="{ width: 'min(1120px, calc(100vw - 24px))' }"
          :content-style="{ maxHeight: 'calc(92dvh - 72px)', overflow: 'auto', padding: 'clamp(12px, 2vw, 24px)' }"
        >
          <div ref="dialogBody" />
        </n-modal>
        <teleport :to="dialogBody || 'body'" :disabled="!expanded || !dialogBody">
          <dependency-graph
            meeting :items="graphItems" :matches="groups.flatMap(group => group.entries.map(entry => entry.item.id))"
            @open="openItem" @follow="follow" @vue:mounted="graphMounted"
          >
            <n-button v-if="!expanded" text type="primary" size="small" data-testid="expand-dependencies" aria-haspopup="dialog" @click="expandGraph">
              <template #icon><expand-icon /></template>{{ t("page.projectWork.expandGraph") }}
            </n-button>
          </dependency-graph>
        </teleport>
      </div>
      <section v-for="group in graph ? [] : groups" :key="group.key" :data-testid="`group-${group.key}`">
        <button v-if="group.key === 'closed' && filter === 'all'" type="button" class="closed-toggle" :aria-expanded="showClosed" :aria-label="t(showClosed ? 'page.meetings.hideClosed' : 'page.meetings.expandClosed')" @click="showClosed = !showClosed">
          {{ showClosed ? '▾' : '▸' }} {{ tr(group.key) }} · {{ group.entries.length }}
        </button>
        <h3 v-else>
          {{ tr(group.key) }} <span>{{ group.entries.length }}</span>
        </h3>
        <ul v-if="group.key !== 'closed' || filter === 'closed' || showClosed">
          <li v-for="{ item, task, name, avatar, collaborators } in group.entries" :key="item.id">
            <div class="info">
              <div class="title">
                <action-status class="badge" :state="item.state" />
                <span v-if="task && task.audience !== 'project'" class="locked"><lock-icon aria-hidden="true" />{{ t(`page.meetingSpace.${task.audience}`) }}</span>
                <span v-if="item.work_number" class="mr-1 text-sm text-gray-500 font-mono">#{{ item.work_number }}</span><router-link :to="task ? task.href || { name: 'my-work', query: { task: task.id } } : { name: 'project-work', params: route.params, query: { item: item.id } }">
                  {{ item.title }}
                </router-link>
              </div>
              <div class="metadata">
                <span><person-avatar :name="name" :src="avatar" :unassigned="!item.assignee_user_id && !item.assignee_person_id" />{{ name }}</span>
                <span v-if="collaborators" class="collaborators">{{ t("page.projectWork.collaborators") }} · {{ collaborators }}</span>
                <span v-if="item.plan_week && !['this', 'next'].includes(group.key)"><calendar-icon />{{ t("page.actions.weekOf", { date: item.plan_week }) }}</span>
                <span v-if="item.planned_end" :class="{ late: !closed(item.state) && item.planned_end < localDocumentDate() }">
                  <calendar-icon />{{ t("page.myWork.due", { day: item.planned_end }) }}
                  <template v-if="!closed(item.state) && item.planned_end < localDocumentDate()">{{ tr("overdue") }}</template>
                </span>
                <span v-if="item.deadline_note">{{ item.deadline_note }}</span>
              </div>
              <dependency-status v-if="!closed(item.state)" :items="item.prerequisites" />
            </div>
            <button type="button" class="follow" :aria-label="`${tr('follow')} · ${item.title}`" @click="follow(item.id)">
              <message-icon />{{ tr("follow") }}
            </button>
            <p v-if="item.blocker && item.state === 'blocked'" class="late">
              {{ t("page.projectWork.blocker") }} · {{ item.blocker }}
            </p>
            <p v-if="item.next_step && !closed(item.state)">
              {{ t("page.projectWork.nextStep") }} · {{ item.next_step }}
            </p>
          </li>
        </ul>
      </section>
    </template>
    <action-panel v-if="active" :id="active.id" :key="active.id" :restricted="active.restricted" @saved="saved" @close="active = undefined" />
  </div>
</template>

<style scoped>
.count,.locked { display:inline-flex; align-items:center; gap:.25rem; font-weight:500; font-size:.8rem; padding:.1rem .45rem; border-radius:6px; background:#edf3fa; color:#486080; }
.locked { background:#f4effb; color:#684291; }
.closed-toggle { display:block; padding:.7rem 0; color:var(--aira-text-secondary); font-weight:550; }
.progress { margin-top:.8rem; }

.actions { min-width:0; color:var(--aira-text-primary); overflow-wrap:anywhere; }
header, h2, .progress, .toolbar, .switch, h3, li, .title, .metadata, .metadata > span, .follow { display:flex; align-items:center; gap:.5rem; }
header, .toolbar { justify-content:space-between; flex-wrap:wrap; }
h2, h3, p, ul { margin:0; }
h2 svg { color:#236ccc; width:21px; height:21px; }
.progress, .metadata, p { color:var(--aira-text-secondary); font-size:.84rem; }
.progress { flex-wrap:wrap; font-variant-numeric:tabular-nums; }
.track { width:80px; height:6px; background:#e7edf5; border-radius:6px; overflow:hidden; }
.track span { display:block; background:#159578; height:100%; }
.toolbar { margin:1rem 0; }
.owner-filter { width:min(100%, 12rem); }
.switch { gap:2px; flex-wrap:wrap; padding:3px; background:#f1f5fa; border-radius:9px; }
.view-switch { margin-right:auto; }
.view-switch button { display:flex; align-items:center; justify-content:center; gap:5px; }
.view-switch svg { width:16px; height:16px; }
.actions { container-type:inline-size; scroll-margin-top:96px; }
@container (max-width:560px) {
  .view-switch { order:3; width:100%; }
  .view-switch button { flex:1; min-height:38px; }
}
button { font-size:.85rem; color:#52647b; border-radius:7px; min-height:32px; padding:0 .7rem; }
button[aria-pressed=true] { background:white; color:#125dbb; font-weight:600; box-shadow:0 1px 4px #13294d17; }
button:focus-visible { outline:2px solid #2177d1; }
h3 { font-weight:600; font-size:.93rem; margin:1rem 0 .5rem; }
h3 span { color:#62748d; font-size:.8rem; font-weight:500; }
ul { padding:0; border:1px solid #dee6f0; border-radius:10px; overflow:hidden; list-style:none; }
li { display:grid; grid-template-columns:minmax(0,1fr) auto; padding:.85rem 1rem; gap:.4rem .65rem; }
li p { margin:0; grid-column:1/-1; }
li + li { border-top:1px solid #e7edf5; }
li:hover, li:focus-within { background:#f9fbfe; }
.info { min-width:0; }
.title { align-items:baseline; font-weight:600; font-size:.97rem; }
.title a:hover { color:#1666c7; text-decoration:underline; }
.badge { flex:none; max-width:45%; }
.metadata, p { margin-top:.4rem; }
.metadata { flex-wrap:wrap; gap:.35rem 1rem; }
.metadata > span { gap:4px; }
.metadata .collaborators { display:inline; min-width:0; overflow-wrap:anywhere; }
.metadata svg, .follow svg { flex:none; width:16px; height:16px; }
.late { color:#b7432d; }
.follow { flex:none; border:1px solid #cddff6; color:#145fb9; gap:.35rem; }
.follow:hover { background:#edf5ff; }
@media(max-width:600px) {
  .switch, .owner-filter { width:100%; }
  button { padding:0 .3rem; min-height:40px; flex:auto; }
  li { padding:.75rem; align-items:flex-start; }
  .title { display:block; }
  .badge { display:inline-block; margin-right:.4rem; }
  .metadata { margin-top:.6rem; }
  .follow { padding:0 .5rem; }
}
</style>
