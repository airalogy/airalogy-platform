<script setup lang="ts">
import type { ProjectPerson } from "@/service/api/project-people"
import type { DragSide, ScheduleChange, ScheduleDates, ScheduleRow } from "@/utils/workSchedule"
import PersonAvatar from "@/components/common/person-avatar.vue"
import { templateError } from "@/service/api/document-templates"
import { documentRequest } from "@/service/api/research-documents"
import { useAuthStore } from "@/store/modules/auth"
import { dragSchedule, isOverdue, localDay, scheduleImpact, shiftDay, timelineSpan } from "@/utils/workSchedule"
import DependencyStatus from "@/views/project-work/dependency-status.vue"
import BackIcon from "~icons/tabler/chevron-left"
import ForwardIcon from "~icons/tabler/chevron-right"
import HelpIcon from "~icons/tabler/help-circle"
import Gantt from "frappe-gantt"
import { defineAsyncComponent } from "vue"
import { useI18n } from "vue-i18n"
import ActionStatus from "./action-status.vue"
import { attachBar, connectMarkers } from "./gantt-bars"
import { timelineViewport } from "./gantt-viewport"
import { type DateFilter, filterSchedule } from "./work-filters"

const props = defineProps<{
  projectId: string
  team: boolean
  graph: boolean
  canWrite: boolean
  members: { id: string, name: string, avatar_url?: string | null }[]
  people: ProjectPerson[]
  q: string
  mine: boolean
  person: string | null
  state: string
  dates: DateFilter
  refreshKey: number
}>()
const emit = defineEmits<{ open: [id: string], saved: [] }>()
const DependencyGraph = defineAsyncComponent(() => import("./dependency-graph.vue"))
const route = useRoute()
function rowTitle(row: ScheduleRow) {
  return row.work_number ? `#${row.work_number} ${row.title}` : row.title
}

const { t, locale } = useI18n()
const auth = useAuthStore()
const rows = ref<ScheduleRow[]>([])
const error = ref("")
const busy = ref(false)
const chart = ref<HTMLElement>()
const mode = ref("Week")
const bars = new Map<string, ReturnType<typeof attachBar>>()
const calendarWindow = ref<[Date, Date]>()
// Frappe's native mouse handler installs a document-wide listener without a disposer.
// This view owns pointer, keyboard and confirmation handling on the chart element.
class ProjectGantt extends Gantt {
  override bind_bar_events() {}
  override setup_gantt_dates(refresh: boolean) {
    super.setup_gantt_dates(refresh)
    if (calendarWindow.value) {
      const [first, last] = calendarWindow.value
      if (this.gantt_start > first)
        this.gantt_start = new Date(first)
      if (this.gantt_end < last)
        this.gantt_end = last
    }
    if (mode.value === "Week")
      this.gantt_start.setDate(this.gantt_start.getDate() - (this.gantt_start.getDay() + 6) % 7)
  }
}
let gantt: Gantt | undefined
let viewport: ReturnType<typeof timelineViewport> | undefined
watch(chart, (root, _, cleanup) => {
  if (!root)
    return
  const observer = new ResizeObserver(() => viewport?.fit())
  observer.observe(root)
  cleanup(() => observer.disconnect())
})
const today = ref(localDay(new Date()))
const anchor = ref(today.value)
const edit = ref<ScheduleChange>()
const preview = ref<ScheduleChange[]>()
const cascade = ref(false)
const selected = ref<string | null>(null)
const selectedRow = computed(() => rows.value.find(i => i.id === selected.value))
const byId = computed(() => new Map(rows.value.map(r => [r.id, r])))
const router = useRouter()
function reference(id: string) {
  const row = byId.value.get(id)
  return row && { ...row, href: router.resolve({ name: "project-work", params: route.params, query: { ...route.query, item: id } }).fullPath }
}
const parents = computed(() => edit.value?.dependencies.map(id => reference(id) ?? null))
const children = computed(() => rows.value.filter(r => selected.value && r.dependency_ids.includes(selected.value)).map(r => reference(r.id)!))
const endpoint = computed(() => `/project-work/projects/${props.projectId}/schedule`)
const loading = ref(true)
let epoch = 0
async function load() {
  const ticket = ++epoch
  loading.value = true
  try {
    today.value = localDay(new Date())
    const result = await documentRequest<{ items: ScheduleRow[] }>({ url: endpoint.value })
    if (ticket === epoch) {
      rows.value = result.items
      error.value = ""
    }
  }
  catch (e) {
    if (ticket === epoch)
      error.value = templateError(e, t("page.projectWork.failed"))
  }
  finally {
    if (ticket === epoch)
      loading.value = false
  }
}
watch(() => [props.projectId, props.refreshKey], load, { immediate: true })
const visible = computed(() =>
  filterSchedule(rows.value, props.dates).filter((r) => {
    const person = props.person?.split(":")
    const uid = String(auth.userInfo.id)
    return (
      (!props.q || (/^[\w-]*#\d+$/.test(props.q) ? [`#${r.work_number}`, `${route.params.projectUid}#${r.work_number}`].includes(props.q) : r.title.toLowerCase().includes(props.q.toLowerCase())))
      && (!props.mine || r.assignee_user_id === uid || props.people.some(p => p.user_id === uid && p.id === r.assignee_person_id))
      && (!person || (person[0] === "user"
        ? r.assignee_user_id === person[1] || props.people.some(p => p.user_id === person[1] && p.id === r.assignee_person_id)
        : r.assignee_person_id === person[1]))
        && (props.state === "all"
          || (props.state === "active" ? !["done", "cancelled"].includes(r.state) : props.state === r.state))
    )
  }),
)
const unplanned = computed(() => visible.value.filter(r => !r.planned_start && !r.planned_end))
const graphItems = computed(() => {
  const names = new Map(props.members.map(m => [m.id, m.name]))
  for (const person of props.people) {
    const name = person.display_name || person.name
    names.set(person.id, name)
    if (person.user_id)
      names.set(person.user_id, name)
  }
  return rows.value.map((row) => {
    const owner = row.assignee_person_id || row.assignee_user_id
    return {
      id: row.id,
      title: row.title,
      work_number: row.work_number,
      state: row.state,
      due: row.planned_end,
      owner: owner ? names.get(owner) || t("page.projectWork.formerMember") : t("page.projectWork.unassigned"),
      parents: row.dependency_ids,
    }
  })
})
const planned = computed(() => visible.value.filter(row => row.planned_start || row.planned_end))
function dateLabel(start: string | null, end: string | null, compact = false) {
  const day = (date: string) => compact ? date.slice(5).replace("-", "/") : date
  if (start && end)
    return `${day(start)} – ${day(end)}`
  if (end)
    return t("page.workPlanning.dueOn", { date: day(end) })
  if (start)
    return t("page.workPlanning.startsOn", { date: day(start) })
  return t("page.workPlanning.noDates")
}
const tasks = computed(() => {
  const ids = new Set(planned.value.map(r => r.id))
  return planned.value.map((row) => {
    const span = timelineSpan(row.planned_start, row.planned_end)!
    return {
      id: row.id,
      name: rowTitle(row)
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll("\"", "&quot;")
        .replaceAll("'", "&#39;"),
      start: span.start,
      end: span.end,
      progress: 0,
      dependencies: row.dependency_ids.filter(p => ids.has(p)),
    }
  })
})
const proposed = computed(() => new Map((cascade.value ? preview.value : preview.value?.slice(0, 1))?.map(p => [p.id, p])))
const timeline = computed(() => planned.value.map((row) => {
  const change = proposed.value.get(row.id)
  const start = change ? change.start : row.planned_start
  const end = change ? change.end : row.planned_end
  const overdue = isOverdue(row.state, end, today.value)
  return {
    row,
    shape: timelineSpan(start, end)?.shape,
    overdue,
    caption: dateLabel(start, end, true),
    title: [rowTitle(row), row.kind === "milestone" && t("page.projectWork.kinds.milestone"), dateLabel(start, end), overdue && t("page.actions.overdue")].filter(Boolean).join(" · "),
  }
}))
const legend = computed(() => ({
  range: timeline.value.some(r => r.shape === "range"),
  due: timeline.value.some(r => r.shape === "due" && r.row.kind !== "milestone"),
  start: timeline.value.some(r => r.shape === "start"),
  milestone: timeline.value.some(r => r.row.kind === "milestone"),
  overdue: timeline.value.some(r => r.overdue),
}))
function selectItem(id: string | null) {
  const row = id && byId.value.get(id)
  selected.value = id
  preview.value = undefined
  edit.value = row
    ? {
        id: row.id,
        start: row.planned_start,
        end: row.planned_end,
        dependencies: [...row.dependency_ids],
        revision: row.revision,
      }
    : undefined
}
function render() {
  cancelGesture()
  if (!chart.value || !tasks.value.length || props.team) {
    bars.clear()
    viewport = undefined
    gantt = undefined
    return
  }
  const copy = tasks.value.map(r => ({ ...r, dependencies: [...r.dependencies] }))
  if (gantt) {
    gantt.refresh(copy)
    decorateBars()
    return
  }
  gantt = new ProjectGantt(chart.value, copy, {
    view_mode: mode.value,
    upper_header_height: 32,
    language: locale.value.startsWith("zh") ? "zh" : "en",
    readonly_dates: true,
    readonly_progress: true,
    move_dependencies: false,
    infinite_padding: false,
    today_button: false,
    view_mode_select: false,
    popup: () => false,
    on_click: () => {},
    on_date_change: () => {},
  })
  decorateBars()
}
function decorateBars() {
  bars.clear()
  if (!chart.value || !gantt)
    return
  const controls = props.canWrite
    ? {
        left: t("page.projectWork.start"),
        right: t("page.projectWork.end"),
        link: t("page.workPlanning.linkSuccessor"),
      }
    : undefined
  for (const group of chart.value.querySelectorAll<SVGGElement>(".bar-wrapper")) {
    const id = group.dataset.id!
    const row = byId.value.get(id)
    if (row)
      bars.set(id, attachBar(group, gantt, row, today.value, controls))
  }
  connectMarkers(chart.value, bars)
  syncBars()
  viewport = timelineViewport(chart.value, gantt, mode.value === "Week", bars.values())
}
function syncBars() {
  for (const [id, view] of bars) {
    const row = byId.value.get(id)
    const p = proposed.value.get(id)
    if (row)
      view.paint(p ? p.start : row.planned_start, p ? p.end : row.planned_end)
  }
}
watch([preview, cascade], syncBars)

let pan: { pointer: number, scroller: HTMLElement, x: number, scroll: number } | undefined
let gesture: {
  id: string
  pointer: number
  x: number
  scroll: number
  scroller: HTMLElement
  side: DragSide
  start: string | null
  end: string | null
  y: number
  moved: boolean
} | undefined
const live = ref<ScheduleDates & { x: number, y: number }>()
const linkFrom = ref<string | null>(null)
function cancelGesture() {
  pan?.scroller.classList.remove("panning")
  pan = undefined
  if (!gesture)
    return
  gesture = undefined
  live.value = undefined
  syncBars()
}
// Some browsers only honor touch-action on the root SVG. Suppress scrolling
// for an active bar drag, leaving the rest of the timeline scrollable.
function touchStart(event: TouchEvent) {
  if (gesture && event.cancelable && event.touches.length === 1)
    event.preventDefault()
}
function openReadOnly(event: MouseEvent) {
  if (!props.canWrite && event.target instanceof Element) {
    const id = event.target.closest<SVGGElement>(".bar-wrapper")?.dataset.id
    if (id)
      emit("open", id)
  }
}
function pointerDown(event: PointerEvent) {
  if (busy.value || !event.isPrimary || event.button !== 0 || !(event.target instanceof Element))
    return
  const group = event.target.closest<SVGGElement>(".bar-wrapper")
  const id = group?.dataset.id
  const scroller = event.target.closest<HTMLElement>(".gantt-container")
  if (!scroller || event.target === scroller)
    return
  if (!id) {
    // Leave touch scrolling and the native scrollbar to the browser.
    if (event.pointerType === "mouse" && scroller.scrollWidth > scroller.clientWidth) {
      event.preventDefault()
      pan = { pointer: event.pointerId, scroller, x: event.clientX, scroll: scroller.scrollLeft }
      scroller.classList.add("panning")
      chart.value?.setPointerCapture(event.pointerId)
    }
    return
  }
  if (!props.canWrite)
    return
  event.preventDefault()
  event.stopPropagation()
  if (event.target.closest(".work-link-dot") && !linkFrom.value && props.canWrite) {
    selectItem(id)
    linkFrom.value = id
    return
  }
  if (linkFrom.value) {
    const source = linkFrom.value
    linkFrom.value = null
    selectItem(id)
    if (edit.value && id !== source && !edit.value.dependencies.includes(source)) {
      edit.value.dependencies.push(source)
      showPreview()
    }
    return
  }
  if (preview.value?.[0]?.id !== id)
    selectItem(id)
  const view = bars.get(id)
  const range = edit.value
  if (!range || (!range.start && !range.end) || !view?.day)
    return
  const rect = view.bar.getBoundingClientRect()
  const edge = Math.min(9, rect.width / 4)
  const grip = event.target.closest<SVGElement>(".work-grip")?.dataset.side
  let side: DragSide = "move"
  if (grip === "left" || grip === "right")
    side = grip
  else if (range.start && range.end && Math.abs(event.clientX - rect.left) < edge)
    side = "left"
  else if (range.start && range.end && Math.abs(event.clientX - rect.right) < edge)
    side = "right"
  gesture = {
    id,
    pointer: event.pointerId,
    x: event.clientX,
    y: event.clientY,
    moved: false,
    scroller,
    scroll: scroller.scrollLeft,
    side,
    start: range.start,
    end: range.end,
  }
  chart.value?.setPointerCapture(event.pointerId)
}
function pointerMove(event: PointerEvent) {
  if (pan?.pointer === event.pointerId) {
    pan.scroller.scrollLeft = pan.scroll + pan.x - event.clientX
    return
  }
  if (!gesture || gesture.pointer !== event.pointerId)
    return
  const { id, x, scroll, scroller, start, end, side } = gesture
  const view = bars.get(id)!
  const dx = event.clientX - x + scroller.scrollLeft - scroll
  if (Math.abs(dx) >= 3 || Math.abs(event.clientY - gesture.y) >= 5)
    gesture.moved = true
  const delta = gesture.moved ? Math.round(dx / view.day) : 0
  const range = dragSchedule(start, end, side, delta)
  view.paint(range.start, range.end)
  const frame = chart.value!.closest(".chart-frame")!.getBoundingClientRect()
  live.value = {
    ...range,
    x: Math.min(frame.width - 105, Math.max(105, event.clientX - frame.left)),
    y: view.bar.getBoundingClientRect().top - frame.top - 38,
  }
}
function pointerEnd(event: PointerEvent) {
  if (pan?.pointer === event.pointerId) {
    cancelGesture()
    return
  }
  if (!gesture || gesture.pointer !== event.pointerId)
    return
  pointerMove(event)
  const { id, start, end, moved, side } = gesture
  const next = live.value!
  gesture = undefined
  live.value = undefined
  if (!moved && side === "move" && !preview.value)
    emit("open", id)
  if (!edit.value || selected.value !== id || (start === next.start && end === next.end))
    return
  const original = byId.value.get(id)
  if (original && next.start === original.planned_start && next.end === original.planned_end
    && edit.value.dependencies.join() === original.dependency_ids.join()) {
    selectItem(id)
    return
  }
  edit.value.start = next.start
  edit.value.end = next.end
  showPreview()
}
function escape(event: KeyboardEvent) {
  if (event.key !== "Escape" || busy.value)
    return
  cancelGesture()
  linkFrom.value = null
  if (preview.value)
    selectItem(selected.value)
}
onMounted(() => window.addEventListener("keydown", escape))
onBeforeUnmount(() => window.removeEventListener("keydown", escape))

watch([chart, tasks, () => props.team], render, { flush: "post" })
watch(mode, (m) => {
  cancelGesture()
  gantt?.change_view_mode(m)
  decorateBars()
})
watch(
  () => props.canWrite,
  () => render(),
)
function navigate(offset: number) {
  cancelGesture()
  anchor.value = offset ? shiftDay(anchor.value, offset) : localDay(new Date())
  calendarWindow.value = [
    new Date(`${shiftDay(anchor.value, -7)}T00:00:00`),
    new Date(`${shiftDay(anchor.value, 28)}T00:00:00`),
  ]
  gantt?.change_view_mode(mode.value)
  decorateBars()
  gantt?.set_scroll_position(anchor.value)
}
const proposal = ref<HTMLElement>()
function showPreview() {
  if (!edit.value)
    return
  try {
    preview.value = scheduleImpact(rows.value, {
      ...edit.value,
      start: edit.value.start || null,
      end: edit.value.end || null,
      dependencies: [...edit.value.dependencies],
    })
    error.value = ""
    cascade.value = false
    void nextTick(() => proposal.value?.scrollIntoView({ block: "nearest" }))
  }
  catch {
    error.value = t("page.workPlanning.invalid")
    preview.value = undefined
  }
}
let lastRequest: { body: string, id: string } | undefined
async function apply() {
  if (!preview.value || busy.value)
    return
  const changes = cascade.value ? preview.value : preview.value.slice(0, 1)
  const body = JSON.stringify(changes)
  if (lastRequest?.body !== body)
    lastRequest = { body, id: crypto.randomUUID() }
  busy.value = true
  try {
    await documentRequest({
      url: endpoint.value,
      method: "PATCH",
      data: { request_id: lastRequest.id, changes },
    })
    selectItem(null)
    await load()
    window.$message?.success(t("page.workPlanning.planSaved"))
    emit("saved")
  }
  catch (e) {
    const msg = templateError(e, t("page.projectWork.failed"))
    await load()
    selectItem(selected.value)
    error.value = msg
  }
  finally {
    busy.value = false
  }
}
const personSearch = ref("")
const focused = computed(() => props.people.find(p => p.id === route.query.focusPerson))
function clearFocus() {
  void router.replace({ path: route.path, query: { ...route.query, focusPerson: undefined } })
}
const groups = computed(() => {
  const buckets = new Map<
    string,
    { key: string, name: string, search: string, owned: ScheduleRow[], participating: ScheduleRow[] }
  >()
  function bucket(key: string) {
    const person = props.people.find(p => p.id === key || p.user_id === key)
    const member = props.members.find(m => m.id === key)
    const canonical = person?.user_id || key
    if (!buckets.has(canonical)) {
      const name
        = person?.display_name
        || person?.name
        || member?.name
        || t(key ? "page.projectWork.formerMember" : "page.workPlanning.noOwner")
      buckets.set(canonical, {
        key: canonical,
        name,
        search: [name, person?.organization, member?.name].join(" ").toLowerCase(),
        owned: [],
        participating: [],
      })
    }
    return buckets.get(canonical)!
  }
  for (const row of visible.value) {
    const owner = bucket(row.assignee_person_id || row.assignee_user_id || "")
    owner.owned.push(row)
    for (const key of [...row.collaborator_ids, ...row.collaborator_person_ids]) {
      const group = bucket(key)
      if (group !== owner && !group.participating.includes(row))
        group.participating.push(row)
    }
  }
  const focus = focused.value?.user_id || focused.value?.id
  return [...buckets.values()].filter(g => (!focus || g.key === focus) && g.search.includes(personSearch.value.trim().toLowerCase()))
})
</script>

<template>
  <section class="min-w-0 border border-gray-200 rounded-xl p-3 space-y-3 sm:p-4" data-testid="work-plan">
    <n-alert v-if="error" type="error">
      {{ error }} <n-button text @click="load">
        {{ t("page.projectWork.reload") }}
      </n-button>
    </n-alert>
    <n-skeleton v-else-if="loading && !rows.length" text :repeat="3" />
    <n-empty v-else-if="!visible.length" class="py-8" :description="t(rows.length ? 'page.projectWork.noMatches' : 'page.projectWork.empty')" />
    <dependency-graph v-else-if="graph" :items="graphItems" :matches="visible.map(row => row.id)" @open="emit('open', $event)" />
    <template v-else-if="team">
      <p class="m-0 text-sm text-gray-500">{{ t("page.workPlanning.teamHelp") }}</p>
      <n-tag v-if="focused" closable type="info" @close="clearFocus">{{ focused.display_name || focused.name }}</n-tag>
      <n-input
        v-else
        v-model:value="personSearch"
        clearable
        :placeholder="t('page.projectWork.findPerson')"
        :aria-label="t('page.projectWork.findPerson')"
      />
      <n-empty v-if="!groups.length" class="py-6" :description="t('page.projectWork.noMatches')" />
      <div v-else class="grid gap-3 sm:grid-cols-2">
        <section v-for="group in groups" :key="group.key" class="min-w-0 border border-gray-200 rounded-lg p-3">
          <h3 class="mb-3 mt-0 flex items-center justify-between gap-2 text-base font-semibold">
            <person-avatar :name="group.name" :src="members.find(m => m.id === group.key)?.avatar_url" :unassigned="!group.key" />
            <span class="flex-1 break-words">{{ group.name }}</span><span class="text-sm text-gray-500">{{ group.owned.length + group.participating.length }}</span>
          </h3>
          <div v-for="kind in ['owned', 'participating'] as const" :key="kind">
            <details v-if="group[kind].length" open>
              <summary class="my-2 cursor-pointer text-sm text-gray-500" :class="{ hidden: !group.key }">
                {{
                  t(kind === "owned" ? "page.workPlanning.responsible" : "page.workPlanning.participating")
                }}
                ({{ group[kind].length }})
              </summary>
              <button
                v-for="row in group[kind]"
                :key="row.id"
                class="schedule-row"
                @click="emit('open', row.id)"
              >
                <span>{{ rowTitle(row) }}</span>
                <action-status :state="row.state" />
              </button>
            </details>
          </div>
        </section>
      </div>
    </template>
    <template v-else>
      <p v-if="!tasks.length" class="m-0 text-sm text-gray-500">
        {{ t("page.projectWork.noPlan") }}
      </p>
      <div v-else class="plan-toolbar">
        <n-button-group size="small">
          <n-button
            v-for="m in ['Day', 'Week', 'Month']"
            :key="m"
            :type="m === mode ? 'primary' : 'default'"
            :aria-pressed="m === mode"
            @click="mode = m"
          >
            {{ t(`page.workPlanning.${m.toLowerCase()}`) }}
          </n-button>
        </n-button-group>
        <div class="plan-nav">
          <n-button size="small" :aria-label="t('page.workPlanning.previous')" :title="t('page.workPlanning.previous')" @click="navigate(-28)">
            <back-icon aria-hidden="true" /><span class="nav-text">{{ t("page.workPlanning.previous") }}</span>
          </n-button>
          <n-button size="small" @click="navigate(0)">
            {{ t("page.workPlanning.today") }}
          </n-button>
          <n-button size="small" :aria-label="t('page.workPlanning.following')" :title="t('page.workPlanning.following')" @click="navigate(28)">
            <span class="nav-text">{{ t("page.workPlanning.following") }}</span><forward-icon aria-hidden="true" />
          </n-button>
        </div>
      </div>
      <p v-if="linkFrom" role="status">
        {{ t("page.workPlanning.chooseSuccessor") }}
        <n-button text @click="linkFrom = null">
          {{ t("common.cancel") }}
        </n-button>
      </p>
      <section v-if="tasks.length" class="timeline" :aria-label="t('page.workPlanning.schedule')">
        <div class="chart-frame">
          <div class="row-index">
            <div class="row-head">
              <strong>{{ t("page.workPlanning.schedule") }}</strong>
              <span>{{ t("page.projectWork.count", { count: tasks.length }) }}</span>
            </div>
            <button
              v-for="entry in timeline"
              :key="entry.row.id"
              class="row-open"
              :class="{ overdue: entry.overdue, selected: selected === entry.row.id }"
              :title="entry.title"
              :aria-label="entry.title"
              @click="emit('open', entry.row.id)"
            >
              <span class="row-title"><span v-if="entry.row.work_number" class="row-number">#{{ entry.row.work_number }}</span>{{ entry.row.title }}</span>
              <span class="row-date">{{ entry.caption }}</span>
            </button>
          </div>
          <div class="plot">
            <div
              ref="chart"
              class="work-gantt min-w-0"
              :class="{ editable: canWrite }"
              @scroll.capture="viewport?.sync()"
              @click="openReadOnly"
              @touchstart="touchStart"
              @pointerdown.capture="pointerDown"
              @pointermove="pointerMove"
              @pointerup="pointerEnd"
              @pointercancel="cancelGesture"
              @lostpointercapture="cancelGesture"
            />
            <output v-if="live" class="drag-range" :style="{ left: `${live.x}px`, top: `${live.y}px` }">
              {{ dateLabel(live.start, live.end) }}
            </output>
          </div>
        </div>
        <div class="legend">
          <span v-if="legend.range"><i class="symbol duration" />{{ t("page.workPlanning.duration") }}</span>
          <span v-if="legend.due"><i class="symbol diamond" />{{ t("page.projectWork.end") }}</span>
          <span v-if="legend.start"><i class="symbol start" />{{ t("page.workPlanning.startOnly") }}</span>
          <span v-if="legend.milestone"><i class="symbol diamond milestone" />{{ t("page.projectWork.kinds.milestone") }}</span>
          <span v-if="legend.overdue"><i class="symbol overdue" />{{ t("page.actions.overdue") }}</span>
        </div>
        <p v-if="canWrite && legend.due" class="point-hint">{{ t("page.workPlanning.pointHelp") }}</p>
        <p v-if="canWrite && legend.start" class="point-hint">{{ t("page.workPlanning.startHelp") }}</p>
        <details v-if="canWrite" class="plan-help">
          <summary><help-icon aria-hidden="true" />{{ t("page.workPlanning.instructions") }}</summary>
          <p>{{ t("page.workPlanning.planHelp") }}</p>
        </details>
      </section>
      <section v-if="preview" ref="proposal" class="proposal" data-testid="schedule-preview" role="status">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <strong class="text-sm text-blue-700">{{ t("page.workPlanning.pendingPlan") }}</strong>
          <div class="flex gap-2">
            <n-button size="small" :disabled="busy" @click="selectItem(selected)">
              {{ t("common.cancel") }}
            </n-button>
            <n-button type="primary" size="small" :loading="busy" @click="apply">
              {{ t("page.workPlanning.applyPlan") }}
            </n-button>
          </div>
        </div>
        <label v-if="preview.length > 1" class="flex items-center gap-2">
          <input v-model="cascade" :disabled="busy" type="checkbox">
          {{ t("page.workPlanning.cascade") }} ({{ preview.length - 1 }})
        </label>
        <ul class="m-0 max-h-48 list-none overflow-auto p-0 space-y-2">
          <li v-for="(p, index) in preview" :key="p.id" :class="{ 'text-gray-500': index && !cascade }">
            <div class="break-words font-medium">{{ byId.get(p.id)?.title }}</div>
            <div class="flex flex-wrap items-center gap-x-2 text-sm">
              <span class="text-gray-500">{{ dateLabel(byId.get(p.id)?.planned_start ?? null, byId.get(p.id)?.planned_end ?? null) }}</span>
              <span>→ {{ dateLabel(p.start, p.end) }}</span>
            </div>
          </li>
        </ul>
      </section>
      <details v-if="unplanned.length" open>
        <summary class="mb-1 cursor-pointer font-medium">
          {{ t("page.projectWork.unplanned", { count: unplanned.length }) }}
        </summary>
        <div class="max-h-60 overflow-auto">
          <button v-for="row in unplanned" :key="row.id" class="schedule-row" :aria-pressed="selected === row.id" @click="selectItem(row.id)">
            <span>{{ rowTitle(row) }}</span>
            <action-status :state="row.state" />
          </button>
        </div>
      </details>
      <label class="block">
        <span class="mb-2 block">{{ t("page.workPlanning.details") }}</span>
        <n-select
          :value="selected"
          clearable
          filterable
          :options="visible.map(r => ({ label: rowTitle(r), value: r.id }))"
          @update:value="selectItem"
        /></label>
      <div v-if="edit && selectedRow" class="border border-blue-200 rounded p-3 space-y-3">
        <header class="flex flex-wrap items-center gap-3">
          <strong>{{ rowTitle(selectedRow) }}</strong>
          <n-button text type="primary" @click="emit('open', selectedRow.id)">
            {{ t("page.workPlanning.open") }} →
          </n-button>
          <n-button v-if="canWrite && !preview" size="small" @click="linkFrom = selectedRow.id">
            {{
              t("page.workPlanning.linkSuccessor")
            }}
          </n-button>
        </header>
        <dependency-status detail :items="parents" />
        <dependency-status detail reverse :items="children" />
        <fieldset :disabled="!canWrite || busy || !!preview" class="date-form">
          <label>{{ t("page.projectWork.start") }} <input v-model="edit.start" type="date"></label>
          <label>{{ t("page.projectWork.end") }} <input v-model="edit.end" type="date"></label>
          <label class="w-full">{{ t("page.projectWork.dependencies")
          }}<n-select
            v-model:value="edit.dependencies"
            multiple
            filterable
            :disabled="!canWrite || busy || !!preview"
            :options="
              rows.filter(r => r.id !== selected).map(r => ({ label: rowTitle(r), value: r.id }))
            "
          /></label>
        </fieldset>
        <n-button v-if="canWrite && !preview" @click="showPreview">
          {{
            t("page.workPlanning.preview")
          }}
        </n-button>
      </div>
    </template>
  </section>
</template>

<style scoped>
.plan-toolbar, .plan-nav, .legend, .legend span, .plan-help summary {
  display: flex;
  align-items: center;
}
.plan-toolbar { justify-content: space-between; flex-wrap: wrap; gap: 8px; }
.plan-nav { gap: 6px; }
.nav-text { margin: 0 4px; }
.chart-frame {
  display: grid;
  grid-template-columns: clamp(146px, 34%, 256px) minmax(0, 1fr);
  position: relative;
  overflow: hidden;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
}
.plot { min-width: 0; }
.row-index { min-width: 0; border-right: 1px solid #dce4ef; }
.row-open, .row-head {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 14px;
  border-bottom: 1px solid #e9eef5;
}
.row-head { height: 72px; background: #f7f9fc; color: #233d62; }
.row-head span { font-size: 12px; color: #566987; }
.row-open {
  height: 48px;
  flex-direction: column;
  align-items: stretch;
  justify-content: center;
  gap: 2px;
  text-align: left;
  font-size: 13px;
  color: #203756;
  line-height: 18px;
}
.row-open:hover, .row-open.selected, .row-open:focus-visible { background: #f0f6ff; color: #145ccc; }
.row-title, .row-date { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.row-title { font-weight: 500; }
.row-number { margin-right: 6px; color: #687c98; }
.row-date { font-size: 12px; line-height: 16px; color: #61728a; font-variant-numeric: tabular-nums; }
.overdue .row-date { color: #bc3434; }
.legend, .plan-help { font-size: 13px; color: #52647c; }
.legend { flex-wrap: wrap; gap: 6px 20px; margin: 12px 2px 0; }
.legend span { gap: 7px; }
.symbol { display: inline-block; width: 10px; height: 10px; background: #2970d5; }
.symbol.duration { width: 22px; height: 9px; border-radius: 3px; background: #cee3ff; border: 1px solid #87b4ec; }
.symbol.diamond { transform: rotate(45deg); border-radius: 2px; }
.symbol.milestone { background: #8054cf; }
.symbol.start { background: white; border: 2px solid #2970d5; border-radius: 50%; }
.symbol.overdue { border-radius: 50%; background: #ce3838; }
.plan-help, .point-hint { margin: 8px 0 0; }
.point-hint { font-size: 13px; line-height: 1.6; color: #52647c; }
.plan-help summary { width: fit-content; gap: 5px; cursor: pointer; color: #3264a8; }
.plan-help summary::-webkit-details-marker { display: none; }
.plan-help p { margin: 4px 0 0; line-height: 1.6; }
@media (max-width: 680px) {
  .row-open, .row-head { padding: 0 5px; }
  .row-title { font-size: 12px; }
  .row-number { margin-right: 3px; }
  .nav-text { display: none; }
  .plan-nav { gap: 4px; }
  .plan-toolbar :deep(.n-button) { padding-inline: 9px; min-height: 34px; }
  .chart-frame { grid-template-columns: min(46%, 175px) minmax(0, 1fr); }
  .legend { gap: 6px 14px; font-size: 12px; }
}
.drag-range {
  position: absolute;
  z-index: 2;
  transform: translateX(-50%);
  padding: 6px 10px;
  border-radius: 6px;
  background: #173764;
  color: white;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  pointer-events: none;
  white-space: nowrap;
}
.proposal {
  display: grid;
  gap: 10px;
  padding: 12px;
  border: 1px solid #bad4ff;
  border-radius: 10px;
  background: #f5f9ff;
}
.date-form {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 180px), 1fr));
  gap: 14px;
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}
.date-form label { display: grid; gap: 6px; min-width: 0; }
.date-form label:last-child { grid-column: 1 / -1; }
.date-form input {
  min-width: 0;
  border: 1px solid #dce2ea;
  border-radius: 6px;
  padding: 8px;
}
.schedule-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
  padding: 10px 6px;
  border-top: 1px solid #eef2f7;
  overflow-wrap: anywhere;
  text-align: left;
}
.schedule-row .action-status { flex: none; }
.schedule-row:hover, .schedule-row[aria-pressed="true"] { background: #f3f8ff; color: #125ace; }
</style>

<style>
@import "../../../node_modules/frappe-gantt/dist/frappe-gantt.css";
.work-gantt .gantt-container {
  --g-bar-color: #cee3ff;
  --g-bar-border: #397bd3;
  --g-arrow-color: #527697;
  --g-today-highlight: #2464c0;
  --g-text-dark: #233d62;
  --g-header-background: #f7f9fc;
  /* Let the SVG size the scrollport. The library's fixed height excludes
     the horizontal scrollbar on systems with non-overlay scrollbars. */
  height: auto !important;
  overflow-x: auto;
  overflow-y: hidden;
  scrollbar-color: #b5c4d8 #f3f6fa;
  scrollbar-width: thin;
  user-select: none;
  cursor: grab;
}
.work-gantt svg.gantt { position: relative; display: block; max-width: none; }
.work-gantt .gantt-container .grid-header { position: absolute; }
.work-gantt .extras, .work-gantt .side-header, .work-gantt .date-range-highlight { display: none !important; }
.work-gantt .bar-label { display: none; }
.work-gantt .arrow path { stroke: #5a7fa9; stroke-width: 1.5; stroke-linejoin: round; stroke-linecap: round; }
.work-gantt .lower-text { font-variant-numeric: tabular-nums; white-space: nowrap; }
.work-gantt .gantt-container .current-date-highlight { background: #e1edff; color: #1555ab; font-weight: 600; }
.work-gantt .gantt-container .current-highlight { opacity: .65; }
.work-gantt .gantt-container .upper-text { font-size: 13px; }
@media (hover: hover) {
  .work-gantt:not(:hover) .work-link-dot { visibility: hidden; }
}
.work-gantt .bar-wrapper { --point: #2970d5; }
.work-gantt .bar-wrapper.is-milestone { --point: #8054cf; --g-bar-color: #e6ddff; }
.work-gantt .bar-wrapper.is-overdue { --point: #ce3838; --g-bar-color: #ffdddd; --g-bar-border: #ce3838; }
.work-gantt .bar-wrapper[data-shape="due"] .bar-group,
.work-gantt .bar-wrapper[data-shape="start"] .bar-group { visibility: hidden; pointer-events: none; }
.work-gantt .work-point {
  fill: var(--point);
  stroke: transparent;
  stroke-width: 12;
  stroke-linejoin: round;
  pointer-events: all;
}
.work-gantt [data-shape="start"]:not(.is-milestone) .work-point { fill: white; stroke: var(--point); stroke-width: 3; }
.work-gantt .open-line { stroke: var(--point); stroke-width: 2; stroke-dasharray: 4 3; }
.work-gantt .bar-wrapper.is-pending .work-point { stroke: #276bdd33; stroke-width: 6; }
.work-gantt .bar-wrapper:not([data-shape="range"]) .work-grip { fill: var(--point); opacity: .62; }
.work-gantt .grid-background, .work-gantt .current-highlight, .work-gantt .current-ball-highlight { pointer-events: none; }
.work-gantt .gantt-container.panning { cursor: grabbing; }
.work-gantt.editable .bar-wrapper { touch-action: none; cursor: grab; }
.work-gantt.editable .bar-wrapper:active { cursor: grabbing; }
.work-gantt .bar-wrapper.is-pending .bar { fill: #abcfff; stroke-width: 1.5; }
.work-gantt .work-grip {
  fill: #4b79b9;
  stroke: transparent;
  stroke-width: 12px;
  pointer-events: all;
  cursor: ew-resize;
}
.work-gantt .work-grip:hover { fill: #125ace; }
.work-gantt .work-link-dot {
  fill: white;
  stroke: #417fda;
  stroke-width: 2px;
  cursor: crosshair;
}
.work-gantt .work-link-dot:hover { fill: #417fda; }
</style>
