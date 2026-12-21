<script setup lang="ts">
import type { Choice, Member, Organization, ReviewReport, ReviewSource, ReviewWindow } from "@/service/api/activity-review"
import type { CalendarPeriod } from "@/utils/activity-review-period"
import { useAiraSkillHandoff } from "@/composables/useAiraSceneSkills"
import { reviewApi } from "@/service/api/activity-review"
import { organizationUid } from "@/service/request/organization"
import { useAuthStore } from "@/store/modules/auth"
import { periodBounds } from "@/utils/activity-review-period"
import { defaultHeatmap } from "@/utils/aira-chat-actions"
import { documentTimeZone, localDocumentDate, queryText } from "@/utils/documentBrowse"
import AiraReply from "@airalogy/components/chat/modules/aira-reply.vue"
import CalendarIcon from "~icons/tabler/calendar-event"
import ChevronLeftIcon from "~icons/tabler/chevron-left"
import ChevronRightIcon from "~icons/tabler/chevron-right"
import FilterIcon from "~icons/tabler/filter"
import SparklesIcon from "~icons/tabler/sparkles"
import { useI18n } from "vue-i18n"
import ReviewSourceList from "./components/review-source-list.vue"

const props = defineProps<{ fixedUnit?: { labId: string, id?: number, label: string, descendants: boolean }, fixedProject?: Pick<Api.Project.MyProjectInfo, "id" | "lab_id" | "name" | "uid"> }>()
const embedded = computed(() => !!(props.fixedUnit || props.fixedProject))
const unitParams = computed(() => props.fixedUnit ? { unit_id: props.fixedUnit.id, include_descendants: props.fixedUnit.descendants } : {})
const auth = useAuthStore()
const handoff = useAiraSkillHandoff()
const aiEnabled = ref(false)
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
const periodOptions = ["week", "month", "year", "custom"] as const
const period = ref<CalendarPeriod | "custom">("week")
const offset = ref(0)
const cell = ref<{ member: string, day: string }>()
const details = ref<ReviewSource[]>([])
const hasMore = ref(false)
const counts = ref<Record<string, number>>({})
const report = ref<ReviewReport>()
interface ReportGroup { title: string, findings: ReviewReport["findings"] }
const reportGroups = computed(() => {
  const groups = new Map<string, ReportGroup>()
  for (const finding of report.value?.findings ?? []) {
    const first = finding.sources[0]
    if (!first)
      continue
    const crossProject = finding.sources.some(source => source.project_id !== first.project_id)
    const key = crossProject ? "cross-project" : first.project_id ?? "organization"
    const group: ReportGroup = groups.get(key) ?? { title: crossProject ? t("page.activityReview.crossProject") : first.project, findings: [] }
    group.findings.push(finding)
    groups.set(key, group)
  }
  return groups
})
const question = ref("")
const pendingQuestion = ref<"review" | "heatmap">()
const loading = ref(false)
const error = ref("")
const manualScope = ref(false)
const filtersOpen = ref(false)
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
  props.fixedUnit?.label ?? organizationOptions.value.find(o => o.id === lab.value)?.label,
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
  report.value = undefined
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
  if (labId !== previousLab)
    projects.value = []
  members.value = []
  selected.value = []
  manager.value = false
  aiEnabled.value = false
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
    if (ready === undefined || ready !== generation)
      return
    if (pendingQuestion.value && !error.value) {
      const calendarOnly = pendingQuestion.value === "heatmap"
      pendingQuestion.value = undefined
      if (aiEnabled.value)
        await ask(true, question.value.trim(), calendarOnly)
      else
        error.value = "aiDisabled"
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
  period.value = "week"
  const range = periodBounds("week", localDocumentDate(new Date()))
  from.value = range.from
  to.value = range.to
  const calendarRequest = props.fixedUnit ? undefined : handoff.take("activity-heatmap")
  question.value = props.fixedUnit ? "" : calendarRequest ?? handoff.take("activity-review") ?? ""
  if (calendarRequest !== undefined && defaultHeatmap(calendarRequest))
    question.value = ""
  pendingQuestion.value = question.value ? (calendarRequest === undefined ? "review" : "heatmap") : undefined
  manualScope.value = false
  loading.value = true
  try {
    if (props.fixedUnit) {
      await changeScope(props.fixedUnit.labId, null, undefined, true)
      return
    }
    const member = queryText(route.query.member)
    if (props.fixedProject) {
      await changeScope(props.fixedProject.lab_id, props.fixedProject.id, member ? [member] : undefined, route.query.team === "1")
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
      await changeScope(active.id, queryText(route.query.project) || null, member ? [member] : undefined, route.query.team === "1", queryText(route.query.projectUid))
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
  requests.abort()
  detailRequest?.abort()
})
function choose(ids: string[]) {
  selected.value = ids
  return refresh()
}
async function reviewMember(member: string) {
  const ready = await choose([member])
  if (ready !== undefined && ready === generation)
    await ask(false, t("page.activityReview.defaultQuestion"))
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
async function ask(interpret: boolean, prompt = question.value.trim() || t("page.activityReview.defaultQuestion"), calendarOnly = false) {
  let id = generation
  let identifyingScope = interpret
  report.value = undefined
  error.value = ""
  retryAction.value = undefined
  loading.value = true
  try {
    if (interpret) {
      const params = await reviewApi.interpret(current(), prompt, locale.value, requests.signal)
      identifyingScope = false
      if (id !== generation)
        return
      if (props.fixedProject && params.project_id !== props.fixedProject.id)
        return fail(id, "currentProjectOnly")
      if (params.date_from !== from.value || params.date_to !== to.value)
        period.value = "custom"
      from.value = params.date_from
      to.value = params.date_to
      let ready
      if (params.project_id !== project.value) {
        ready = await changeScope(lab.value, params.project_id, params.members ?? undefined, calendarOnly && params.members === null)
      }
      else {
        selected.value = params.members || []
        ready = await refresh()
      }
      if (ready === undefined || ready !== generation)
        return
      id = generation
    }
    if (calendarOnly) {
      question.value = ""
      return
    }
    loading.value = true
    const data = await reviewApi.analyze(current(), prompt, locale.value, requests.signal)
    if (id === generation)
      report.value = data
  }
  catch (err) {
    const status = (err as { response?: { status?: number } }).response?.status
    if (id !== generation)
      return
    if (status === 422 && identifyingScope) {
      manualScope.value = !calendarOnly
      fail(id, calendarOnly ? "selectCalendar" : "selectScope")
    }
    else {
      const reason = status === 409 ? "scopeChanged" : status === 403 ? "reviewForbidden" : status === 503 ? "modelUnavailable" : identifyingScope ? "interpretFailed" : "analysisFailed"
      if (identifyingScope)
        manualScope.value = !calendarOnly
      fail(id, reason, () => ask(identifyingScope, prompt, calendarOnly))
    }
  }
  finally {
    if (id === generation)
      loading.value = false
  }
}
function submitQuestion() {
  if (!loading.value)
    void ask(false)
}
watch(question, () => {
  manualScope.value = false
}, { flush: "sync" })
</script>

<template>
  <component :is="embedded ? 'section' : 'main'" class="review" :class="{ 'review--embedded': embedded }">
    <header class="page-head">
      <div class="head-text">
        <component :is="embedded ? 'h2' : 'h1'" :id="projectTeamView ? 'review-heatmap' : undefined" class="aira-type-page-title">
          {{ t(projectTeamView ? "page.activityReview.team" : "page.activityReview.title") }}
        </component>
        <p v-if="lab && members.length" class="scope-summary">
          <span v-for="(label, index) in scopeLabels" :key="index" :title="label">{{ label }}</span>
        </p>
      </div>
      <n-button v-if="lab" :aria-expanded="filtersOpen" aria-controls="review-filters" @click="filtersOpen = !filtersOpen">
        <template #icon><filter-icon aria-hidden="true" /></template>
        {{ t("page.documentUx.filters") }}
      </n-button>
    </header>

    <div v-show="filtersOpen || (!lab && !loading && organizations.length)" id="review-filters" class="filters">
      <label v-if="!embedded">{{ t("page.activityReview.organization") }}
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
      {{ t(`page.activityReview.${error}`) }} <n-button v-if="retryAction" text @click="retryAction()">{{ t("common.retry") }}</n-button>
    </p>
    <p v-if="loading" class="state-message" role="status">{{ t("common.loading") }}</p>
    <p v-if="lab && !members.length && !loading && !error" class="state-message">{{ t("page.activityReview.empty") }}</p>

    <template v-if="lab && members.length">
      <section class="panel" aria-labelledby="review-heatmap">
        <header class="panel-head">
          <div>
            <h2 v-if="!projectTeamView" id="review-heatmap">{{ t("page.activityReview.heatmap") }}</h2>
            <p v-if="visiblePeriod" class="period"><calendar-icon aria-hidden="true" />{{ visiblePeriod }}</p>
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
            <n-button size="small" :aria-label="t('common.previous')" @click="selectPeriod(period, from, -1)"><template #icon><chevron-left-icon /></template></n-button>
            <n-button size="small" @click="selectPeriod(period, localDocumentDate(new Date()))">{{ t("page.activityReview.currentPeriod") }}</n-button>
            <n-button size="small" :aria-label="t('common.next')" @click="selectPeriod(period, from, 1)"><template #icon><chevron-right-icon /></template></n-button>
          </div>
        </div>
        <div v-if="period === 'custom'" class="filter-dates custom-dates">
          <label>{{ t("page.activityReview.from") }}<input v-model="from" type="date" :max="to || undefined" @change="refresh"></label>
          <label>{{ t("page.activityReview.to") }}<input v-model="to" type="date" :min="from || undefined" @change="refresh"></label>
        </div>
        <p id="review-legend" class="legend">{{ t(period === "year" ? "page.activityReview.yearLegend" : "page.activityReview.legend") }}</p>
        <div v-if="countsReady" class="calendar-scroll">
          <table :style="{ '--days': columns.length }" aria-labelledby="review-heatmap" aria-describedby="review-legend">
            <thead>
              <tr>
                <th scope="col">{{ t("page.activityReview.members") }}</th>
                <th v-for="day in columns" :key="day" scope="col" :title="day" :aria-label="day">
                  <template v-if="period === 'year'">{{ monthName.format(new Date(`${day}-01`)) }}</template>
                  <template v-else><span class="weekday">{{ weekday.format(new Date(day)) }}</span><span class="month-prefix">{{ day.slice(5, 8) }}</span>{{ day.slice(8) }}</template>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="m in shownMembers" :key="m.id">
                <th scope="row"><button type="button" class="member-name" @click="choose([m.id])">{{ m.label }}</button></th>
                <td v-for="day in columns" :key="day">
                  <button
                    type="button" class="cell" :data-level="Math.min(3, counts[`${m.id}/${day}`] || 0)"
                    :aria-label="`${m.label} · ${day} · ${counts[`${m.id}/${day}`] || 0}`"
                    :aria-pressed="cell?.member === m.id && cell.day === day" @click="openDay(m.id, day)"
                  >{{ counts[`${m.id}/${day}`] || '·' }}</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-if="countsReady && period === 'custom' && dateCount > 31" class="page-days">
          <n-button size="small" :aria-label="t('common.previous')" :disabled="offset === 0" @click="pageDays(-1)">
            <template #icon><chevron-left-icon aria-hidden="true" /></template>
          </n-button>
          <n-button size="small" :aria-label="t('common.next')" :disabled="offset + 31 >= dateCount" @click="pageDays(1)">
            <template #icon><chevron-right-icon aria-hidden="true" /></template>
          </n-button>
        </div>
        <section v-if="cell" class="day-detail" aria-labelledby="review-day">
          <div class="detail-head">
            <div>
              <h3 id="review-day">{{ t(period === "year" ? "page.activityReview.monthEvents" : "page.researchActivity.dayEvents") }}</h3>
              <p class="meta">{{ memberOptions.find(m => m.id === cell?.member)?.label }} · {{ cell.day }}</p>
            </div>
            <n-button v-if="period === 'year'" size="small" @click="selectPeriod('month', `${cell.day}-01`)">{{ t("page.activityReview.viewMonth") }}</n-button>
            <n-button v-if="aiEnabled" size="small" :disabled="loading" @click="reviewMember(cell.member)">
              {{ t("page.activityReview.reviewMember") }}
            </n-button>
          </div>
          <p v-if="detailLoading" class="meta" role="status">{{ t("common.loading") }}</p>
          <p v-if="detailFailed" class="error" role="alert">
            {{ t("page.activityReview.failed") }}
            <n-button text @click="openDay(cell.member, cell.day, !!details.length)">{{ t("common.retry") }}</n-button>
          </p>
          <p v-else-if="!detailLoading && !details.length" class="meta">{{ t("page.activityReview.empty") }}</p>
          <review-source-list v-if="details.length" :sources="details" :show-date="period === 'year'" />
          <n-button v-if="hasMore" size="small" @click="openDay(cell.member, cell.day, true)">{{ t("page.activityReview.more") }}</n-button>
        </section>
      </section>

      <section v-if="aiEnabled" class="panel assistant-panel" aria-labelledby="review-aira">
        <h2 id="review-aira" class="assistant-title"><sparkles-icon aria-hidden="true" />Aira</h2>
        <form class="question-box" @submit.prevent="submitQuestion">
          <n-input
            v-model:value="question" type="textarea" :autosize="{ minRows: 2, maxRows: 6 }"
            :disabled="loading" :maxlength="4000" :input-props="{ 'aria-label': t('page.activityReview.defaultQuestion') }"
            :placeholder="t('page.activityReview.defaultQuestion')"
          />
          <n-button v-if="question.trim()" size="small" text :disabled="loading" @click="ask(true)">
            {{ t("page.activityReview.interpretQuestion") }}
          </n-button>
          <n-button attr-type="submit" :disabled="loading || !dateCount || dateCount < 1" type="primary">
            {{ t(manualScope ? "page.activityReview.confirmScope" : "page.activityReview.analyze") }}
          </n-button>
        </form>
        <div v-if="report" class="report" aria-live="polite">
          <p class="meta">{{ t("page.activityReview.coverage", { count: report.reviewed, total: report.total }) }}</p>
          <p v-if="!report.findings.length">{{ t(report.total ? "page.activityReview.noFinding" : "page.activityReview.empty") }}</p>
          <div v-for="[key, group] in reportGroups" :key="key" class="report-group">
            <h3 v-if="!project">{{ group.title }}</h3>
            <ul>
              <li v-for="(f, i) in group.findings" :key="i">
                <strong>{{ t(`page.activityReview.${f.category || 'observation'}`) }}</strong>
                <aira-reply :source="f.text" />
                <review-source-list :sources="f.sources" show-date show-member />
              </li>
            </ul>
          </div>
        </div>
      </section>
    </template>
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
.head-text, .panel { min-width: 0; }
.scope-summary, .period, .meta, .legend, .source-list small { color: var(--aira-text-secondary); font-size: .8125rem; }
.review .scope-summary { display: flex; flex-wrap: wrap; align-items: baseline; gap: .1rem .45rem; margin-top: .3rem; }
.scope-summary span { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.scope-summary span + span::before { content: "/"; margin-inline-end: .45rem; color: #8a97a6; }
.filters, .panel { border: 1px solid #dae2ec; border-radius: .75rem; }
.filters { display: flex; flex-wrap: wrap; align-items: end; gap: .8rem; padding: 1rem; background: #f7f9fc; }
.filters label { display: grid; flex: 1 1 9rem; min-width: 0; gap: .3rem; font-size: .8125rem; color: var(--aira-text-secondary); }
.filter-dates { display: flex; flex: 2 1 18rem; gap: .8rem; min-width: 0; }
.filter-dates input { box-sizing: border-box; width: 100%; min-width: 0; height: 2.5rem; padding: 0 .6rem; border: 1px solid #cbd5e1; border-radius: .375rem; background: white; color: var(--aira-text-primary); font: inherit; }
.panel { padding: clamp(.9rem, 2.4vw, 1.5rem); background: white; }
.period, .scale, .assistant-title { display: flex; align-items: center; }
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
.member-name:hover, .report a:hover { text-decoration: underline; }
.cell { width: 100%; min-height: 2.5rem; padding: .25rem .1rem; border-radius: .375rem; font-weight: 550; cursor: pointer; }
[data-level="0"] { background: #eef2f5; color: #556576; }
[data-level="1"] { background: #cce8dd; color: #214c3f; }
[data-level="2"] { background: #84c4ac; color: #153e31; }
[data-level="3"] { background: #267359; color: white; }
.cell:hover, .cell[aria-pressed="true"] { box-shadow: inset 0 0 0 2px #204c5a; }
.review :is(button, a, input):focus-visible { outline: 2px solid #226cc1; outline-offset: 1px; }
.page-days { display: flex; justify-content: flex-end; gap: .4rem; margin-top: .6rem; }
.day-detail, .report { display: grid; gap: .75rem; border-top: 1px solid #e0e7ef; padding-top: 1rem; margin-top: 1rem; overflow-wrap: anywhere; }
.day-detail > .n-button { justify-self: start; }
.detail-head { flex-wrap: wrap; }
.report-group > ul { list-style: none; padding: 0; }
.assistant-title { gap: .5rem; }
.assistant-title svg { width: 1.4rem; height: 1.4rem; color: #286bb1; }
.question-box { display: grid; gap: .7rem; margin-top: .8rem; }
.question-box .n-button { justify-self: end; }
.report-group > ul > li { margin-top: .65rem; }
.state-message { padding: .65rem .9rem; border-radius: .5rem; background: #f5f8fb; }
.error { color: #9a3522; background: #fff4ed; }
@media (max-width: 600px) {
  .review { gap: .8rem; padding-inline: .5rem; }
  .panel { padding: .8rem; }
  table { --name-width: clamp(3.3rem, 14vw, 5rem); --day-width: 1.65rem; }
  .month-prefix { display: none; }
  th, td { padding-inline: .1rem; }
  .cell { min-height: 44px; }
  .filters { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .filters > label:nth-child(3) { grid-column: 1 / -1; }
  .filter-dates { grid-column: 1 / -1; }
  .panel-head { flex-wrap: wrap; }
}
</style>
