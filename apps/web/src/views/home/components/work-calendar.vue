<script setup lang="ts">
import type { Calendar } from "@event-calendar/vue"
import { loadCalendar, loadWorkProjects, type PersonalEvent } from "@/service/api/my-work"
import { useOrganizationModules } from "@/store/modules/organizationModules"
import { localDocumentDate } from "@/utils/documentBrowse"
import { needsConfirmation } from "@/views/meetings/booking/recording"
import { monday } from "@/views/project-work/action-plan"
import { DayGrid, EventCalendar, Interaction, TimeGrid } from "@event-calendar/vue"
import { useMediaQuery, useNow } from "@vueuse/core"
import LeftIcon from "~icons/tabler/chevron-left"
import RightIcon from "~icons/tabler/chevron-right"
import PlusIcon from "~icons/tabler/plus"
import dayjs from "dayjs"
import { useI18n } from "vue-i18n"
import PersonalEventEditor from "./personal-event-editor.vue"
import "@event-calendar/vue/index.css"

const { t, locale } = useI18n()
const route = useRoute()
const router = useRouter()
const features = useOrganizationModules()
const now = useNow({ interval: 30000 })
const compact = useMediaQuery("(max-width: 379px)")
const small = useMediaQuery("(max-width: 850px)")
const plugins = [TimeGrid, DayGrid, Interaction]
const modes = ["day", "week", "month"] as const
type Mode = typeof modes[number]
const colors = { meeting: "#1560bd", task: "#a5500e", research: "#087b60", personal: "#566582" }
type Kind = keyof typeof colors
interface Entry {
  id: string
  kind: Kind
  title: string
  source: string
  start: string
  end?: string
  allDay: boolean
  confirmation_due_at?: string | null
  completed?: boolean
  due?: string
  href?: string
  personal?: PersonalEvent
}
const projectIds = computed(() => typeof route.query.project === "string" && route.query.project ? route.query.project.split(",") : [])
const kinds = computed(() => (Object.keys(colors) as Kind[]).filter((k) => {
  if (k === "meeting")
    return features.enabled("meetings")
  if (k === "research")
    return features.enabled("automation")
  if (k === "personal")
    return !projectIds.value.length
  return true
}))
const hidden = ref<Kind[]>([])
const pattern = "YYYY-MM-DD"
const mode = computed<Mode>(() => modes.find(m => m === route.query.mode) ?? "week")
const day = computed(() => {
  const value = String(route.query.date ?? "")
  return /^\d{4}-\d\d-\d\d$/.test(value) && dayjs(value).format(pattern) === value ? value : localDocumentDate()
})
const first = computed(() => mode.value === "day" ? day.value : monday(mode.value === "week" ? day.value : `${day.value.slice(0, 8)}01`))
const length = computed(() => ({ day: 1, week: 7, month: 42 })[mode.value])
const last = computed(() => dayjs(first.value).add(length.value - 1, "day").format(pattern))
function formatDate(value: string, options: Intl.DateTimeFormatOptions) {
  return dayjs(value).toDate().toLocaleDateString(locale.value, options)
}
const caption = computed(() => {
  if (mode.value === "month")
    return formatDate(day.value, { year: "numeric", month: "long" })
  if (mode.value === "day")
    return formatDate(day.value, { year: "numeric", month: "short", day: "numeric", weekday: "short" })
  return new Intl.DateTimeFormat(locale.value, { year: !small.value || first.value.slice(0, 4) !== last.value.slice(0, 4) ? "numeric" : undefined, month: "short", day: "numeric" })
    .formatRange(dayjs(first.value).toDate(), dayjs(last.value).toDate())
})
function navigate(date = day.value, next = mode.value, projects = projectIds.value) {
  if (date)
    void router.replace({ name: "my-work", query: { view: "calendar", date, mode: next, project: projects.join(",") || undefined } })
}
function move(n: number) {
  navigate(dayjs(day.value).add(n, mode.value).format(pattern))
}
const projects = ref<{ id: string, name: string }[]>([])
const items = shallowRef<Entry[]>([])
const loading = ref(false)
const failed = ref(false)
const retry = ref(0)
const editor = ref<{ date: string, event?: PersonalEvent, allDay?: boolean }>()
const projectError = ref(false)
watch([() => features.catalog?.revision, retry], async (_, __, cleanup) => {
  let current = true
  cleanup(() => {
    current = false
  })
  try {
    const result = await loadWorkProjects("mine")
    if (current) {
      projects.value = result.projects
      projectError.value = false
    }
  }
  catch {
    if (current)
      projectError.value = true
  }
}, { immediate: true })
const projectKey = computed(() => projectIds.value.join(","))
watch([first, last, projectKey, retry, () => features.catalog?.revision], async (_, __, cleanup) => {
  const controller = new AbortController()
  cleanup(() => controller.abort())
  loading.value = true
  failed.value = false
  items.value = []
  try {
    const rows = new Map<string, Entry>()
    let page = 1
    while (true) {
      const data = await loadCalendar(first.value, last.value, projectIds.value, page++, controller.signal)
      if (controller.signal.aborted)
        return
      for (const m of data.meetings) {
        const allDay = m.time_precision === "date"
        const start = allDay ? m.day : m.at
        if (start) {
          rows.set(`m${m.id}`, {
            id: `m${m.id}`,
            title: m.title,
            source: m.project,
            kind: "meeting",
            href: m.href,
            confirmation_due_at: m.status === "planned" ? m.confirmation_due_at : null,
            start,
            allDay,
            end: !allDay && m.ends_at && Date.parse(m.ends_at) > Date.parse(start) ? m.ends_at : undefined,
          })
        }
      }
      for (const task of data.todos) {
        const start = task.due_at || task.starts_on || task.due
        if (!start)
          continue
        const kind = ["research", "manual", "approval"].includes(task.kind) ? "research" : "task"
        rows.set(task.kind + task.id, {
          id: task.kind + task.id,
          kind,
          title: task.title,
          source: [task.project, task.kind === "followup" ? t("workCalendar.restricted") : ""].filter(Boolean).join(" · "),
          completed: task.status === "done" || task.status === "completed",
          due: task.due ?? undefined,
          start,
          allDay: !task.due_at,
          href: task.href,
          end: !task.due_at && task.starts_on && task.due ? dayjs(task.due).add(1, "day").format(pattern) : undefined,
        })
      }
      for (const e of data.personal) {
        rows.set(`p${e.id}`, {
          id: `p${e.id}`,
          kind: "personal",
          title: e.title,
          source: t("workCalendar.private"),
          personal: e,
          start: e.all_day ? e.starts_at.slice(0, 10) : e.starts_at,
          end: e.all_day ? e.ends_at.slice(0, 10) : e.ends_at,
          allDay: e.all_day,
        })
      }
      if (!data.has_more)
        break
    }
    items.value = [...rows.values()].sort((a, b) => dayjs(a.start).valueOf() - dayjs(b.start).valueOf())
  }
  catch {
    if (!controller.signal.aborted)
      failed.value = true
  }
  finally {
    if (!controller.signal.aborted)
      loading.value = false
  }
}, { immediate: true })
const visible = computed(() => items.value.filter(row => !hidden.value.includes(row.kind) && kinds.value.includes(row.kind)))
function toggle(kind: Kind) {
  hidden.value = hidden.value.includes(kind) ? hidden.value.filter(k => k !== kind) : [...hidden.value, kind]
}
function backfill(row: Entry) {
  return !!row.confirmation_due_at && needsConfirmation({ status: "planned", at: row.start, confirmation_due_at: row.confirmation_due_at }, now.value.getTime())
}
function eventTitle(row: Entry) {
  return backfill(row) ? `${t("page.meetingPlan.backfill")} · ${row.title}` : row.title
}
function open(row?: Entry) {
  if (row?.personal)
    editor.value = { date: row.start, event: row.personal }
  else if (row?.href)
    void router.push(backfill(row) ? `${row.href}&tab=record` : row.href)
}
function saved(date?: string) {
  editor.value = undefined
  if (date) {
    hidden.value = hidden.value.filter(k => k !== "personal")
    navigate(date, mode.value, [])
  }
  retry.value++
}
const clock = (value: string) => dayjs(value).format("HH:mm")
function timing(row: Entry, onDay?: string) {
  if (row.allDay) {
    if (row.completed)
      return t("workCalendar.completed")
    if (row.kind === "task")
      return row.due === (onDay || row.start) ? t("workCalendar.due") : t("workCalendar.scheduled")
    return t(row.kind === "meeting" ? "page.home.desk.allDay" : "workCalendar.allDay")
  }
  if (!row.end)
    return clock(row.start)
  const endDate = dayjs(row.end).isSame(row.start, "day") ? "" : `${formatDate(row.end, { month: "numeric", day: "numeric" })} `
  return `${clock(row.start)} – ${endDate}${clock(row.end)}`
}
const options = computed<Calendar.Options>(() => ({
  view: ({ day: "timeGridDay", week: "timeGridWeek", month: "dayGridMonth" })[mode.value],
  date: `${day.value}T12:00:00`,
  firstDay: 1,
  locale: locale.value,
  nowIndicator: true,
  dayMaxEvents: true,
  // Point-in-time deadlines use a short hit area, not an invented end time.
  displayEventEnd: false,
  headerToolbar: { start: "", center: "", end: "" },
  height: "clamp(32rem, 68vh, 64rem)",
  scrollTime: "08:00",
  editable: false,
  eventStartEditable: false,
  eventDurationEditable: false,
  allDayContent: t("workCalendar.allDay"),
  moreLinkContent: ({ num }) => `+${num}`,
  slotLabelFormat: { hour: "2-digit", minute: "2-digit", hourCycle: "h23" },
  eventTimeFormat: { hour: "2-digit", minute: "2-digit", hourCycle: "h23" },
  events: visible.value.map(row => ({
    id: row.id,
    start: row.start,
    end: row.end ?? (row.allDay ? dayjs(row.start).add(1, "day").format(pattern) : dayjs(row.start).add(30, "minute").toDate()),
    allDay: row.allDay,
    title: eventTitle(row),
    classNames: [row.completed ? "is-completed" : "", !row.allDay && (!row.end || dayjs(row.end).diff(row.start, "minute") < 55) ? "short-event" : ""].filter(Boolean),
    backgroundColor: colors[row.kind],
    textColor: "#fff",
  })),
  dateClick: ({ date, allDay }) => {
    if (mode.value === "month")
      navigate(localDocumentDate(date), "day")
    else
      editor.value = { date: dayjs(date).format("YYYY-MM-DDTHH:mm"), allDay }
  },
  eventClick: ({ event }) => open(visible.value.find(row => row.id === event.id)),
  eventDidMount: ({ el, event }) => {
    const row = visible.value.find(r => r.id === event.id)
    if (!row)
      return
    el.tabIndex = 0
    el.setAttribute("role", "button")
    el.title = [eventTitle(row), row.source, timing(row)].filter(Boolean).join(" · ")
    el.setAttribute("aria-label", el.title)
    el.onkeydown = (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault()
        open(row)
      }
    }
  },
}))
const days = computed(() => Array.from({ length: length.value }, (_, i) => {
  const date = dayjs(first.value).add(i, "day")
  const key = date.format(pattern)
  return {
    key,
    label: formatDate(key, { weekday: "short" }),
    number: date.date(),
    rows: visible.value.filter(row => dayjs(row.start).isBefore(date.add(1, "day")) && (row.end ? dayjs(row.end).isAfter(date) : dayjs(row.start).isSame(date, "day"))),
  }
}))
const groups = computed(() => days.value.filter(d => d.rows.length && (mode.value !== "month" || d.key === day.value)))
</script>

<template>
  <section class="calendar" data-testid="work-calendar" :aria-label="t('workCenter.calendar')">
    <header>
      <div class="controls">
        <n-button quaternary circle :aria-label="t('workCalendar.previous')" @click="move(-1)">
          <left-icon />
        </n-button>
        <label class="caption">{{ caption }}<input :aria-label="t('workCalendar.pick')" type="date" :value="day" @change="navigate(($event.target as HTMLInputElement).value)"></label>
        <n-button quaternary circle :aria-label="t('workCalendar.next')" @click="move(1)">
          <right-icon />
        </n-button>
        <n-button size="small" @click="navigate(localDocumentDate())">
          {{ t("workCalendar.today") }}
        </n-button>
      </div>
      <div class="tools">
        <n-radio-group :value="mode" size="small" @update:value="navigate(day, $event as Mode)">
          <n-radio-button v-for="m in modes" :key="m" :value="m" :data-testid="`calendar-${m}`">
            {{ t(`workCalendar.${m}`) }}
          </n-radio-button>
        </n-radio-group>
        <n-button type="primary" :aria-label="t('workCalendar.create')" data-testid="calendar-create" @click="editor = { date: `${day}T09:00` }">
          <template #icon>
            <plus-icon />
          </template>{{ t(compact ? "common.new" : "workCalendar.create") }}
        </n-button>
      </div>
    </header>
    <div class="filters">
      <n-select
        class="projects" multiple clearable filterable :aria-label="t('workCalendar.projects')" :placeholder="t('workCalendar.projects')" :max-tag-count="1"
        :value="projectIds" :options="projects" value-field="id" label-field="name" @update:value="navigate(day, mode, $event || [])"
      />
      <div class="legend">
        <button v-for="k in kinds" :key="k" type="button" :aria-pressed="!hidden.includes(k)" @click="toggle(k)">
          <i :style="{ backgroundColor: colors[k] }" />{{ t(`workCalendar.${k}`) }}
        </button>
      </div>
    </div>
    <n-alert v-if="projectError && !failed" type="warning">
      {{ t("workCalendar.projectsFailed") }} <n-button text @click="retry++">
        {{ t("common.retry") }}
      </n-button>
    </n-alert>
    <n-alert v-if="failed" type="warning">
      {{ t("workCalendar.failed") }} <n-button text @click="retry++">
        {{ t("common.retry") }}
      </n-button>
    </n-alert>
    <n-spin v-else :show="loading">
      <event-calendar v-if="!small" :key="mode + locale + first" :plugins="plugins" :options="options" />
      <template v-else>
        <div v-if="mode !== 'day'" class="days">
          <span v-for="d in days.slice(0, 7)" :key="d.key">{{ d.label }}</span>
          <button v-for="d in days" :key="d.key" type="button" :aria-label="d.key" :aria-pressed="day === d.key" :class="{ muted: mode === 'month' && d.key.slice(0, 7) !== day.slice(0, 7), today: d.key === localDocumentDate() }" @click="navigate(d.key, mode === 'week' ? 'day' : mode)">
            {{ d.number }}<span><i v-for="k in new Set(d.rows.map(r => r.kind))" :key="k" :style="{ backgroundColor: colors[k] }" /></span>
          </button>
        </div>
        <div v-for="group in groups" :key="group.key" class="group">
          <strong>{{ formatDate(group.key, { month: 'short', day: 'numeric', weekday: 'short' }) }}</strong>
          <button v-for="row in group.rows" :key="row.id" type="button" @click="open(row)">
            <i :style="{ backgroundColor: colors[row.kind] }" />
            <span>{{ eventTitle(row) }}<small>{{ [t(`workCalendar.${row.kind}`), row.source].filter(Boolean).join(' · ') }}</small></span>
            <time>{{ timing(row, group.key) }}</time>
          </button>
        </div>
        <n-empty v-if="!groups.length && !loading" class="mt-8" :description="t('workCalendar.empty')" />
      </template>
    </n-spin>
    <personal-event-editor v-if="editor" v-bind="editor" @close="editor = undefined; retry++" @saved="saved" />
  </section>
</template>

<style scoped>
.calendar { display:grid; grid-template-columns:minmax(0,1fr); gap:1rem; color:var(--aira-text-primary); }
header,.filters,.controls,.tools,.legend,.legend button,.group button { display:flex; align-items:center; gap:.75rem; flex-wrap:wrap; }
header,.filters,.tools { justify-content:space-between; }
.controls { gap:.3rem; }
.controls .caption { flex:1; text-align:center; }
.caption { position:relative; font-weight:600; font-size:1.07rem; }
.caption:focus-within { outline:2px solid #1677ff; }
.caption input { position:absolute; inset:0; width:100%; height:100%; opacity:0; cursor:pointer; }
.caption input::-webkit-calendar-picker-indicator { position:absolute; inset:0; width:100%; height:100%; cursor:pointer; }
.projects { width:min(18rem,100%); }
.legend { gap:.25rem; }
.legend button { gap:.4rem; border-radius:6px; min-height:32px; padding:0 .55rem; }
.legend button:hover { background:#f0f5fb; }
.legend [aria-pressed=false] { color:#77859c; text-decoration:line-through; }
.legend [aria-pressed=false] i { opacity:.3; }
i { display:inline-block; height:.6rem; width:.6rem; border-radius:50%; }
:deep(.ec) { --ec-border-color:#e2e8f1; --ec-today-bg-color:#eff6ff; font-size:.86rem; }
:deep(.ec-event) { cursor:pointer; padding:.15rem .3rem; border-radius:5px; }
:deep(.ec-time-grid .short-event .ec-event-body) { flex-direction:row; align-items:baseline; gap:.25rem; container-type:inline-size; }
:deep(.ec-time-grid .short-event .ec-event-title) { position:static; white-space:nowrap; text-overflow:ellipsis; }
:deep(.ec-event.is-completed .ec-event-title)::before { content:"✓ "; }
@container (max-width: 4.5rem) {
  :deep(.ec-time-grid .short-event .ec-event-time) { display:none; }
}
:deep(.ec-day-head), :deep(.ec-header) { color:#4b607c; }
:deep(.ec-event:focus-visible) { outline:2px solid #142948; }
.days { display:grid; grid-template-columns:repeat(7,minmax(0,1fr)); text-align:center; }
.days > span,.muted,small,time { color:var(--aira-text-secondary); }
.days button { display:grid; place-content:center; height:44px; border-radius:9px; }
.days button span { height:6px; display:flex; justify-content:center; gap:2px; }
.days i { height:5px; width:5px; }
.days [aria-pressed=true] { background:#e5efff; color:#085cce; font-weight:600; }
.days .today { box-shadow:inset 0 0 0 1px #4793ff; }
.group { margin-top:1rem; }
.group button { width:100%; text-align:start; flex-wrap:nowrap; padding:.85rem 0; border-bottom:1px solid #e4eaf2; }
.group span { flex:1; min-width:0; overflow-wrap:anywhere; }
.group small { display:block; }
.group time { max-width:42%; text-align:end; }
@media (max-width:850px) {
  .calendar { gap:.75rem; }
  .tools,.controls,.legend,.projects { width:100%; }
  .controls,.legend { justify-content:space-between; }
  .caption { font-size:.94rem; }
  .legend button { padding:.2rem; font-size:.82rem; min-height:38px; }
}
@media (max-width:379px) {
  .tools { gap:.3rem; }
  .tools :deep(.n-radio-button) { padding-inline:.45rem; min-height:36px; }
  .legend { display:grid; grid-template-columns:1fr 1fr; }
}
</style>
