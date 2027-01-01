<script setup lang="ts">
import type { PinnedItem, PinnedResourceType } from "@/service/api/pinned-items"
import { useAccountName } from "@/composables/useAccountName"
import { useWorkspaceAira } from "@/composables/useWorkspaceAira"
import { workspaceShortcutsKey } from "@/composables/useWorkspaceShortcuts"
import { type AgendaEntry, type HomeFocus, loadHomeWork, type TodoEntry } from "@/service/api/my-work"
import { homeDocuments } from "@/service/api/research-documents"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"
import { useOrganizationModules } from "@/store/modules/organizationModules"
import { localDocumentDate } from "@/utils/documentBrowse"
import CreateProjectModal from "@/views/projects/modules/create-project-modal.vue"
import { useEventListener, useNow } from "@vueuse/core"
import ArrowIcon from "~icons/tabler/arrow-up-right"
import CalendarIcon from "~icons/tabler/calendar-event"
import ReviewIcon from "~icons/tabler/clipboard-check"
import ClockIcon from "~icons/tabler/clock"
import NoteIcon from "~icons/tabler/file-pencil"
import SparklesIcon from "~icons/tabler/sparkles"
import { useI18n } from "vue-i18n"
import ContinueWork from "./continue-work.vue"
import GettingStartedCard from "./getting-started-card.vue"
import ProjectWorkspaces from "./project-workspaces.vue"

defineProps<{ pins: PinnedItem[], pinningKeys: Set<string> }>()
const emit = defineEmits<{ togglePin: [payload: { resourceType: PinnedResourceType, resourceId: string }] }>()
const features = useOrganizationModules()
const { open: openAira, toggle: toggleAira, expanded: airaExpanded } = useWorkspaceAira()!
const shortcuts = inject(workspaceShortcutsKey)!
const { overview, overviewError, draftsLoading, workLoading, projects, historyLoading, historyError, workError, draftError, drafts, work, pinned } = shortcuts
const auth = useAuthStore()
const instance = useInstanceStore()
const { t, locale } = useI18n()
const clock = useNow({ interval: 30000 })
const today = computed(() => localDocumentDate(clock.value))
const { accountName: name } = useAccountName()
const ai = computed(() => instance.aiEnabled && !!auth.userInfo.id)
const date = computed(() => clock.value.toLocaleDateString(locale.value, { month: "long", day: "numeric", weekday: "long" }))
const filters = ["all", "today", "review", "overdue"] as const
const focus = ref<HomeFocus>("all")
const retry = ref(0)
const filtering = ref(false)
const docLoading = ref(true)
const loading = computed(() => !overviewError.value && (!overview.value || filtering.value))
const failed = ref(false)
const docError = ref(false)
const docs = shallowRef<Awaited<ReturnType<typeof homeDocuments>>["items"]>([])
type HomeData = Awaited<ReturnType<typeof loadHomeWork>>
const filtered = shallowRef<HomeData>()
const active = computed(() => focus.value === "all" ? overview.value : filtered.value)
const meetings = computed(() => (features.enabled("meetings") ? overview.value?.meetings ?? [] : []).filter(item =>
  item.time_precision === "date" ? item.day && item.day >= today.value : item.at && Date.parse(item.at) >= clock.value.getTime(),
))
const scheduleToday = computed<AgendaEntry[]>(() => {
  const personal = (overview.value?.personal ?? []).map((event): AgendaEntry => ({
    id: event.id,
    title: event.title,
    at: event.starts_at,
    day: today.value,
    project: t("workCalendar.personal"),
    status: "planned",
    time_precision: event.all_day ? "date" : "datetime",
    open_count: 0,
    href: "/my-work?view=calendar&mode=day",
  }))
  return [...meetings.value.filter(item => item.day === today.value), ...personal]
    .sort((a, b) => a.time_precision.localeCompare(b.time_precision) || (a.at ?? "").localeCompare(b.at ?? ""))
})
const agenda = computed(() => scheduleToday.value.length ? scheduleToday.value.slice(0, 4) : meetings.value.slice(0, 2))
const imminent = computed(() => meetings.value.find((item) => {
  if (item.time_precision !== "datetime" || !item.at)
    return false
  const remaining = Date.parse(item.at) - clock.value.getTime()
  return remaining >= 0 && remaining <= 15 * 60000
}))
const nextMeeting = computed(() => meetings.value.find(item => item.at && Date.parse(item.at) >= clock.value.getTime()))
function isReview(item: TodoEntry) {
  return item.kind === "approval" || item.status === "review_required" || item.status === "in_review"
}
const urgent = computed(() => overview.value?.todos.find(item => isReview(item) && item.due && item.due <= today.value))
const quiet = computed(() => overview.value?.total === 0 && !agenda.value.length)
const ready = ref(false)
watchEffect(() => {
  if (!loading.value && !docLoading.value && !draftsLoading.value && !workLoading.value && !historyLoading.value)
    ready.value = true
})
const first = computed(() => Boolean(ready.value && overview.value && !historyError.value && !workError.value && !draftError.value && !docError.value
  && !projects.value.some(p => p.lastUsed) && !pinned.value.length && !docs.value.length && !drafts.value.length && !work.value.length && !overview.value.total && !agenda.value.length))
const greeting = computed(() => {
  const h = clock.value.getHours()
  return t(`page.home.desk.${first.value ? "welcome" : h < 12 ? "morning" : h < 18 ? "afternoon" : "evening"}`, { name: name.value })
})
const todosPath = computed(() => ({ name: "my-work" as const, query: { view: "todos", scope: "mine", period: "all", focus: focus.value === "all" ? undefined : focus.value } }))
const calendarPath = "/my-work?view=calendar"
function timeText(item: AgendaEntry) {
  if (item.time_precision === "date" && item.href.startsWith("/my-work?view=calendar"))
    return t("workCalendar.allDay")
  const day = item.day === today.value ? "" : item.day?.slice(5) || ""
  const time = item.time_precision === "datetime" && item.at ? new Date(item.at).toLocaleTimeString(locale.value, { hour: "2-digit", minute: "2-digit", hour12: false }) : ""
  return [day, time].filter(Boolean).join(" ") || t("page.home.desk.allDay")
}
function taskStatus(item: TodoEntry) {
  if (item.kind === "approval")
    return t("page.research.approvalRequired")
  const group = item.kind === "manual" ? "research.workItemStatus" : item.kind === "research" ? "research.taskStatus" : "projectWork.states"
  return t(`page.${group}.${item.status}`)
}
function draftPlan(event: MouseEvent, meeting?: AgendaEntry) {
  const lines = meeting
    ? [t("page.home.desk.briefPrompt"), meeting.project, meeting.title, meeting.day, timeText(meeting)]
    : [
        t("page.home.desk.planPrompt"),
        today.value,
        ...(overview.value?.todos || []).map(row => [row.project, row.title, taskStatus(row), row.due].filter(Boolean).join(" · ")),
        ...agenda.value.filter(row => meetings.value.includes(row)).map(row => [row.day, timeText(row), row.title].join(" · ")),
      ]
  openAira(event.currentTarget as HTMLElement, lines.filter(Boolean).join("\n"))
}
function reload() {
  retry.value++
  shortcuts.refresh()
}
watch(() => auth.userInfo.id, () => {
  ready.value = false
  docs.value = []
  focus.value = "all"
}, { flush: "sync" })
watch([() => auth.userInfo.id, today, retry], async ([id], _, cleanup) => {
  let current = true
  cleanup(() => {
    current = false
  })
  if (!id)
    return
  docLoading.value = true
  docError.value = false
  try {
    const response = await homeDocuments()
    if (current)
      docs.value = response.items
  }
  catch {
    if (current)
      docError.value = true
  }
  finally {
    if (current)
      docLoading.value = false
  }
}, { immediate: true })
watch(today, () => {
  void shortcuts.loadOverview()
})
watch([overview, focus], async ([all, filter], _, cleanup) => {
  const run = new AbortController()
  cleanup(() => run.abort())
  failed.value = false
  filtering.value = false
  filtered.value = undefined
  if (!all || !all.total) {
    focus.value = "all"
    return
  }
  if (filter === "all")
    return
  filtering.value = true
  try {
    const data = await loadHomeWork(filter, run.signal)
    if (!run.signal.aborted)
      filtered.value = data
  }
  catch {
    if (!run.signal.aborted)
      failed.value = true
  }
  finally {
    if (!run.signal.aborted)
      filtering.value = false
  }
})
useEventListener(window, "focus", () => {
  retry.value++
})
</script>

<template>
  <section class="desk" data-testid="task-workbench">
    <header class="line">
      <div class="min-w-0">
        <h1 class="aira-type-page-title m-0">
          {{ greeting }}
        </h1>
        <div class="aira-type-meta mt-1">
          {{ date }}
        </div>
      </div>
      <button
        v-if="ai" type="button" class="ask-aira" data-testid="home-aira"
        :aria-expanded="airaExpanded" @click="toggleAira($event.currentTarget as HTMLElement)"
      >
        <sparkles-icon aria-hidden="true" />
        {{ t('page.home.workspace.askAira') }}
      </button>
    </header>

    <router-link v-if="imminent || urgent" class="reminder" data-testid="home-reminder" :to="(imminent || urgent)!.href">
      <clock-icon aria-hidden="true" />
      <strong v-if="imminent">{{ t("page.home.desk.starting") }} · {{ timeText(imminent) }}</strong>
      <strong v-else>{{ t(urgent?.due === today ? 'page.home.desk.reviewDue' : 'page.home.desk.overdue') }}</strong>
      <span class="truncate">{{ (imminent || urgent)!.title }}</span><arrow-icon class="ml-auto" aria-hidden="true" />
    </router-link>
    <n-alert v-if="docError || workError || draftError" type="warning">
      {{ t("page.home.desk.failed") }} <n-button text @click="reload">
        {{ t('common.retry') }}
      </n-button>
    </n-alert>
    <n-skeleton v-if="!ready" height="90px" :sharp="false" data-testid="workbench-loading" />
    <template v-else-if="first">
      <div class="welcome" data-testid="first-steps">
        <div><h2>{{ t('page.home.desk.intro') }}</h2><p>{{ t("page.home.workspace.personalHint") }}</p></div>
        <router-link class="new-note" :to="{ name: 'research-documents', query: { create: 'document' } }">
          <note-icon aria-hidden="true" /> {{ t("page.home.desk.note") }}
        </router-link>
        <div class="flex flex-wrap items-center gap-4">
          <create-project-modal v-if="projects.length" :show-icon="false" :trigger="t('page.home.workbench.createProjectAction')" />
          <details>
            <summary class="cursor-pointer">
              {{ t('page.home.desk.join') }}
            </summary><p>{{ t('page.home.desk.joinHelp') }}</p>
          </details>
        </div>
        <getting-started-card />
      </div>
    </template>
    <continue-work v-else :documents="docs" />

    <div v-if="ready && !first && quiet" class="quiet" data-testid="my-work-summary">
      <span data-testid="workbench-clear"><review-icon aria-hidden="true" /> {{ t('page.home.desk.free') }}</span>
      <router-link class="more" :to="todosPath">
        {{ t('page.home.desk.todos') }} →
      </router-link>
      <router-link class="more" :to="calendarPath">
        {{ t('page.home.desk.calendar') }} →
      </router-link>
    </div>
    <div v-else-if="ready && !first" class="queue" data-testid="my-work-summary">
      <section class="panel" data-testid="home-attention-panel">
        <div class="line">
          <h2>{{ t('page.home.desk.todos') }} <span v-if="active?.total" class="count">{{ active.total }}</span></h2>
          <div class="flex flex-wrap gap-x-4">
            <router-link v-if="!agenda.length && !(ai && features.enabled('meetings'))" class="more" :to="calendarPath">
              {{ t('page.home.desk.calendar') }} →
            </router-link>
            <router-link :to="todosPath" class="more">
              {{ t('page.home.desk.more') }} →
            </router-link>
          </div>
        </div>
        <div v-if="overview?.total" class="filters" role="group" :aria-label="t('page.home.desk.todos')">
          <button v-for="f in filters" :key="f" type="button" :aria-pressed="focus === f" @click="focus = f">
            {{ t(`page.home.desk.${f}`) }}
          </button>
        </div>
        <div aria-live="polite" :aria-busy="loading">
          <p v-if="failed || overviewError" role="alert">
            {{ t('page.myWork.error') }} <n-button text @click="reload">
              {{ t('common.retry') }}
            </n-button>
          </p>
          <n-skeleton v-else-if="loading && !active" text :repeat="2" class="mt-4" />
          <div v-else-if="active?.todos.length" data-testid="workbench-attention">
            <router-link v-for="row in active.todos" :key="row.kind + row.id" class="workbench-task" :to="row.href">
              <review-icon v-if="isReview(row)" class="review" aria-hidden="true" />
              <span v-else class="state" :class="row.status" aria-hidden="true" />
              <span class="copy"><strong>{{ row.title }}</strong><small>{{ [row.project, taskStatus(row)].filter(Boolean).join(' · ') }}</small></span>
              <time v-if="row.due" :datetime="row.due" :class="{ overdue: row.due < today }">
                {{ row.due === today ? t('page.home.desk.today') : row.due < today ? t('page.home.desk.overdue') : t('page.home.desk.due', { date: row.due.slice(5) }) }}
              </time>
            </router-link>
          </div>
          <p v-else-if="!loading" data-testid="workbench-clear">
            {{ t(focus !== 'all' ? 'page.home.desk.none' : meetings.length ? 'page.home.desk.clear' : 'page.home.desk.free') }}
          </p>
        </div>
      </section>
      <section v-if="agenda.length || (ai && features.enabled('meetings'))" class="panel schedule" data-testid="home-agenda">
        <div class="line">
          <h2 v-if="agenda.length" class="flex items-center gap-2">
            <calendar-icon aria-hidden="true" /><router-link :to="calendarPath">
              {{ t(scheduleToday.length ? 'page.home.desk.schedule' : 'page.home.desk.next') }}
            </router-link>
          </h2>
          <h2 v-else>
            {{ t("page.home.desk.schedule") }}
          </h2>
          <router-link :to="calendarPath" class="more">
            {{ t('page.home.desk.calendar') }} →
          </router-link>
        </div>
        <p v-if="!agenda.length && overview">
          {{ t('page.home.desk.noSchedule') }}
        </p>
        <router-link v-for="item in agenda" :key="item.id" class="event" :to="item.href">
          <time>{{ timeText(item) }}</time><span class="copy"><strong>{{ item.title }}</strong><small>{{ item.project }}</small></span>
        </router-link>
        <div v-if="ai && (overview?.total || agenda.length)" class="assist">
          <strong><sparkles-icon aria-hidden="true" /> Aira</strong>
          <small>{{ t("page.home.desk.promptTip") }}</small>
          <button type="button" data-testid="home-plan" @click="draftPlan($event)">
            {{ t("page.home.desk.plan") }} <arrow-icon aria-hidden="true" />
          </button>
          <button v-if="nextMeeting" type="button" @click="draftPlan($event, nextMeeting)">
            {{ t("page.home.desk.brief") }} <arrow-icon aria-hidden="true" />
          </button>
        </div>
      </section>
    </div>
    <project-workspaces v-if="ready" :pins="pins" :pinning-keys="pinningKeys" @toggle-pin="emit('togglePin', $event)" />
  </section>
</template>

<style scoped>
.desk { container:workbench / inline-size; display:flex; flex-direction:column; gap:24px; color:#1b2e47; overflow-wrap:anywhere; }
.line, .queue, .workbench-task, .event, .reminder, .welcome, .assist button, .assist strong, .new-note { display:flex; align-items:center; gap:10px; }
.line { justify-content:space-between; flex-wrap:wrap; }
header.line { flex-wrap:nowrap; }
header h1 { font-size:clamp(21px,2.4cqi,28px); line-height:1.35; }
.ask-aira {
  display:inline-flex; align-items:center; justify-content:center; gap:7px; flex:none;
  min-height:38px; padding:0 16px; border-radius:999px; border:1px solid #c6dbfa;
  color:#145bbd; background:#f5f9ff; font-size:14px; line-height:1.4; font-weight:600;
  white-space:nowrap; cursor:pointer;
}
.ask-aira svg { width:18px; height:18px; }
@media (hover:hover) {
  .ask-aira:hover { background:#eaf3ff; border-color:#94bbf4; }
}
.ask-aira[aria-expanded=true] { background:#1764d6; border-color:#1764d6; color:white; }
.ask-aira:active { background:#1155bb; border-color:#1155bb; color:white; }
@media (prefers-reduced-motion:no-preference) {
  .ask-aira { transition:background-color .15s, border-color .15s, color .15s; }
}
@media (pointer:coarse), (max-width:800px) {
  .ask-aira { min-height:44px; padding:0 13px; }
}
@media print {
  .ask-aira { display:none; }
}
h2 { font-size:17px; font-weight:600; line-height:1.4; margin:0; }
p, small { color:#5e7088; }
p { margin:12px 0 0; }
small { display:block; font-size:13px; margin-top:3px; }
.more, .assist button { color:#1661c7; font-size:14px; }
.more:hover, .assist button:hover { text-decoration:underline; }
.quiet, .quiet span { display:flex; align-items:center; gap:9px; }
.quiet { flex-wrap:wrap; column-gap:18px; padding:14px 16px; border-radius:12px; background:#f6f9fd; color:#465d79; }
.quiet span { margin-right:auto; }
.quiet svg { color:#2572d8; font-size:18px; flex:none; }
.queue { align-items:flex-start; gap:16px; }
.panel { min-width:0; flex:1.65; border:1px solid #dfe6ef; border-radius:13px; background:white; padding:17px 19px; }
.schedule { flex:1; }

.filters { display:flex; flex-wrap:wrap; gap:4px; margin:14px 0 3px; }
.filters button, .assist button { border:0; background:transparent; font:inherit; cursor:pointer; }
.filters button { padding:6px 11px; font-size:13px; border-radius:7px; color:#536780; }
.filters button:hover { background:#f5f8fc; }
.filters [aria-pressed=true] { color:#0e5dc6; background:#e6f0ff; font-weight:600; }
.count { display:inline-block; padding:1px 7px; margin-left:3px; background:#eff4fa; color:#415977; font-size:13px; border-radius:6px; }
.workbench-task, .event { padding:12px 0; color:inherit; }
.workbench-task + .workbench-task { border-top:1px solid #e9eef6; }
.workbench-task:last-child { padding-bottom:3px; }
.copy { flex:1; min-width:0; }
.copy strong { font-size:14px; font-weight:550; }
.workbench-task:hover strong, .event:hover strong { color:#135fbf; }
time { color:#556983; font-size:13px; font-variant-numeric:tabular-nums; }
time.overdue { color:#bc462a; }
.event { align-items:baseline; }
.event .copy { border-left:3px solid #639bf2; padding-left:10px; }
.event:nth-of-type(even) .copy { border-color:#37af97; }
.event time { flex:0 0 70px; }
.state { width:14px; height:14px; border:1.6px solid #99a9bd; border-radius:50%; }
.state.in_progress, .state.active { border-color:#2779de; box-shadow:inset 0 0 0 2px white; background:#2779de; }
.state.blocked { border-color:#be5816; }
.review { color:#7951c0; }
.assist { margin-top:14px; border-top:1px solid #e6edf5; padding-top:12px; display:grid; gap:5px; }
.assist strong, .assist button { color:#145ebe; }
.assist button { text-align:left; padding:6px 0; justify-content:space-between; }
.reminder, .welcome { border-radius:12px; padding:12px 15px; color:#155aaf; background:#eff6ff; }
.reminder svg, .state, .review, .assist svg { flex:none; }
.reminder strong { white-space:nowrap; }
.welcome { gap:16px;flex-wrap:wrap; padding:20px; }
.welcome p { margin:4px 0 0; }
.new-note { padding:9px 14px; color:white; background:#1469db; border-radius:8px; }
.welcome details { max-width:100%; }
.welcome summary { padding:8px 0; }
.desk :is(button,a,summary):focus-visible { outline:2px solid #2170d6; outline-offset:3px; }
@container workbench (max-width:700px) {
  .quiet span { flex-basis:100%; }
  .quiet { row-gap:0; padding-bottom:6px; }
  .welcome { gap:10px; padding:16px; }
  .queue { align-items:stretch; flex-direction:column; gap:12px; }
  .panel { padding:14px; }
  .filters { gap:2px; }
  .filters button { padding:7px 8px; }
}
@media(max-width:800px) {
  .desk { gap:18px; }
  .filters button, .assist button, .more { min-height:42px; display:inline-flex; align-items:center; }
}
</style>
