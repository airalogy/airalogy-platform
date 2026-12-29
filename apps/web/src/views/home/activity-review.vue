<script setup lang="ts">
import type { Choice, Member, Organization, ReviewSource, ReviewTurn, ReviewWindow } from "@/service/api/activity-review"
import type { CalendarPeriod } from "@/utils/activity-review-period"
import AiraActionButton from "@/components/common/aira-action-button.vue"
import { useAiraSkillHandoff } from "@/composables/useAiraSceneSkills"
import { useAiraNarrowScreen, useWorkspaceAira } from "@/composables/useWorkspaceAira"
import { previousReviews, reviewApi } from "@/service/api/activity-review"
import { organizationUid } from "@/service/request/organization"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"
import { useOrganizationModules } from "@/store/modules/organizationModules"
import { periodBounds } from "@/utils/activity-review-period"
import { defaultHeatmap } from "@/utils/aira-chat-actions"
import { documentTimeZone, localDocumentDate, queryText } from "@/utils/documentBrowse"
import CodexWriting from "@/views/external-access/components/codex-writing.vue"
import CalendarIcon from "~icons/tabler/calendar-event"
import ChevronLeftIcon from "~icons/tabler/chevron-left"
import ChevronRightIcon from "~icons/tabler/chevron-right"
import FilterIcon from "~icons/tabler/filter"
import SparklesIcon from "~icons/tabler/sparkles"
import { useI18n } from "vue-i18n"
import ActivityReport from "./components/activity-report.vue"
import ReviewAira from "./components/review-aira.vue"
import ReviewSourceList from "./components/review-source-list.vue"
import WorkHeader from "./components/work-header.vue"

const props = defineProps<{ fixedUnit?: { labId: string, id?: number, label: string, descendants: boolean }, fixedProject?: Pick<Api.Project.MyProjectInfo, "id" | "lab_id" | "name" | "uid"> }>()
const features = useOrganizationModules()
const embedded = computed(() => !!(props.fixedUnit || props.fixedProject))
const unitParams = computed(() => props.fixedUnit ? { unit_id: props.fixedUnit.id, include_descendants: props.fixedUnit.descendants } : {})
const instanceStore = useInstanceStore()
const auth = useAuthStore()
const handoff = useAiraSkillHandoff()
const aiEnabled = ref(false)
const aira = useWorkspaceAira()!
const narrow = useAiraNarrowScreen()
const reportDialog = ref<InstanceType<typeof ActivityReport>>()
const filtersOpen = ref(false)
const filters = ref<HTMLElement>()
function openReport() {
  if (narrow.value)
    aira.visible.value = false
  reportDialog.value?.start()
}
async function adjustScope() {
  if (narrow.value)
    aira.visible.value = false
  filtersOpen.value = true
  await nextTick()
  filters.value?.scrollIntoView({ block: "nearest" })
}
const route = useRoute()
const projectTeamView = computed(() => !!props.fixedProject && route.query.team === "1")
const { t, locale } = useI18n()
const organizations = ref<Organization[]>([])
const projects = ref<Organization[]>([])
const members = ref<Member[]>([])
const lab = ref("")
const project = ref<string | null>(null)
const selected = ref<string[]>([])
const manager = ref(false)
const from = ref("")
const to = ref("")
const quickDraft = ref(false)
const periodOptions = ["week", "month", "year", "custom"] as const
const period = ref<CalendarPeriod | "custom">("week")
const offset = ref(0)
const cell = ref<{ member: string, day: string }>()
const details = ref<ReviewSource[]>([])
const hasMore = ref(false)
const counts = ref<Record<string, number>>({})
const turns = shallowRef<ReviewTurn[]>([])
const report = computed(() => turns.value.at(-1)?.report)
const question = ref("")
const calendarOnly = ref(false)
const detectScope = ref(false)
let pendingDraft: { text: string, calendar: boolean } | undefined
const analyzing = ref("")
const analysisError = ref("")
const retryAnalysis = shallowRef<() => unknown>()
let analysisRequest: AbortController | undefined
function stopAnalysis() {
  analysisRequest?.abort()
  analyzing.value = ""
  analysisError.value = ""
  retryAnalysis.value = undefined
}
const loading = ref(false)
const error = ref("")
const detailLoading = ref(false)
const detailFailed = ref(false)
const countsReady = ref(false)
const retryAction = shallowRef<() => unknown>()
let generation = 0
let requests = new AbortController()
let detailRequest: AbortController | undefined
function choiceLabels<T extends Choice>(choices: T[], identity: (item: T) => string) {
  const seen = new Set<string>()
  const duplicates = new Set<string>()
  for (const item of choices) {
    const name = item.name.toLocaleLowerCase()
    if (seen.has(name))
      duplicates.add(name)
    seen.add(name)
  }
  return choices.map(item => ({
    ...item,
    label: duplicates.has(item.name.toLocaleLowerCase()) ? `${item.name} · ${identity(item)}` : item.name,
  }))
}
const memberOptions = computed(() => choiceLabels(members.value, member => `@${member.username}`))
const organizationOptions = computed(() => choiceLabels(organizations.value, org => org.uid))
const projectOptions = computed(() => choiceLabels(projects.value, item => item.uid))
const shownMembers = computed(() => selected.value.length ? memberOptions.value.filter(m => selected.value.includes(m.id)) : memberOptions.value)
const scopeLabels = computed(() => [
  props.fixedUnit?.label ?? (instanceStore.isSingleOrganization ? undefined : organizationOptions.value.find(o => o.id === lab.value)?.label),
  project.value ? projectOptions.value.find(p => p.id === project.value)?.label : props.fixedUnit ? undefined : t("page.activityReview.wholeOrg"),
  selected.value.length ? new Intl.ListFormat(locale.value).format(shownMembers.value.map(m => m.label)) : t("page.activityReview.all"),
].filter(Boolean))
const dateCount = computed(() => Math.round((Date.parse(to.value) - Date.parse(from.value)) / 86400000) + 1)
const days = computed(() => Array.from({ length: Math.min(31, Math.max(0, dateCount.value - offset.value)) }, (_, i) => {
  return new Date(Date.parse(from.value) + (i + offset.value) * 86400000).toISOString().slice(0, 10)
}))
const columns = computed(() => period.value === "year"
  ? Array.from({ length: 12 }, (_, i) => `${from.value.slice(0, 4)}-${String(i + 1).padStart(2, "0")}`)
  : days.value)
const monthName = computed(() => new Intl.DateTimeFormat(locale.value, { month: "short", timeZone: "UTC" }))
const weekday = computed(() => new Intl.DateTimeFormat(locale.value, { weekday: "short", timeZone: "UTC" }))
const visiblePeriod = computed(() => {
  const first = period.value === "year" ? from.value : days.value[0]
  const last = period.value === "year" ? to.value : days.value.at(-1)
  if (!first || !last)
    return ""
  return new Intl.DateTimeFormat(locale.value, { dateStyle: "medium", timeZone: "UTC" }).formatRange(new Date(first), new Date(last))
})
const current = (): ReviewWindow => ({ ...unitParams.value, lab_id: lab.value, project_id: project.value, members: selected.value.length ? [...selected.value] : null, date_from: from.value, date_to: to.value, time_zone: documentTimeZone() })
function selectPeriod(mode: typeof period.value, anchor?: string, shift = 0) {
  const today = localDocumentDate(new Date())
  period.value = mode
  if (mode !== "custom") {
    const fallback = !Number.isFinite(dateCount.value) || (from.value <= today && today <= to.value) ? today : from.value
    const range = periodBounds(mode, anchor || fallback, shift)
    from.value = range.from
    to.value = range.to
  }
  return refresh()
}
function clearDay() {
  detailRequest?.abort()
  detailLoading.value = false
  detailFailed.value = false
  cell.value = undefined
  details.value = []
  hasMore.value = false
}
function pageDays(direction: number) {
  clearDay()
  offset.value = Math.max(0, offset.value + direction * 31)
}
function reset() {
  requests.abort()
  requests = new AbortController()
  clearDay()
  retryAction.value = undefined
  countsReady.value = false
  stopAnalysis()
  detectScope.value = false
  turns.value = []
  error.value = ""
  counts.value = {}
  offset.value = 0
  loading.value = false
  return ++generation
}
function fail(id: number, detail = "failed", retry?: () => unknown) {
  if (id === generation) {
    if (["invalidDates", "selectScope", "selectMember", "selectCalendar", "unavailable"].includes(detail))
      filtersOpen.value = true
    error.value = detail
    retryAction.value = retry
    loading.value = false
  }
}
async function refresh() {
  const id = reset()
  if (!lab.value || !members.value.length)
    return
  if (!Number.isFinite(dateCount.value) || dateCount.value < 1)
    return fail(id, "invalidDates")
  loading.value = true
  try {
    const rows = await reviewApi.heatmap(current(), requests.signal)
    if (id === generation) {
      const totals: Record<string, number> = {}
      for (const row of rows) {
        const column = period.value === "year" ? row.day.slice(0, 7) : row.day
        const key = `${row.member_id}/${column}`
        totals[key] = (totals[key] || 0) + row.count
      }
      counts.value = totals
      countsReady.value = true
    }
    return id === generation ? id : undefined
  }
  catch { fail(id, "failed", refresh) }
  finally {
    if (id === generation)
      loading.value = false
  }
}
async function changeScope(labId: string, projectId: string | null, initialMembers?: string[], all = false, projectUid = "") {
  const id = reset()
  const previousLab = lab.value
  lab.value = labId
  project.value = projectId
  if (labId !== previousLab) {
    projects.value = []
    aiEnabled.value = false
    question.value = ""
    calendarOnly.value = false
  }
  members.value = []
  selected.value = []
  manager.value = false
  loading.value = true
  try {
    const fixed = props.fixedProject
    const initialScope = await reviewApi.scope({ ...unitParams.value, lab_id: labId, project_id: fixed?.id ?? null }, requests.signal)
    if (id !== generation)
      return
    projects.value = fixed ? [fixed] : initialScope.projects
    if (projectUid && !projectId) {
      const match = projects.value.find(item => item.uid === projectUid)
      if (!match)
        return fail(id, "unavailable")
      project.value = projectId = match.id
    }
    const scope = projectId && !fixed ? await reviewApi.scope({ ...unitParams.value, lab_id: labId, project_id: projectId }, requests.signal) : initialScope
    if (id !== generation)
      return
    members.value = scope.members
    aiEnabled.value = scope.ai_enabled
    manager.value = scope.can_review_team
    const requested = initialMembers ?? (all && scope.can_review_team ? [] : [String(auth.userInfo.id)])
    if (requested.some(key => !scope.members.some(m => m.id === key))) {
      members.value = []
      return fail(id, "selectMember")
    }
    selected.value = requested
    const ready = await refresh()
    // A handoff may need an explicit organization choice before a panel exists.
    if (ready === generation && pendingDraft) {
      const draft = pendingDraft
      pendingDraft = undefined
      if (!aiEnabled.value)
        return fail(generation, "aiDisabled")
      await nextTick()
      if (ready === generation) {
        question.value = draft.text
        calendarOnly.value = draft.calendar
        detectScope.value = !draft.calendar
        aira.open()
      }
    }
    return ready
  }
  catch { fail(id, "failed", () => changeScope(labId, projectId, initialMembers, all, projectUid)) }
}
async function start() {
  const id = reset()
  filtersOpen.value = false
  members.value = []
  projects.value = []
  organizations.value = []
  selected.value = []
  lab.value = ""
  project.value = null
  manager.value = false
  aiEnabled.value = false
  const requested = embedded.value || !features.enabled("reports") ? undefined : route.query.report
  quickDraft.value = requested === "week" || requested === "month"
  period.value = requested === "month" || requested === "custom" ? requested : "week"
  const range = periodBounds(period.value === "custom" ? "week" : period.value, localDocumentDate(new Date()))
  const first = queryText(route.query.from)
  const last = queryText(route.query.to)
  const custom = route.query.period === "custom" && [first, last].every(date => /^\d{4}-\d{2}-\d{2}$/.test(date) && Number.isFinite(Date.parse(date)))
    && first <= last && Date.parse(last) - Date.parse(first) <= 365 * 86400000
  if (custom)
    period.value = "custom"
  from.value = custom ? first : range.from
  to.value = custom ? last : range.to
  const drafting = quickDraft.value || requested === "custom"
  const calendarRequest = props.fixedUnit || drafting ? undefined : handoff.take("activity-heatmap")
  const draft = props.fixedUnit || drafting ? "" : calendarRequest ?? handoff.take("activity-review") ?? ""
  const shouldOpen = draft.trim() && !(calendarRequest !== undefined && defaultHeatmap(calendarRequest))
  question.value = ""
  calendarOnly.value = false
  pendingDraft = shouldOpen ? { text: draft, calendar: calendarRequest !== undefined } : undefined
  loading.value = true
  try {
    if (props.fixedUnit) {
      await changeScope(props.fixedUnit.labId, null, undefined, true)
      return
    }
    const member = queryText(route.query.member)
    if (props.fixedProject) {
      await changeScope(props.fixedProject.lab_id, props.fixedProject.id, member ? member.split(",") : undefined, route.query.team === "1")
      return
    }
    const options = await reviewApi.organizations(requests.signal)
    if (id !== generation)
      return
    organizations.value = options
    const target = queryText(route.query.lab)
    const uid = queryText(route.query.org) || organizationUid.value
    const active = target ? options.find(o => o.id === target) : uid ? options.find(o => o.uid === uid) : (options.length === 1 ? options[0] : undefined)
    if (active) {
      await changeScope(active.id, queryText(route.query.project) || null, member ? member.split(",") : undefined, route.query.team === "1", queryText(route.query.projectUid))
    }
    else {
      loading.value = false
      filtersOpen.value = true
      if (target || uid || !options.length)
        fail(id, "unavailable")
    }
  }
  catch { fail(id, "failed", start) }
}
watch([() => auth.userInfo.id, () => route.fullPath, () => handoff.revision, () => props.fixedProject?.id], () => {
  if (route.name === "activity-review" || embedded.value)
    void start()
}, { immediate: true })
onBeforeUnmount(() => {
  generation++
  stopAnalysis()
  requests.abort()
  detailRequest?.abort()
})
function choose(ids: string[]) {
  selected.value = ids
  return refresh()
}
async function reviewMember(member: string) {
  const ready = await choose([member])
  if (ready !== undefined && ready === generation) {
    calendarOnly.value = false
    question.value = t("page.activityReview.defaultQuestion")
    aira.open()
  }
}
async function openDay(member: string, day: string, more = false) {
  const id = generation
  detailRequest?.abort()
  detailRequest = new AbortController()
  const { signal } = detailRequest
  detailLoading.value = true
  detailFailed.value = false
  cell.value = { member, day }
  if (!more)
    details.value = []
  hasMore.value = false
  error.value = ""
  try {
    const range = period.value === "year" ? periodBounds("month", `${day}-01`) : { from: day, to: day }
    const data = await reviewApi.detail({ ...current(), members: [member], date_from: range.from, date_to: range.to }, details.value.length, signal)
    if (id !== generation || signal.aborted)
      return
    details.value = [...details.value, ...data.items]
    hasMore.value = data.has_more
  }
  catch {
    if (!signal.aborted && id === generation)
      detailFailed.value = true
  }
  finally {
    if (!signal.aborted && id === generation)
      detailLoading.value = false
  }
}
const canAnalyze = computed(() => aiEnabled.value && countsReady.value && !loading.value && dateCount.value > 0)
async function ask(interpret = false) {
  const prompt = question.value.trim()
  if (!canAnalyze.value || !prompt || analyzing.value)
    return
  stopAnalysis()
  const controller = new AbortController()
  analysisRequest = controller
  analyzing.value = prompt
  try {
    if (interpret) {
      const params = await reviewApi.interpret(current(), prompt, locale.value, controller.signal)
      if (controller.signal.aborted)
        return
      if (props.fixedProject && params.project_id !== props.fixedProject.id) {
        analysisError.value = "currentProjectOnly"
        return
      }
      const nextMembers = params.members ?? []
      const changedDates = params.date_from !== from.value || params.date_to !== to.value
      const changedProject = params.project_id !== project.value
      const changedMembers = nextMembers.length !== selected.value.length || nextMembers.some(id => !selected.value.includes(id))
      const changed = changedDates || changedProject || changedMembers
      if (changed) {
        if (changedDates)
          period.value = "custom"
        from.value = params.date_from
        to.value = params.date_to
        // Refresh invalidates the previous scope, including this request.
        const ready = changedProject
          ? await changeScope(lab.value, params.project_id, params.members ?? undefined, params.members === null)
          : await choose(nextMembers)
        if (ready !== generation) {
          if (error.value && narrow.value)
            aira.visible.value = false
          return
        }
      }
      if (calendarOnly.value) {
        calendarOnly.value = false
        question.value = ""
        aira.visible.value = false
        return
      }
      if (changed)
        return await ask()
      interpret = false
    }
    const previous = previousReviews(turns.value)
    const data = await reviewApi.analyze({ ...current(), previous }, prompt, locale.value, controller.signal)
    if (!controller.signal.aborted) {
      turns.value = [...turns.value, { question: prompt, report: data }]
      question.value = ""
      calendarOnly.value = false
    }
  }
  catch (err) {
    if (controller.signal.aborted)
      return
    const status = (err as { response?: { status?: number } }).response?.status
    if (status === 422 && interpret) {
      detectScope.value = false
      filtersOpen.value = true
      analysisError.value = calendarOnly.value ? "selectCalendar" : "selectScope"
      return
    }
    if (status === 403 || status === 409)
      turns.value = []
    analysisError.value = status === 409 ? "scopeChanged" : status === 403 ? "reviewForbidden" : status === 503 ? "modelUnavailable" : interpret ? "interpretFailed" : "analysisFailed"
    retryAnalysis.value = () => ask(interpret)
  }
  finally {
    if (analysisRequest === controller)
      analyzing.value = ""
  }
}
watch(question, (text) => {
  if (!text.trim()) {
    calendarOnly.value = false
    detectScope.value = false
  }
  analysisError.value = ""
  retryAnalysis.value = undefined
}, { flush: "sync" })
</script>

<template>
  <component :is="embedded ? 'section' : 'main'" class="review" :class="{ 'review--embedded': embedded }">
    <work-header v-if="!embedded" active="review" />
    <header class="page-head">
      <div class="head-text">
        <h2 v-if="embedded" :id="projectTeamView ? 'review-heatmap' : undefined" class="aira-type-page-title">
          {{ t(projectTeamView ? "page.activityReview.team" : "page.activityReview.title") }}
        </h2>
        <p v-else>
          {{ t(period === "custom" ? "workCenter.chooseDates" : "workCenter.reviewHint") }}
        </p>
        <p v-if="lab && members.length" class="scope-summary">
          <span v-for="(label, index) in scopeLabels" :key="index" :title="label">{{ label }}</span>
        </p>
      </div>
      <div v-if="lab" class="review-actions">
        <aira-action-button
          v-if="aiEnabled && members.length" size="medium" :disabled="!canAnalyze" :aria-expanded="aira.visible.value"
          data-testid="review-aira-open" @click="aira.toggle($event.currentTarget)"
        >
          <template #icon>
            <sparkles-icon />
          </template>
          {{ t("page.activityReview.openAira") }}
        </aira-action-button>
        <codex-writing v-if="members.length" :window="current()" :label="scopeLabels.join(' / ')" :disabled="loading || !countsReady || !dateCount || dateCount < 1" />
        <activity-report
          v-if="members.length && features.enabled('reports')" ref="reportDialog" :quick-start="quickDraft" :period="period" :window="current()"
          :scope="scopeLabels.join(' / ')" :ai="aiEnabled" :analysis="report" :disabled="loading || !countsReady || !dateCount || dateCount < 1"
          @started="quickDraft = false" @adjust="filtersOpen = true"
        />
        <n-button :aria-expanded="filtersOpen" aria-controls="review-filters" @click="filtersOpen = !filtersOpen">
          <template #icon>
            <filter-icon aria-hidden="true" />
          </template>
          {{ t("page.documentUx.filters") }}
        </n-button>
      </div>
    </header>

    <div v-show="filtersOpen || (!lab && !loading && organizations.length)" id="review-filters" ref="filters" class="filters">
      <label v-if="!embedded && (!instanceStore.isSingleOrganization || !lab)">{{ t("page.activityReview.organization") }}
        <n-select :value="lab || null" :options="organizationOptions" value-field="id" @update:value="changeScope($event, null, undefined, route.query.team === '1')" />
      </label>
      <label v-if="lab && !fixedProject">{{ t("page.activityReview.project") }}
        <n-select :value="project" clearable filterable :options="projectOptions" value-field="id" :placeholder="fixedUnit?.label || t('page.activityReview.wholeOrg')" @update:value="changeScope(lab, $event, undefined, !!fixedUnit)" />
      </label>
      <label v-if="manager">{{ t("page.activityReview.members") }}
        <n-select data-testid="activity-review-members" :value="selected" multiple filterable clearable :options="memberOptions" value-field="id" :placeholder="t('page.activityReview.all')" @update:value="choose" />
      </label>
    </div>
    <p v-if="error" class="state-message error" role="alert">
      {{ t(`page.activityReview.${error}`) }} <n-button v-if="retryAction" text @click="retryAction()">
        {{ t("common.retry") }}
      </n-button>
    </p>
    <p v-if="loading" class="state-message" role="status">
      {{ t("common.loading") }}
    </p>
    <p v-if="lab && !members.length && !loading && !error" class="state-message">
      {{ t("page.activityReview.empty") }}
    </p>

    <section v-if="lab && members.length" class="panel" aria-labelledby="review-heatmap">
      <header class="panel-head">
        <div>
          <h2 v-if="!projectTeamView" id="review-heatmap">
            {{ t("page.activityReview.heatmap") }}
          </h2>
          <p v-if="visiblePeriod" class="period">
            <calendar-icon aria-hidden="true" />{{ visiblePeriod }}
          </p>
        </div>
        <div class="scale">
          <span>{{ t("page.researchActivity.less") }}</span>
          <i v-for="level in 4" :key="level" :data-level="level - 1" aria-hidden="true" />
          <span>{{ t("page.researchActivity.more") }}</span>
        </div>
      </header>
      <div class="period-toolbar">
        <div class="period-modes" role="group" :aria-label="t('page.activityReview.periodView')">
          <button v-for="mode in periodOptions" :key="mode" type="button" :aria-pressed="period === mode" :data-period="mode" @click="selectPeriod(mode)">
            {{ t(`page.activityReview.${mode}`) }}
          </button>
        </div>
        <div v-if="period !== 'custom'" class="period-navigation">
          <n-button size="small" :aria-label="t('common.previous')" @click="selectPeriod(period, from, -1)">
            <template #icon>
              <chevron-left-icon />
            </template>
          </n-button>
          <n-button size="small" @click="selectPeriod(period, localDocumentDate(new Date()))">
            {{ t("page.activityReview.currentPeriod") }}
          </n-button>
          <n-button size="small" :aria-label="t('common.next')" @click="selectPeriod(period, from, 1)">
            <template #icon>
              <chevron-right-icon />
            </template>
          </n-button>
        </div>
      </div>
      <div v-if="period === 'custom'" class="filter-dates custom-dates">
        <label>{{ t("page.activityReview.from") }}<input v-model="from" type="date" :max="to || undefined" @change="refresh"></label>
        <label>{{ t("page.activityReview.to") }}<input v-model="to" type="date" :min="from || undefined" @change="refresh"></label>
      </div>
      <p id="review-legend" class="legend">
        {{ t(period === "year" ? "page.activityReview.yearLegend" : "page.activityReview.legend") }}
      </p>
      <div v-if="countsReady" class="calendar-scroll">
        <table :style="{ '--days': columns.length }" aria-labelledby="review-heatmap" aria-describedby="review-legend">
          <thead>
            <tr>
              <th scope="col">
                {{ t("page.activityReview.members") }}
              </th>
              <th v-for="day in columns" :key="day" scope="col" :title="day" :aria-label="day">
                <template v-if="period === 'year'">
                  {{ monthName.format(new Date(`${day}-01`)) }}
                </template>
                <template v-else>
                  <span class="weekday">{{ weekday.format(new Date(day)) }}</span><span class="month-prefix">{{ day.slice(5, 8) }}</span>{{ day.slice(8) }}
                </template>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="m in shownMembers" :key="m.id">
              <th scope="row">
                <button type="button" class="member-name" @click="choose([m.id])">
                  {{ m.label }}
                </button>
              </th>
              <td v-for="day in columns" :key="day">
                <button
                  type="button" class="cell" :data-level="Math.min(3, counts[`${m.id}/${day}`] || 0)"
                  :aria-label="`${m.label} · ${day} · ${counts[`${m.id}/${day}`] || 0}`"
                  :aria-pressed="cell?.member === m.id && cell.day === day" @click="openDay(m.id, day)"
                >
                  {{ counts[`${m.id}/${day}`] || '·' }}
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="countsReady && period === 'custom' && dateCount > 31" class="page-days">
        <n-button size="small" :aria-label="t('common.previous')" :disabled="offset === 0" @click="pageDays(-1)">
          <template #icon>
            <chevron-left-icon aria-hidden="true" />
          </template>
        </n-button>
        <n-button size="small" :aria-label="t('common.next')" :disabled="offset + 31 >= dateCount" @click="pageDays(1)">
          <template #icon>
            <chevron-right-icon aria-hidden="true" />
          </template>
        </n-button>
      </div>
      <section v-if="cell" class="day-detail" aria-labelledby="review-day">
        <div class="detail-head">
          <div>
            <h3 id="review-day">
              {{ t(period === "year" ? "page.activityReview.monthEvents" : "page.researchActivity.dayEvents") }}
            </h3>
            <p class="meta">
              {{ memberOptions.find(m => m.id === cell?.member)?.label }} · {{ cell.day }}
            </p>
          </div>
          <n-button v-if="period === 'year'" size="small" @click="selectPeriod('month', `${cell.day}-01`)">
            {{ t("page.activityReview.viewMonth") }}
          </n-button>
          <n-button v-if="aiEnabled" size="small" :disabled="loading" @click="reviewMember(cell.member)">
            {{ t("page.activityReview.reviewMember") }}
          </n-button>
        </div>
        <p v-if="detailLoading" class="meta" role="status">
          {{ t("common.loading") }}
        </p>
        <p v-if="detailFailed" class="error" role="alert">
          {{ t("page.activityReview.failed") }}
          <n-button text @click="openDay(cell.member, cell.day, !!details.length)">
            {{ t("common.retry") }}
          </n-button>
        </p>
        <p v-else-if="!detailLoading && !details.length" class="meta">
          {{ t("page.activityReview.empty") }}
        </p>
        <review-source-list v-if="details.length" :sources="details" :show-date="period === 'year'" />
        <n-button v-if="hasMore" size="small" @click="openDay(cell.member, cell.day, true)">
          {{ t("page.activityReview.more") }}
        </n-button>
      </section>
    </section>
    <review-aira
      v-if="aiEnabled" v-model="question" v-model:detect-scope="detectScope" :scope="scopeLabels" :period="period" :window="current()" :ready="canAnalyze"
      :turns="turns" :pending="analyzing" :error="analysisError" :retry="retryAnalysis" :calendar-only="calendarOnly"
      :reports="features.enabled('reports')" @ask="ask" @stop="stopAnalysis" @report="openReport" @adjust="adjustScope"
    />
  </component>
</template>

<style scoped>
.review {
  width: 100%;
  max-width: 66rem;
  min-width: 0;
  align-self: flex-start;
  margin-inline: auto;
  padding: clamp(1rem, 3vw, 2rem) clamp(.75rem, 2vw, 1.5rem);
  display: grid;
  gap: 1rem;
  color: var(--aira-text-primary);
}
.review :is(h1, h2, h3, p, ul) { margin: 0; }
.review.review--embedded { margin: 0; max-width: none; padding: .5rem 0 0; }
.review h2 { font-size: 1.1rem; font-weight: 650; line-height: 1.45; color: #23384e; }
.review h3 { font-size: 1rem; font-weight: 600; }
.page-head, .panel-head, .detail-head { display: flex; align-items: center; justify-content: space-between; gap: .6rem 1rem; }
.page-head { flex-wrap: wrap; }
.head-text { flex: 1 1 16rem; }
.head-text, .panel { min-width: 0; }
.scope-summary, .period, .meta, .legend, .source-list small { color: var(--aira-text-secondary); font-size: .8125rem; }
.review-actions { display: flex; flex-wrap: wrap; align-items: center; gap: .5rem; }
.review .scope-summary { display: flex; flex-wrap: wrap; align-items: baseline; gap: .1rem .45rem; margin-top: .3rem; }
.scope-summary span { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.scope-summary span + span::before { content: "/"; margin-inline-end: .45rem; color: #8a97a6; }
.filters, .panel { border: 1px solid #dae2ec; border-radius: .75rem; }
.filters { display: flex; flex-wrap: wrap; align-items: end; gap: .8rem; padding: 1rem; background: #f7f9fc; }
.filters label { display: grid; flex: 1 1 9rem; min-width: 0; gap: .3rem; font-size: .8125rem; color: var(--aira-text-secondary); }
.filter-dates { display: flex; flex: 2 1 18rem; gap: .8rem; min-width: 0; }
.filter-dates input { box-sizing: border-box; width: 100%; min-width: 0; height: 2.5rem; padding: 0 .6rem; border: 1px solid #cbd5e1; border-radius: .375rem; background: white; color: var(--aira-text-primary); font: inherit; }
.panel { padding: clamp(.9rem, 2.4vw, 1.5rem); background: white; }
.period, .scale { display: flex; align-items: center; }
.review .period { margin-top: .25rem; gap: .4rem; font-variant-numeric: tabular-nums; }
.period svg { width: 1rem; height: 1rem; flex: none; }
.scale { gap: .18rem; color: var(--aira-text-secondary); font-size: .75rem; white-space: nowrap; }
.scale span { margin-inline: .15rem; }
.scale i { width: .72rem; height: .72rem; border-radius: .18rem; }
.review .legend { margin-block: .95rem .45rem; }
.period-toolbar, .period-navigation { display: flex; align-items: center; flex-wrap: wrap; gap: .4rem; }
.period-toolbar { justify-content: space-between; margin-top: .85rem; }
.period-modes { display: inline-flex; flex-wrap: wrap; padding: .2rem; background: #f0f4f9; border-radius: .5rem; }
.period-modes button { padding: .35rem .7rem; border-radius: .35rem; font: inherit; }
.period-modes button[aria-pressed="true"] { background: white; color: #1656a3; font-weight: 600; box-shadow: 0 1px 3px #1c3c6420; }
.custom-dates { margin-top: .7rem; flex-wrap: wrap; }
.calendar-scroll { overflow-x: auto; min-width: 0; }
table { --name-width: 8rem; --day-width: 3.25rem; width: 100%; min-width: calc(var(--name-width) + var(--days) * var(--day-width)); border-collapse: separate; border-spacing: 0; table-layout: fixed; text-align: center; font-size: .8125rem; font-variant-numeric: tabular-nums; }
th, td { padding: .18rem; vertical-align: middle; }
th { color: #49596c; font-weight: 550; }
thead th { white-space: nowrap; }
th:first-child { position: sticky; left: 0; z-index: 1; width: var(--name-width); text-align: start; background: white; }
.weekday { display: block; color: var(--aira-text-muted); font-weight: 400; font-size: .72rem; }
.member-name { max-width: 100%; padding: .4rem .25rem; text-align: start; font-weight: 600; overflow-wrap: anywhere; }
.member-name:hover { text-decoration: underline; }
.cell { width: 100%; min-height: 2.5rem; padding: .25rem .1rem; border-radius: .375rem; font-weight: 550; cursor: pointer; }
[data-level="0"] { background: #eef2f5; color: #556576; }
[data-level="1"] { background: #cce8dd; color: #214c3f; }
[data-level="2"] { background: #84c4ac; color: #153e31; }
[data-level="3"] { background: #267359; color: white; }
.cell:hover, .cell[aria-pressed="true"] { box-shadow: inset 0 0 0 2px #204c5a; }
.review :is(button, a, input):focus-visible { outline: 2px solid #226cc1; outline-offset: 1px; }
.page-days { display: flex; justify-content: flex-end; gap: .4rem; margin-top: .6rem; }
.day-detail { display: grid; gap: .75rem; border-top: 1px solid #e0e7ef; padding-top: 1rem; margin-top: 1rem; overflow-wrap: anywhere; }
.day-detail > .n-button { justify-self: start; }
.detail-head { flex-wrap: wrap; }
.state-message { padding: .65rem .9rem; border-radius: .5rem; background: #f5f8fb; }
.error { color: #9a3522; background: #fff4ed; }
@media (max-width: 600px) {
  .review { gap: .8rem; }
  .panel { padding: .8rem; }
  table { --name-width: clamp(3.75rem, 16vw, 5rem); --day-width: 1.65rem; }
  .month-prefix { display: none; }
  thead th:first-child { font-size: .72rem; }
  .calendar-scroll { margin-inline: -.3rem; }
  th, td { padding-inline: .1rem; }
  .cell { min-height: 44px; }
  .filters { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .filters > label:nth-child(3) { grid-column: 1 / -1; }
  .filter-dates { grid-column: 1 / -1; }
  .page-head { flex-direction: column; align-items: stretch; }
  .head-text { flex: auto; }
  .panel-head { flex-wrap: wrap; }
  .review-actions { gap: .35rem; }
  .review-actions :deep(.n-button) { padding-inline: .6rem; }
  .member-name { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
}
</style>
