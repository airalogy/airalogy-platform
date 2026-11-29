<script setup lang="ts">
import type { Choice, Member, Organization, ReviewReport, ReviewSource, ReviewWindow } from "@/service/api/activity-review"
import { useAiraSkillHandoff } from "@/composables/useAiraSceneSkills"
import { reviewApi } from "@/service/api/activity-review"
import { organizationUid } from "@/service/request/organization"
import { useAuthStore } from "@/store/modules/auth"
import { defaultHeatmap } from "@/utils/aira-chat-actions"
import { documentTimeZone, localDocumentDate, queryText } from "@/utils/documentBrowse"
import { useI18n } from "vue-i18n"

const auth = useAuthStore()
const handoff = useAiraSkillHandoff()
const aiEnabled = ref(false)
const route = useRoute()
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
const dateCount = computed(() => Math.round((Date.parse(to.value) - Date.parse(from.value)) / 86400000) + 1)
const days = computed(() => Array.from({ length: Math.min(31, Math.max(0, dateCount.value - offset.value)) }, (_, i) => {
  return new Date(Date.parse(from.value) + (i + offset.value) * 86400000).toISOString().slice(0, 10)
}))
const current = (): ReviewWindow => ({ lab_id: lab.value, project_id: project.value, members: selected.value.length ? [...selected.value] : null, date_from: from.value, date_to: to.value, time_zone: documentTimeZone() })
function reset() {
  requests.abort()
  requests = new AbortController()
  detailRequest?.abort()
  detailLoading.value = false
  detailFailed.value = false
  retryAction.value = undefined
  countsReady.value = false
  cell.value = undefined
  details.value = []
  hasMore.value = false
  report.value = undefined
  error.value = ""
  counts.value = {}
  offset.value = 0
  loading.value = false
  return ++generation
}
function fail(id: number, detail = "failed", retry?: () => unknown) {
  if (id === generation) {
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
      counts.value = Object.fromEntries(rows.map(r => [`${r.member_id}/${r.day}`, r.count]))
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
    const orgScope = await reviewApi.scope({ lab_id: labId, project_id: null }, requests.signal)
    if (id !== generation)
      return
    projects.value = orgScope.projects
    if (projectUid && !projectId) {
      const match = orgScope.projects.find(item => item.uid === projectUid)
      if (!match)
        return fail(id, "unavailable")
      project.value = projectId = match.id
    }
    const scope = projectId ? await reviewApi.scope({ lab_id: labId, project_id: projectId }, requests.signal) : orgScope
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
  members.value = []
  projects.value = []
  organizations.value = []
  selected.value = []
  lab.value = ""
  project.value = null
  manager.value = false
  aiEnabled.value = false
  const today = new Date()
  to.value = localDocumentDate(today)
  today.setDate(today.getDate() - 6)
  from.value = localDocumentDate(today)
  const calendarRequest = handoff.take("activity-heatmap")
  question.value = calendarRequest ?? handoff.take("activity-review") ?? ""
  if (calendarRequest !== undefined && defaultHeatmap(calendarRequest))
    question.value = ""
  pendingQuestion.value = question.value ? (calendarRequest === undefined ? "review" : "heatmap") : undefined
  manualScope.value = false
  loading.value = true
  try {
    const options = await reviewApi.organizations(requests.signal)
    if (id !== generation)
      return
    organizations.value = options
    const target = queryText(route.query.lab)
    const uid = queryText(route.query.org) || organizationUid.value
    const active = target ? options.find(o => o.id === target) : uid ? options.find(o => o.uid === uid) : (options.length === 1 ? options[0] : undefined)
    if (active) {
      const member = queryText(route.query.member)
      await changeScope(active.id, queryText(route.query.project) || null, member ? [member] : undefined, route.query.team === "1", queryText(route.query.projectUid))
    }
    else {
      loading.value = false
      if (target || uid || !options.length)
        fail(id, "unavailable")
    }
  }
  catch { fail(id, "failed", start) }
}
watch([() => auth.userInfo.id, () => route.fullPath, () => handoff.revision], () => {
  if (route.name === "activity-review")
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
    const data = await reviewApi.detail({ ...current(), members: [member], date_from: day, date_to: day }, details.value.length, signal)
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
  report.value = undefined
  error.value = ""
  retryAction.value = undefined
  loading.value = true
  try {
    if (interpret) {
      const params = await reviewApi.interpret(current(), prompt, locale.value, requests.signal)
      if (id !== generation)
        return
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
    const target = selected.value.length === 1 ? selected.value[0] : undefined
    if (!target)
      return fail(id, "selectMember")
    loading.value = true
    const data = await reviewApi.analyze({ ...current(), members: [target] }, prompt, locale.value, requests.signal)
    if (id === generation)
      report.value = data
  }
  catch (err) {
    const status = (err as { response?: { status?: number } }).response?.status
    if (id !== generation)
      return
    if (status === 422 && interpret) {
      manualScope.value = !calendarOnly
      fail(id, calendarOnly ? "selectCalendar" : "selectScope")
    }
    else {
      fail(id, "analysisFailed", () => ask(interpret, prompt, calendarOnly))
    }
  }
  finally {
    if (id === generation)
      loading.value = false
  }
}
function submitQuestion() {
  if (!loading.value)
    void ask(!!question.value.trim() && !manualScope.value)
}
watch(question, () => {
  manualScope.value = false
}, { flush: "sync" })
</script>

<template>
  <main class="review mx-auto max-w-6xl p-4 sm:p-6">
    <h1 class="aira-type-page-title">
      {{ t("page.activityReview.title") }}
    </h1>
    <div class="filters">
      <label>{{ t("page.activityReview.organization") }}
        <n-select :value="lab || null" :options="organizationOptions" value-field="id" @update:value="changeScope($event, null, undefined, route.query.team === '1')" />
      </label>
      <label v-if="lab">{{ t("page.activityReview.project") }}
        <n-select :value="project" clearable filterable :options="projectOptions" value-field="id" :placeholder="t('page.activityReview.wholeOrg')" @update:value="changeScope(lab, $event)" />
      </label>
      <label v-if="manager">{{ t("page.activityReview.members") }}
        <n-select data-testid="activity-review-members" :value="selected" multiple filterable clearable :options="memberOptions" value-field="id" :placeholder="t('page.activityReview.all')" @update:value="choose" />
      </label>
      <label>{{ t("page.activityReview.from") }} <input v-model="from" type="date" @change="refresh"></label>
      <label>{{ t("page.activityReview.to") }} <input v-model="to" type="date" @change="refresh"></label>
    </div>
    <p v-if="error" role="alert">
      {{ t(`page.activityReview.${error}`) }} <n-button v-if="retryAction" text @click="retryAction()">
        {{ t("common.retry") }}
      </n-button>
    </p>
    <p v-if="loading" role="status">
      {{ t("common.loading") }}
    </p>
    <template v-if="lab && members.length">
      <p>{{ t("page.activityReview.legend") }}</p>
      <div v-if="countsReady" class="overflow-x-auto">
        <table>
          <thead>
            <tr>
              <th scope="col">
                {{ t("page.activityReview.members") }}
              </th><th v-for="day in days" :key="day" scope="col" :title="day">
                {{ day.slice(5) }}
              </th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="m in shownMembers" :key="m.id">
              <th scope="row">
                <button type="button" @click="choose([m.id])">
                  {{ m.label }}
                </button>
              </th>
              <td v-for="day in days" :key="day">
                <button type="button" class="cell" :data-level="Math.min(3, counts[`${m.id}/${day}`] || 0)" :aria-label="`${m.label} · ${day} · ${counts[`${m.id}/${day}`] || 0}`" @click="openDay(m.id, day)">
                  {{ counts[`${m.id}/${day}`] || '·' }}
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="dateCount > 31" class="flex gap-2">
        <n-button :disabled="offset === 0" @click="offset = Math.max(0, offset - 31)">
          ←
        </n-button>
        <n-button :disabled="offset + 31 >= dateCount" @click="offset += 31">
          →
        </n-button>
      </div>
      <section v-if="cell">
        <h2>{{ memberOptions.find(m => m.id === cell?.member)?.label }} · {{ cell.day }}</h2>
        <p v-if="detailLoading" role="status">
          {{ t("common.loading") }}
        </p>
        <p v-if="detailFailed" role="alert">
          {{ t("page.activityReview.failed") }}
          <n-button text @click="openDay(cell.member, cell.day, !!details.length)">
            {{ t("common.retry") }}
          </n-button>
        </p>
        <p v-else-if="!detailLoading && !details.length">
          {{ t("page.activityReview.empty") }}
        </p>
        <ul>
          <li v-for="s in details" :key="s.kind + s.identity">
            <router-link :to="s.href">
              {{ s.project }} · {{ s.title }}
            </router-link> · {{ t(`page.activityReview.${s.relation}`) }}
          </li>
        </ul>
        <n-button v-if="hasMore" @click="openDay(cell.member, cell.day, true)">
          {{ t("page.activityReview.more") }}
        </n-button>
        <n-button v-if="aiEnabled" :disabled="loading" @click="reviewMember(cell.member)">
          {{ t("page.activityReview.reviewMember") }}
        </n-button>
      </section>
      <section v-if="aiEnabled">
        <h2>AIra</h2>
        <form @submit.prevent="submitQuestion">
          <n-input v-model:value="question" type="textarea" :disabled="loading" :maxlength="4000" :placeholder="t('page.activityReview.defaultQuestion')" />
          <n-button attr-type="submit" :disabled="loading || !dateCount || dateCount < 1" type="primary">
            {{ t(manualScope ? "page.activityReview.confirmScope" : "page.activityReview.analyze") }}
          </n-button>
        </form>
        <div v-if="report" aria-live="polite">
          <p>{{ t("page.activityReview.coverage", { count: report.reviewed, total: report.total }) }}</p>
          <p v-if="!report.findings.length">
            {{ t(report.total ? "page.activityReview.noFinding" : "page.activityReview.empty") }}
          </p>
          <div v-for="[key, group] in reportGroups" :key="key">
            <h3 v-if="!project">{{ group.title }}</h3>
            <ul>
              <li v-for="(f, i) in group.findings" :key="i">
                <p><strong>{{ t(`page.activityReview.${f.category || 'observation'}`) }}</strong> · {{ f.text }}</p>
                <router-link v-for="s in f.sources" :key="s.kind + s.identity" class="mr-3" :to="s.href">
                  {{ s.day }} · {{ s.project }} · {{ s.title }}
                </router-link>
              </li>
            </ul>
          </div>
        </div>
      </section>
    </template>
  </main>
</template>

<style scoped>
.filters { display: flex; flex-wrap: wrap; gap: .75rem; align-items: end; }
label { display: grid; gap: .25rem; min-width: 9rem; }
input { border: 1px solid #aaa; padding: .3rem; border-radius: .25rem; }
table { border-spacing: 3px; border-collapse: separate; font-size: .8rem; }
th, td { text-align: center; white-space: nowrap; }
th:first-child { text-align: start; }
.cell { min-width: 2.6rem; padding: .3rem; border-radius: .25rem; background: #eef2f2; color: #334444; }
.cell[data-level="1"] { background: #b8daca; }
.cell[data-level="2"] { background: #69ad91; color: #102f24; }
.cell[data-level="3"] { background: #286b54; color: white; }
.review a { color: var(--primary-color, #167052); text-decoration: underline; }
form { display: grid; gap: .5rem; justify-items: start; }
section { margin-top: 1rem; }
</style>
