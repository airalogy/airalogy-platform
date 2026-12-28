<script setup lang="ts">
import type { ProjectPerson } from "@/service/api/project-people"
import type { ProjectWork, WorkState } from "@/service/api/project-work"
import PersonAvatar from "@/components/common/person-avatar.vue"
import { personOptions, usePersonUpdates } from "@/components/project/people"
import { templateError } from "@/service/api/document-templates"
import { listProjectPeople } from "@/service/api/project-people"
import { listProjectWork, projectWorkMembers, workSorts, workStates } from "@/service/api/project-work"
import { useAuthStore } from "@/store/modules/auth"
import { localDay } from "@/utils/workSchedule"
import CollectionFilters from "@/views/project/collection-filters.vue"
import CollectionHeader from "@/views/project/collection-header.vue"
import { useProjectInfoStore } from "@/views/project-protocols/hooks/useProjectInfoStore"
import DependencyStatus from "@/views/project-work/dependency-status.vue"
import { useNow } from "@vueuse/core"
import TimelineIcon from "~icons/tabler/calendar-week"
import BranchIcon from "~icons/tabler/git-branch"
import BoardIcon from "~icons/tabler/layout-kanban"
import ListIcon from "~icons/tabler/list"
import UsersIcon from "~icons/tabler/users"
import { useI18n } from "vue-i18n"
import ActionStatus from "./action-status.vue"
import { onDetachedUndo } from "./completion"
import WorkBoard from "./work-board.vue"
import WorkEditor from "./work-editor.vue"
import { dateFilter, type Preferences, preferencesKey, ranges, storedPreferences } from "./work-filters"
import WorkPlan from "./work-plan.vue"

const { projectInfo } = useProjectInfoStore()
const route = useRoute()
const tracking = ref("")
const router = useRouter()
const { t, locale } = useI18n()
const auth = useAuthStore()
const now = useNow({ interval: 60000 })
const today = computed(() => localDay(now.value))
const storageKey = computed(() => preferencesKey(auth.userInfo.id && String(auth.userInfo.id), projectInfo.value?.id))
const items = ref<ProjectWork[]>([])
const members = ref<{ id: string, name: string, avatar_url?: string | null }[]>([])
const total = ref(0)
const page = ref(1)
const q = ref("")
const mine = ref(false)
const personFilter = ref<string | null>(typeof route.query.who === "string" ? route.query.who : null)
const people = ref<ProjectPerson[]>([])
const appliedQuery = ref("")
const stateFilter = ref<Preferences["state"]>("active")
const preferredView = ref("list")
const sort = ref<Preferences["sort"]>("updated_desc")
const range = ref<Preferences["range"]>("allTime")
const start = ref(today.value)
const end = ref(today.value)
const dates = computed(() => dateFilter(sort.value, range.value, start.value, end.value, now.value))
const expanded = ref(false)
const temporaryOwner = ref(false)
const filtersOpen = ref(false)
usePersonUpdates(() => projectInfo.value?.id, people)
const ownerOptions = computed(() => personOptions(people.value, members.value))
const hasFilters = computed(() => Boolean(appliedQuery.value || mine.value || personFilter.value || stateFilter.value !== "all" || range.value !== "allTime" || sort.value !== "updated_desc"))
function remember() {
  if (!storageKey.value || !dates.value || (temporaryOwner.value && (route.query.scope === "assigned" || route.query.focusPerson)))
    return
  try {
    localStorage.setItem(storageKey.value, JSON.stringify({
      state: stateFilter.value,
      view: preferredView.value,
      sort: sort.value,
      mine: temporaryOwner.value ? storedPreferences(storageKey.value).mine : mine.value,
      person: temporaryOwner.value ? storedPreferences(storageKey.value).person : personFilter.value,
      range: range.value,
      start: start.value,
      end: end.value,
    } satisfies Preferences))
  }
  catch { /* Private browsing can disable local storage. */ }
}
const views = [
  { key: "list", label: "page.projectWork.views.list", icon: ListIcon },
  { key: "board", label: "page.projectWork.views.board", icon: BoardIcon },
  { key: "plan", label: "page.workPlanning.schedule", icon: TimelineIcon },
  { key: "dependencies", label: "page.projectWork.graphView", icon: BranchIcon },
  { key: "team", label: "page.projectWork.peopleView", icon: UsersIcon },
] as const
const stateOptions = computed(() => [
  { value: "all", label: t("page.projectWork.allStates") },
  { value: "active", label: t("page.projectWork.activeOnly") },
  ...workStates.map(value => ({ value, label: t(`page.projectWork.states.${value}`) })),
])
const filterSummary = computed(() => [
  stateOptions.value.find(option => option.value === stateFilter.value)?.label,
  mine.value ? t("page.projectWork.mine") : ownerOptions.value.find(option => option.value === personFilter.value)?.label,
  t(`page.projectWork.${sort.value}`),
  range.value === "custom" ? [start.value, end.value].join(" – ") : range.value !== "allTime" && t(`page.projectWork.${range.value}`),
].filter(Boolean).join(" · "))
const loading = ref(true)
const error = ref("")
const canWrite = ref(false)
const view = computed({
  get: () => views.some(v => v.key === route.query.view) ? String(route.query.view) : preferredView.value,
  set: (value) => {
    preferredView.value = value
    remember()
    void router.replace({ name: "project-work", params: route.params, query: { ...route.query, view: value === "list" ? undefined : value } })
  },
})
const showControls = computed(() => total.value > 0 || hasFilters.value || view.value !== "list")
const refreshKey = ref(0)
const showNew = ref(false)
const selectedId = computed(() =>
  typeof route.query.item === "string" ? route.query.item : undefined,
)
const active = computed(() =>
  items.value.filter(item => !["done", "cancelled"].includes(item.state)),
)
const groupHold = computed(() => view.value === "list" && !appliedQuery.value && ["active", "all"].includes(stateFilter.value))
const groups = computed(() => {
  const held = groupHold.value ? items.value.filter(item => item.state === "on_hold") : []
  return [
    { hold: false, rows: held.length ? items.value.filter(item => item.state !== "on_hold") : items.value },
    { hold: true, rows: held },
  ].filter(group => group.rows.length)
})
const byCreation = computed(() => sort.value.startsWith("created"))
const clock = (item: ProjectWork) => byCreation.value ? item.created_at : item.updated_at
const formatter = computed(() => new Intl.RelativeTimeFormat(locale.value, { numeric: "auto" }))
function relative(item: ProjectWork) {
  const seconds = Math.min(0, (Date.parse(clock(item)) - now.value.getTime()) / 1000)
  const span = Math.abs(seconds)
  const unit = span >= 86400 ? "day" : span >= 3600 ? "hour" : span >= 60 ? "minute" : "second"
  const time = formatter.value.format(Math.trunc(seconds / { day: 86400, hour: 3600, minute: 60, second: 1 }[unit]), unit)
  return t(byCreation.value ? "page.projectWork.createdAt" : "page.projectWork.updatedAt", { time })
}
function fullTime(item: ProjectWork) {
  return [t("page.projectWork.createdAt", { time: new Date(item.created_at).toLocaleString(locale.value) }), t("page.projectWork.updatedAt", { time: new Date(item.updated_at).toLocaleString(locale.value) })].join("\n")
}
function avatar(item: ProjectWork) {
  const uid = item.assignee_user_id || people.value.find(p => p.id === item.assignee_person_id)?.user_id
  return members.value.find(m => m.id === uid)?.avatar_url
}
function owner(item: ProjectWork) {
  return people.value.find(p => p.id === item.assignee_person_id)?.display_name || item.assignee_name
    || item.people_snapshot?.find(p => p.id === item.assignee_person_id)?.name
    || members.value.find(m => m.id === item.assignee_user_id)?.name
    || (item.assignee_user_id ? t("page.projectWork.formerMember") : t("page.projectWork.unassigned"))
}
// Resolve human references only through the project-scoped, authorized list.
watch([() => route.query.workNumber, () => projectInfo.value?.id], async ([number, projectId], _, onCleanup) => {
  if (!projectId || typeof number !== "string" || !/^[1-9]\d{0,9}$/.test(number))
    return
  let current = true
  onCleanup(() => {
    current = false
  })
  try {
    const result = await listProjectWork({ project_id: projectId, q: `#${number}` })
    if (!current)
      return
    const item = result.items.find(row => String(row.work_number) === number)
    if (!item) {
      q.value = `#${number}`
      search()
    }
    await router.replace({ name: "project-work", params: route.params, query: { item: item?.id } })
  }
  catch (err) {
    if (current)
      error.value = templateError(err, t("page.projectWork.failed"))
  }
}, { immediate: true })
let sequence = 0
async function load(): Promise<void> {
  const ticket = ++sequence
  const projectId = projectInfo.value?.id
  if (!dates.value) {
    loading.value = false
    return
  }
  if (!projectId) {
    loading.value = true
    return
  }
  loading.value = true
  error.value = ""
  try {
    const [result, team, contacts] = await Promise.all([
      listProjectWork({
        project_id: projectId,
        q: appliedQuery.value,
        mine: mine.value,
        person_id: personFilter.value?.startsWith("person:") ? personFilter.value.slice(7) : undefined,
        assignee_id: personFilter.value?.startsWith("user:") ? personFilter.value.slice(5) : undefined,
        state: workStates.includes(stateFilter.value as WorkState) ? stateFilter.value as WorkState : undefined,
        ...dates.value,
        group_hold: groupHold.value,
        active_only: stateFilter.value === "active",
        page: page.value,
        page_size: 100,
      }),
      projectWorkMembers(projectId),
      listProjectPeople(projectId),
    ])
    if (ticket !== sequence)
      return
    if (page.value > 1 && !result.items.length) {
      page.value = Math.max(1, Math.ceil(result.total / 100))
      return load()
    }
    refreshKey.value++
    items.value = result.items
    total.value = result.total
    canWrite.value = result.can_write
    members.value = team.members
    people.value = contacts.people
    // A former assignee must not leave a stale UUID filter in a saved view.
    if (personFilter.value && !temporaryOwner.value && !ownerOptions.value.some(o => o.value === personFilter.value)) {
      personFilter.value = null
      remember()
      return load()
    }
  }
  catch (err) {
    if (ticket === sequence)
      error.value = templateError(err, t("page.projectWork.failed"))
  }
  finally {
    if (ticket === sequence)
      loading.value = false
  }
}
onDetachedUndo(load)
watch(view, () => {
  page.value = 1
  void load()
})
watch(today, () => {
  if (["today", "week", "month"].includes(range.value))
    void load()
})
function search() {
  remember()
  expanded.value = false
  appliedQuery.value = q.value.trim()
  page.value = 1
  void load()
}
function toggleMine(checked: boolean) {
  mine.value = checked
  if (checked)
    personFilter.value = null
  updateOwner()
}
function updateOwner() {
  if (personFilter.value)
    mine.value = false
  temporaryOwner.value = false
  if (route.query.who || route.query.focusPerson)
    void router.replace({ name: "project-work", params: route.params, query: { ...route.query, who: undefined, scope: undefined, focusPerson: undefined } })
  search()
}
function clearFilters() {
  q.value = ""
  mine.value = false
  personFilter.value = null
  stateFilter.value = "all"
  range.value = "allTime"
  sort.value = "updated_desc"
  start.value = end.value = today.value
  updateOwner()
}
function open(id: string, follow = false) {
  tracking.value = follow ? id : ""
  void router.push({
    name: "project-work",
    params: route.params,
    query: { ...route.query, item: id, panel: follow ? "follow" : undefined },
  })
}
function close() {
  tracking.value = ""
  showNew.value = false
  void router.replace({
    name: "project-work",
    params: route.params,
    query: { ...route.query, item: undefined, panel: undefined, create: undefined, from: undefined, copy: undefined, protocol: undefined, version: undefined },
  })
}
function saved(id: string) {
  if (showNew.value) {
    showNew.value = false
    void router.replace({
      name: "project-work",
      params: route.params,
      query: { ...route.query, item: id, panel: undefined, create: undefined, from: undefined, copy: undefined, protocol: undefined, version: undefined },
    })
  }
  void load()
}
watch(
  [() => projectInfo.value?.id, () => auth.userInfo.id],
  () => {
    page.value = 1
    items.value = []
    members.value = []
    people.value = []
    tracking.value = ""
    q.value = appliedQuery.value = ""
    const saved = storedPreferences(storageKey.value)
    const fromDirectory = (route.query.scope === "assigned" && typeof route.query.who === "string") || typeof route.query.focusPerson === "string"
    stateFilter.value = fromDirectory ? "all" : saved.state
    preferredView.value = saved.view
    sort.value = saved.sort
    range.value = fromDirectory ? "allTime" : saved.range
    start.value = saved.start
    end.value = saved.end
    filtersOpen.value = false
    expanded.value = false
    temporaryOwner.value = fromDirectory || typeof route.query.who === "string"
    personFilter.value = typeof route.query.who === "string" ? route.query.who : fromDirectory ? null : saved.person
    mine.value = !fromDirectory && !personFilter.value && saved.mine
    total.value = 0
    canWrite.value = false
    showNew.value = false
    void load()
  },
  { immediate: true },
)
watch([() => route.query.create, canWrite], ([create, allowed]) => {
  if (create === "1" && allowed && !selectedId.value)
    showNew.value = true
}, { immediate: true })
onBeforeUnmount(() => sequence++)
</script>

<template>
  <section class="min-w-0 space-y-4" data-testid="project-work">
    <collection-header :title="t('page.projectWork.title')" :count="!loading && !error && showControls ? total : undefined">
      <n-button v-if="canWrite && showControls" type="primary" data-testid="work-new" @click="showNew = true">
        <template #icon><n-icon><icon-tabler-plus /></n-icon></template>
        {{ t("page.projectWork.new") }}
      </n-button>
    </collection-header>
    <n-alert v-if="error" type="error">
      {{ error }}<n-button @click="load">
        {{ t("page.projectWork.reload") }}
      </n-button>
    </n-alert>
    <template v-if="showControls">
      <div class="view-line">
        <n-radio-group v-model:value="view" class="issue-views" :aria-label="t('page.projectWork.view')">
          <n-radio-button v-for="mode in views" :key="mode.key" :value="mode.key" :data-testid="`issue-view-${mode.key}`">
            <span class="view-label"><component :is="mode.icon" aria-hidden="true" />{{ t(mode.label) }}</span>
          </n-radio-button>
        </n-radio-group>
        <div v-if="!loading && !error && (view === 'list' || view === 'board')" class="issue-counts">
          <span v-if="stateFilter === 'all' || total > 100">{{ t("page.projectWork.inProgressCount", { count: active.length }) }}</span>
          <span v-if="items.some(item => item.state === 'blocked')" class="blocked-count">
            {{ t("page.projectWork.blockedCount", { count: items.filter(item => item.state === 'blocked').length }) }}
          </span>
        </div>
      </div>
      <collection-filters v-model="q" class="issue-filters" :class="{ folded: !filtersOpen && !!dates }" :maxlength="255" clear-id="work-clear-filters" :placeholder="t('page.projectWork.search')" :filtered="hasFilters" :loading="loading" @search="search" @clear="clearFilters">
        <n-select
          v-model:value="stateFilter"
          :options="stateOptions"
          :aria-label="t('page.projectWork.state')"
          data-testid="work-state-filter"
          @update:value="search"
        />
        <n-select v-model:value="personFilter" :options="ownerOptions" :placeholder="t('page.projectWork.assignee')" filterable clearable data-testid="work-assignee-filter" :aria-label="t('page.projectWork.assignee')" @update:value="updateOwner" />
        <template #extra>
          <button type="button" class="filter-switch" data-testid="work-filter-switch" :aria-expanded="filtersOpen || !dates" :disabled="!dates" @click="filtersOpen = !filtersOpen">
            <icon-tabler-adjustments-horizontal aria-hidden="true" />
            {{ t("page.projectWork.filters") }}
            <span>{{ filterSummary }}</span>
            <icon-tabler-chevron-down :class="{ 'rotate-180': filtersOpen || !dates }" aria-hidden="true" />
          </button>
          <div class="time-filters">
            <label>{{ t("page.projectWork.sort") }}
              <select v-model="sort" data-testid="work-sort" @change="search">
                <option v-for="key in workSorts" :key="key" :value="key">{{ t(`page.projectWork.${key}`) }}</option>
              </select>
            </label>
            <label>{{ t(sort === 'due' ? "page.projectWork.dueDate" : byCreation ? "page.projectWork.created" : "page.projectWork.updated") }}
              <select v-model="range" data-testid="work-range" @change="search">
                <option v-for="key in ranges" :key="key" :value="key">{{ t(`page.projectWork.${key}`) }}</option>
              </select>
            </label>
            <span v-if="range === 'custom'" class="date-range">
              <input v-model="start" :aria-label="t('page.projectWork.dateStart')" type="date" :max="end" @change="search">
              <span>–</span>
              <input v-model="end" :aria-label="t('page.projectWork.dateEnd')" type="date" :min="start" @change="search">
            </span>
            <span v-if="!dates" role="alert">{{ t("page.projectWork.badDates") }}</span>
          </div>
          <n-checkbox :checked="mine" @update:checked="toggleMine">{{ t("page.projectWork.mine") }}</n-checkbox>
        </template>
      </collection-filters>
    </template>
    <n-spin v-if="dates" :show="loading" class="min-h-64">
      <work-plan v-if="projectInfo && ['plan', 'team', 'dependencies'].includes(view)" :key="projectInfo.id" :project-id="projectInfo.id" :dates="dates" :team="view === 'team'" :graph="view === 'dependencies'" :q="appliedQuery" :state="stateFilter" :mine="mine" :person="personFilter" :members="members" :people="people" :can-write="canWrite" :refresh-key="refreshKey" @open="open" @saved="load" />
      <div
        v-else-if="!items.length && !loading && !error"
        class="work-empty"
        data-testid="work-empty"
      >
        <div class="work-empty-icon" aria-hidden="true">
          <n-icon :size="26">
            <icon-tabler-clipboard-list />
          </n-icon>
        </div>
        <h2 class="m-0 text-lg font-semibold">
          {{ t(hasFilters ? "page.projectWork.noMatches" : "page.projectWork.empty") }}
        </h2>
        <p class="mb-6 mt-2 max-w-sm text-sm text-gray-500 leading-relaxed">
          {{ t(hasFilters ? "page.projectWork.noMatchesHint" : canWrite ? "page.projectWork.emptyHint" : "page.projectWork.emptyReadOnlyHint") }}
        </p>
        <n-button v-if="hasFilters" @click="clearFilters">
          {{ t("page.projectWork.clearFilters") }}
        </n-button>
        <n-button v-else-if="canWrite" type="primary" data-testid="work-new" @click="showNew = true">
          <template #icon>
            <n-icon><icon-tabler-plus /></n-icon>
          </template>{{
            t("page.projectWork.new")
          }}
        </n-button>
      </div>
      <div v-else-if="view === 'list'" class="issue-list">
        <template v-for="group in groups" :key="String(group.hold)">
          <button v-if="group.hold" type="button" class="hold-label" :aria-expanded="expanded" data-testid="work-held" @click="expanded = !expanded">
            <icon-tabler-chevron-right :class="{ 'rotate-90': expanded }" />{{ t("page.projectWork.held", { count: group.rows.length }) }}
          </button>
          <template v-if="!group.hold || expanded">
            <div v-for="item in group.rows" :key="item.id" class="work-entry">
              <button type="button" class="work-row" @click="open(item.id)">
                <span class="issue-title">
                  <span v-if="item.work_number" class="issue-number">#{{ item.work_number }}</span>
                  <strong>{{ item.title }}</strong>
                </span>
                <span class="issue-meta">
                  <span>{{ t(`page.projectWork.kinds.${item.kind}`) }}</span>
                  <span v-if="item.blocker && item.state === 'blocked'" class="blocked-count">{{ item.blocker }}</span>
                  <span v-else-if="item.next_step" class="step-summary">{{ item.next_step }}</span>
                  <dependency-status v-if="item.state !== 'done' && item.state !== 'cancelled'" compact :items="item.prerequisites" />
                </span>
                <n-tooltip :delay="0">
                  <template #trigger>
                    <time class="issue-time" :datetime="clock(item)" :aria-label="fullTime(item)">{{ relative(item) }}</time>
                  </template>
                  <span class="whitespace-pre-line">{{ fullTime(item) }}</span>
                </n-tooltip>
                <span class="issue-owner">
                  <span :title="owner(item)"><person-avatar :name="owner(item)" :src="avatar(item)" :unassigned="!item.assignee_user_id && !item.assignee_person_id" /><span class="owner-name">{{ owner(item) }}</span></span>
                  <span v-if="item.plan_week || item.long_term">
                    {{ item.long_term ? t("page.actions.long") : t("page.actions.weekOf", { date: item.plan_week }) }}
                  </span>
                  <time v-if="item.planned_end" :datetime="item.planned_end">{{ item.planned_end }}</time>
                </span>
                <action-status :state="item.state" />
              </button>
              <n-button size="small" type="primary" secondary @click="open(item.id, true)">{{ t("page.actions.follow") }}</n-button>
            </div>
          </template>
        </template>
      </div>
      <work-board
        v-else-if="view === 'board' && projectInfo"
        :key="projectInfo.id"
        :project-id="projectInfo.id"
        :items="items"
        :loading="loading"
        :can-write="canWrite"
        :owner="owner"
        :avatar="avatar"
        @open="open"
        @saved="load"
      />
    </n-spin>
    <n-pagination
      :page-slot="5"
      v-if="dates && total > 100 && (view === 'list' || view === 'board')"
      v-model:page="page"
      :page-size="100"
      :item-count="total"
      @update:page="load"
    />
    <work-editor
      v-if="(showNew || selectedId) && projectInfo"
      :key="selectedId || 'new'"
      :item-id="selectedId"
      :follow-on-open="!!selectedId && tracking === selectedId"
      :project-id="projectInfo.id"
      :project-name="projectInfo.name"
      :lab-id="projectInfo.lab_id"
      :items="items"
      :people="people"
      @close="close"
      @saved="saved"
    />
  </section>
</template>

<style scoped>
.filter-switch, .view-line > .issue-counts:not(:has(span)) { display: none; }
.issue-filters :deep(.collection-search) { flex-basis: max(44%, 270px); }
.issue-filters :deep(.collection-selects:has(> :nth-child(2))) { flex: 1 1 40%; max-width: none; }
.issue-filters :deep(.n-checkbox) { margin-inline-start: auto; }
.time-filters, .time-filters label, .date-range, .hold-label { display: flex; align-items: center; gap: 8px; }
.time-filters { flex-wrap: wrap; gap: 8px 18px; color: #52627c; font-size: 13px; }
.time-filters select, .date-range input { min-width: 0; background: #f6f8fc; color: #273a54; padding: 5px 8px; border: 1px solid transparent; border-radius: 6px; cursor: pointer; font: inherit; }
.time-filters select:hover, .date-range input:hover { border-color: #b4c4da; }
.date-range { max-width: 100%; }
.time-filters [role=alert] { color: #ac2828; }
.hold-label { width: 100%; padding: 12px 16px; background: #f8fafc; color: #586981; font-weight: 500; text-align: left; border-radius: 0 0 12px 12px; }
.hold-label:first-child { border-radius: 12px; }
.hold-label:hover { color: #145fca; }
.hold-label:not(:first-child) { border-top: 1px solid #e9edf3; }
.work-empty {
  display: flex;
  min-height: 280px;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  border: 1px solid #e5e7eb;
  border-radius: 12px;
  padding: 40px 24px;
  background: white;
  text-align: center;
}
.work-empty-icon {
  display: grid;
  width: 52px;
  height: 52px;
  margin-bottom: 16px;
  place-items: center;
  border-radius: 50%;
  background: #f3f4f6;
  color: #6b7280;
}
.view-line, .issue-counts, .view-label, .issue-title, .issue-meta, .issue-owner > span {
  display: flex;
  align-items: center;
  gap: 8px;
}
.view-line { flex-wrap: wrap; justify-content: space-between; }
.issue-counts, .issue-number, .issue-owner, .issue-meta, .issue-time { color: #64748b; font-size: .86rem; }
.issue-counts { gap: 14px; }
.blocked-count { color: #995400; }
.view-line .issue-views { display: flex; max-width: 100%; height: auto; overflow-x: auto; overflow-y: hidden; white-space: nowrap; }
.issue-views > :deep(*) { flex-shrink: 0; }
.issue-views :deep(.n-radio-button) { display: inline-flex; align-items: center; justify-content: center; }
.view-label { line-height: 1.4; }
.view-label svg { width: 16px; height: 16px; }
.issue-list { border: 1px solid #e0e6ef; border-radius: 12px; container: issues / inline-size; }
.work-entry { display: flex; gap: 14px; align-items: center; padding: 0 16px; }
.work-entry:first-child { border-radius: 12px 12px 0 0; }
.work-entry:last-child { border-radius: 0 0 12px 12px; }
.work-entry:only-child { border-radius: 12px; }
.work-entry + .work-entry { border-top: 1px solid #e9edf3; }
.work-entry:hover, .work-entry:focus-within { background: #f6f9ff; }
.work-row {
  display: grid;
  grid-template-areas:
    "title stamp owner status"
    "meta  stamp owner status";
  grid-template-columns: minmax(0, 1fr) 10rem 7.5rem 5.25rem;
  gap: 4px 16px;
  align-items: center;
  flex: 1;
  min-width: 0;
  padding: 15px 0;
  text-align: left;
  overflow-wrap: anywhere;
}
.work-row:focus-visible { outline: 2px solid #1677ff; outline-offset: 2px; }
.work-row:hover strong { color: #165bb7; }
.work-row .action-status { grid-area: status; justify-self: start; white-space: nowrap; }
.issue-title { grid-area: title; align-self: end; align-items: baseline; color: #202e45; line-height: 1.5; }
.issue-number { font-variant-numeric: tabular-nums; flex: none; }
.issue-meta { grid-area: meta; align-self: start; min-width: 0; }
.issue-meta > :first-child { flex: none; }
.issue-meta > :is(.step-summary, .blocked-count) { border-left: 1px solid #ccd6e3; padding-left: 8px; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.issue-time { grid-area: stamp; justify-self: start; cursor: help; font-variant-numeric: tabular-nums; }
.issue-owner { grid-area: owner; display: grid; gap: 4px; min-width: 0; justify-self: start; max-width: 100%; }
.issue-owner > span { width: fit-content; max-width: 100%; min-width: 0; }
.owner-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
@container issues (max-width: 800px) {
  .work-row {
    grid-template-areas:
      "title title owner status"
      "meta  stamp owner status";
    grid-template-columns: minmax(0, 1fr) 9rem 6.5rem 5.25rem;
    column-gap: 12px;
  }
}
@container issues (max-width: 620px) {
  .work-entry { gap: 8px; padding: 0 10px; }
  .work-row {
    grid-template-areas:
      "title title title"
      "meta  stamp stamp"
      "owner owner status";
    grid-template-columns: auto minmax(0, 1fr) auto;
    gap: 6px 8px;
  }
  .issue-meta > :is(.step-summary, .blocked-count) { display: none; }
  .issue-time, .work-row .action-status { justify-self: end; text-align: right; }
  .issue-owner { display: flex; flex-wrap: wrap; gap: 3px 6px; }
}
@media (max-width: 680px) {
  .issue-filters { gap: 8px 14px; }
  .issue-filters :deep(.collection-search) { flex-basis: 100%; }
  .issue-filters :deep(.collection-selects:has(> :nth-child(2))) { order: 2; flex-basis: 100%; }
  .issue-filters :deep(.n-checkbox) { order: 4; margin-inline-start: 0; }
  .issue-filters :deep([data-testid="work-clear-filters"]) { order: 5; margin-inline-start: auto; min-height: 36px; }
  .issue-filters.folded :deep(.collection-selects), .issue-filters.folded :deep(.n-checkbox),
  .issue-filters.folded :deep([data-testid="work-clear-filters"]), .folded .time-filters { display: none; }
  .filter-switch { display: flex; flex: 1 1 100%; min-width: 0; min-height: 42px; align-items: center; gap: 7px; font-size: 13px; color: #175eb4; padding: 6px 10px; border-radius: 8px; background: #f3f7fe; white-space: nowrap; }
  .filter-switch span { min-width: 0; flex: 1; text-align: right; text-overflow: ellipsis; overflow: hidden; color: #4d6380; }
  .filter-switch svg { flex: none; font-size: 16px; }
  .time-filters { order: 3; width: 100%; }
  .work-entry > .n-button { min-height: 36px; }
}
@media (max-width: 560px) {
  .time-filters { gap: 6px; }
  .time-filters label { flex: 1 1 120px; min-width: 0; flex-direction: column; align-items: stretch; gap: 4px; }
  .time-filters select { min-height: 40px; width: 100%; }
  .date-range { width: 100%; }
  .date-range input { flex: 1; }
  .issue-views { width: 100%; }
  .issue-views :deep(.n-radio-button) { flex-grow: 1; padding-inline: 5px; }
  .view-label { gap: 4px; }
  .view-label svg { display: none; }
}
</style>
