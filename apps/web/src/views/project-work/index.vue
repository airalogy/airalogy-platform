<script setup lang="ts">
import type { ProjectPerson } from "@/service/api/project-people"
import type { ProjectWork, WorkState } from "@/service/api/project-work"
import { templateError } from "@/service/api/document-templates"
import { listProjectPeople } from "@/service/api/project-people"
import { listProjectWork, projectWorkMembers, workStates } from "@/service/api/project-work"
import CollectionFilters from "@/views/project/collection-filters.vue"
import CollectionHeader from "@/views/project/collection-header.vue"
import { useProjectInfoStore } from "@/views/project-protocols/hooks/useProjectInfoStore"
import TimelineIcon from "~icons/tabler/calendar-week"
import BoardIcon from "~icons/tabler/layout-kanban"
import ListIcon from "~icons/tabler/list"
import UsersIcon from "~icons/tabler/users"
import { useI18n } from "vue-i18n"
import ActionPanel from "./action-panel.vue"
import ActionStatus from "./action-status.vue"
import WorkBoard from "./work-board.vue"
import WorkEditor from "./work-editor.vue"
import WorkPlan from "./work-plan.vue"

const { projectInfo } = useProjectInfoStore()
const route = useRoute()
const tracking = ref("")
const router = useRouter()
const { t } = useI18n()
const items = ref<ProjectWork[]>([])
const members = ref<{ id: string, name: string }[]>([])
const total = ref(0)
const page = ref(1)
const q = ref("")
const mine = ref(false)
const personFilter = ref<string | null>(typeof route.query.who === "string" ? route.query.who : null)
const people = ref<ProjectPerson[]>([])
const appliedQuery = ref("")
const stateFilter = ref<WorkState | "all" | "active">("all")
const hasFilters = computed(() => Boolean(appliedQuery.value || mine.value || personFilter.value || stateFilter.value !== "all"))
const views = [
  { key: "list", label: "page.projectWork.views.list", icon: ListIcon },
  { key: "board", label: "page.projectWork.views.board", icon: BoardIcon },
  { key: "plan", label: "page.workPlanning.schedule", icon: TimelineIcon },
  { key: "team", label: "page.projectWork.peopleView", icon: UsersIcon },
] as const
const stateOptions = computed(() => [
  { value: "all", label: t("page.projectWork.allStates") },
  { value: "active", label: t("page.projectWork.activeOnly") },
  ...workStates.map(value => ({ value, label: t(`page.projectWork.states.${value}`) })),
])
const loading = ref(true)
const error = ref("")
const canWrite = ref(false)
const view = computed({
  get: () => ["board", "plan", "team"].includes(String(route.query.view)) ? String(route.query.view) : "list",
  set: (value) => { void router.replace({ name: "project-work", params: route.params, query: { ...route.query, view: value === "list" ? undefined : value } }) },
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
function owner(item: ProjectWork) {
  return item.assignee_name || people.value.find(p => p.id === item.assignee_person_id)?.display_name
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
async function load() {
  const ticket = ++sequence
  const projectId = projectInfo.value?.id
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
        active_only: stateFilter.value === "active",
        page: page.value,
        page_size: 100,
      }),
      projectWorkMembers(projectId),
      listProjectPeople(projectId),
    ])
    if (ticket !== sequence)
      return
    refreshKey.value++
    items.value = result.items
    total.value = result.total
    canWrite.value = result.can_write
    members.value = team.members
    people.value = contacts.people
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
function search() {
  appliedQuery.value = q.value.trim()
  page.value = 1
  void load()
}
function clearFilters() {
  q.value = ""
  mine.value = false
  personFilter.value = null
  stateFilter.value = "all"
  search()
}
function open(id: string) {
  void router.push({
    name: "project-work",
    params: route.params,
    query: { ...route.query, item: id },
  })
}
function close() {
  showNew.value = false
  void router.replace({
    name: "project-work",
    params: route.params,
    query: { ...route.query, item: undefined, create: undefined, from: undefined, copy: undefined, protocol: undefined, version: undefined },
  })
}
function saved(id: string) {
  if (showNew.value) {
    showNew.value = false
    void router.replace({
      name: "project-work",
      params: route.params,
      query: { ...route.query, item: id, create: undefined, from: undefined, copy: undefined, protocol: undefined, version: undefined },
    })
  }
  void load()
}
watch(
  () => projectInfo.value?.id,
  () => {
    page.value = 1
    items.value = []
    members.value = []
    people.value = []
    tracking.value = ""
    q.value = appliedQuery.value = ""
    stateFilter.value = "all"
    mine.value = false
    personFilter.value = typeof route.query.who === "string" ? route.query.who : null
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
          <span>{{ t("page.projectWork.inProgressCount", { count: active.length }) }}</span>
          <span v-if="items.some(item => item.state === 'blocked')" class="blocked-count">
            {{ t("page.projectWork.blockedCount", { count: items.filter(item => item.state === 'blocked').length }) }}
          </span>
        </div>
      </div>
      <collection-filters v-model="q" :maxlength="255" clear-id="work-clear-filters" :placeholder="t('page.projectWork.search')" :filtered="hasFilters" :loading="loading" @search="search" @clear="clearFilters">
        <n-select
          v-model:value="stateFilter"
          :options="stateOptions"
          :aria-label="t('page.projectWork.state')"
          data-testid="work-state-filter"
          @update:value="search"
        />
        <n-select v-model:value="personFilter" :options="[...people.map(p => ({ value: p.user_id ? `user:${p.user_id}` : `person:${p.id}`, label: `${p.display_name || p.name}${p.organization ? ` · ${p.organization}` : ''}` })), ...members.filter(m => !people.some(p => p.user_id === m.id)).map(m => ({ value: `user:${m.id}`, label: m.name }))]" :placeholder="t('page.projectWork.assignee')" filterable clearable :aria-label="t('page.projectWork.assignee')" @update:value="search" />
        <template #extra>
          <n-checkbox v-model:checked="mine" @update:checked="search">{{ t("page.projectWork.mine") }}</n-checkbox>
        </template>
      </collection-filters>
    </template>
    <n-spin :show="loading" class="min-h-64">
      <work-plan v-if="projectInfo && (view === 'plan' || view === 'team')" :key="projectInfo.id" :project-id="projectInfo.id" :team="view === 'team'" :q="appliedQuery" :state="stateFilter" :mine="mine" :person="personFilter" :members="members" :people="people" :can-write="canWrite" :refresh-key="refreshKey" @open="open" @saved="load" />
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
        <div v-for="item in items" :key="item.id" class="work-entry">
          <button type="button" class="work-row" @click="open(item.id)">
            <span class="issue-copy">
              <span class="issue-title">
                <span v-if="item.work_number" class="issue-number">#{{ item.work_number }}</span>
                <strong>{{ item.title }}</strong>
              </span>
              <span class="issue-meta">
                <span>{{ t(`page.projectWork.kinds.${item.kind}`) }}</span>
                <span v-if="item.blocker && item.state === 'blocked'" class="blocked-count">{{ item.blocker }}</span>
                <span v-else-if="item.next_step">{{ item.next_step }}</span>
              </span>
            </span>
            <span class="issue-owner">
              <span><icon-tabler-user aria-hidden="true" />{{ owner(item) }}</span>
              <span v-if="item.plan_week || item.long_term">
                {{ item.long_term ? t("page.actions.long") : t("page.actions.weekOf", { date: item.plan_week }) }}
              </span>
              <time v-if="item.planned_end" :datetime="item.planned_end">{{ item.planned_end }}</time>
            </span>
            <action-status :state="item.state" />
          </button>
          <n-button size="small" type="primary" secondary @click="tracking = item.id">{{ t("page.actions.follow") }}</n-button>
        </div>
      </div>
      <work-board
        v-else-if="view === 'board' && projectInfo"
        :key="projectInfo.id"
        :project-id="projectInfo.id"
        :items="items"
        :loading="loading"
        :can-write="canWrite"
        :owner="owner"
        @open="open"
        @saved="load"
      />
    </n-spin>
    <n-pagination
      :page-slot="5"
      v-if="total > 100 && (view === 'list' || view === 'board')"
      v-model:page="page"
      :page-size="100"
      :item-count="total"
      @update:page="load"
    />
    <action-panel v-if="tracking" :id="tracking" :key="tracking" @close="tracking = ''" @saved="load()" />
    <work-editor
      v-if="(showNew || selectedId) && projectInfo"
      :key="selectedId || 'new'"
      :item-id="selectedId"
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
.issue-counts, .issue-number, .issue-owner, .issue-meta { color: #64748b; font-size: .86rem; }
.issue-counts { gap: 14px; }
.blocked-count { color: #995400; }
.issue-views { max-width: 100%; }
.view-label svg { width: 16px; height: 16px; }
.issue-list { border: 1px solid #e0e6ef; border-radius: 12px; container: issues / inline-size; }
.work-entry { display: flex; gap: 14px; align-items: center; padding: 0 16px; }
.work-entry:first-child { border-radius: 12px 12px 0 0; }
.work-entry:last-child { border-radius: 0 0 12px 12px; }
.work-entry:only-child { border-radius: 12px; }
.work-entry + .work-entry { border-top: 1px solid #e9edf3; }
.work-entry:hover, .work-entry:focus-within { background: #f6f9ff; }
.work-row { display: grid; grid-template-columns: minmax(0,1fr) minmax(100px, 22%) 82px; gap: 14px; align-items: center; min-width: 0; flex: 1; padding: 15px 0; text-align: left; overflow-wrap: anywhere; }
.work-row:focus-visible { outline: 2px solid #1677ff; outline-offset: 2px; }
.work-row:hover strong { color: #165bb7; }
.work-row .action-status { justify-self: start; white-space: nowrap; }
.issue-title { align-items: baseline; color: #202e45; line-height: 1.5; }
.issue-number { font-variant-numeric: tabular-nums; flex: none; }
.issue-meta { margin-top: 4px; }
.issue-meta > :first-child { flex: none; }
.issue-meta > :nth-child(2) { border-left: 1px solid #ccd6e3; padding-left: 8px; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.issue-owner { display: grid; gap: 4px; }
.issue-owner svg { flex: none; }
@container issues (max-width: 570px) {
  .work-entry { gap: 8px; padding: 0 10px; }
  .work-row { grid-template-columns: minmax(0,1fr) auto; gap: 8px; }
  .issue-copy { grid-column: 1 / -1; }
  .issue-owner { display: flex; flex-wrap: wrap; gap: 6px; }
}
@container issues (max-width: 338px) {
  .work-row { grid-template-columns: minmax(0, 1fr); }
  .issue-owner { row-gap: 3px; }
}
@media (max-width: 560px) {
  .issue-views { width: 100%; display: flex; }
  .issue-views :deep(.n-radio-button) { flex: 1; justify-content: center; padding-inline: 5px; }
  .issue-views :deep(.n-radio-button__label) { width: 100%; padding-inline: 0; }
  .view-label { gap: 4px; justify-content: center; }
  .view-label svg { display: none; }
}
</style>
