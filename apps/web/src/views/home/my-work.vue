<script setup lang="ts">
import PersonAvatar from "@/components/common/person-avatar.vue"
import { loadWorkPage, loadWorkProjects, type Period, type Scope, type WorkView } from "@/service/api/my-work"
import { useAuthStore } from "@/store/modules/auth"
import { useOrganizationModules } from "@/store/modules/organizationModules"
import { localDocumentDate } from "@/utils/documentBrowse"
import AssignedTask from "@/views/meetings/assigned-task.vue"
import { needsConfirmation } from "@/views/meetings/booking/recording"
import OrganizationRoom from "@/views/meetings/organization-room.vue"
import ActionPanel from "@/views/project-work/action-panel.vue"
import ActionStatus from "@/views/project-work/action-status.vue"
import { onDetachedUndo } from "@/views/project-work/completion"
import DependencyStatus from "@/views/project-work/dependency-status.vue"
import { useNow } from "@vueuse/core"
import CalendarIcon from "~icons/tabler/calendar-event"
import ClearIcon from "~icons/tabler/circle-check"
import MessageIcon from "~icons/tabler/message-circle"
import { useI18n } from "vue-i18n"
import WorkCalendar from "./components/work-calendar.vue"
import WorkHeader from "./components/work-header.vue"
import WorkReports from "./components/work-reports.vue"

const features = useOrganizationModules()
const { t, locale } = useI18n()
const now = useNow({ interval: 30000 })
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const view = computed<WorkView | "reports" | "calendar">(() => route.query.view === "calendar" || route.query.view === "reports" || route.query.view === "todos" || route.query.view === "shared" ? route.query.view : "meetings")
const disabled = computed(() => {
  if (route.query.room || route.query.task || view.value === "meetings" || view.value === "shared")
    return !features.allows("my-meetings")
  return view.value === "reports" && !features.allows("work-reports")
})
const scope = computed<Scope>(() => route.query.scope === "managed" || route.query.scope === "visible" ? route.query.scope : "mine")
const period = computed<Period>(() => {
  const value = route.query.period
  return value === "upcoming" || value === "past" || value === "undated" || value === "all"
    ? value
    : view.value === "shared" ? "all" : "upcoming"
})
const page = computed(() => Math.max(1, Math.min(1000000, Number.parseInt(String(route.query.page || 1), 10) || 1)))
const project = computed(() => view.value !== "shared" && typeof route.query.project === "string" ? route.query.project : undefined)
const result = ref<Awaited<ReturnType<typeof loadWorkPage>>>()
const projects = ref<{ name: string, id: string }[]>([])
const failed = ref(false)
const projectError = ref(false)
const retry = ref(0)
onDetachedUndo(() => {
  retry.value++
})
const active = ref<{ id: string, restricted: boolean }>()
const plans = ["all", "today", "review", "this", "next", "earlier", "later", "long", "unscheduled", "overdue", "closed"]
const focuses = computed(() => plans.map(value => ({ value, label: value === "today" || value === "review" ? t(`page.home.desk.${value}`) : t(`page.actions.${value === "all" ? "allPlans" : value}`) })))
const focus = computed(() => view.value === "todos" && plans.includes(String(route.query.focus)) ? String(route.query.focus) : "all")
const filtered = computed(() => scope.value !== "mine" || project.value || focus.value !== "all" || page.value > 1)
function sectionAt(index: number) {
  const row = result.value?.items[index]
  return row && "section" in row ? row.section : undefined
}
const scopes = computed(() => [
  { value: "mine", label: t(view.value === "meetings" ? "page.myWork.mineMeetings" : "page.myWork.mineTodos") },
  { value: "managed", label: t("page.myWork.managed") },
  { value: "visible", label: t("page.myWork.visible") },
])
const periods = computed(() => (["all", "upcoming", "past", "undated"] as const).map(value => ({ value, label: t(`page.myWork.${value}`) })))
function setFilter(key: string, value?: string | number | null) {
  const query = { ...route.query, page: undefined, [key]: value || undefined }
  if (key === "scope")
    delete query.project
  void router.push({ name: "my-work", query })
}
watch([view, () => auth.userInfo.id], () => {
  active.value = undefined
})
watch([scope, view, disabled, () => auth.userInfo.id, retry], async (_, __, onCleanup) => {
  let current = true
  onCleanup(() => {
    current = false
  })
  projects.value = []
  projectError.value = false
  if (disabled.value || view.value === "shared" || view.value === "reports" || view.value === "calendar")
    return
  try {
    const data = await loadWorkProjects(scope.value)
    if (current)
      projects.value = data.projects
  }
  catch {
    if (current)
      projectError.value = true
  }
}, { immediate: true })
watch([view, scope, period, project, focus, page, () => features.catalog?.revision, disabled, () => auth.userInfo.id, retry], async (_, __, onCleanup) => {
  let current = true
  onCleanup(() => {
    current = false
  })
  result.value = undefined
  failed.value = false
  if (disabled.value || view.value === "reports" || view.value === "calendar")
    return
  try {
    const data = await loadWorkPage(view.value, { focus: focus.value, scope: scope.value, period: period.value, project_id: project.value, page: page.value })
    if (current)
      result.value = data
  }
  catch {
    if (current)
      failed.value = true
  }
}, { immediate: true })
function statusLabel(kind: string, status: string) {
  if (kind === "followup")
    return t(`page.projectWork.states.${status}`)
  if (kind === "approval")
    return t("page.myWork.pending")
  const group = kind === "manual" ? "research.workItemStatus" : kind === "research" ? "research.taskStatus" : "projectWork.states"
  return t(`page.${group}.${status}`)
}
function kindLabel(kind: string) {
  if (kind === "followup")
    return t("page.meetingSpace.actions")
  return t(["approval", "manual", "research"].includes(kind) ? `page.myWork.${kind}` : `page.projectWork.kinds.${kind}`)
}
</script>

<template>
  <main v-if="disabled" class="my-work">
    <work-header :active="view === 'shared' ? 'meetings' : view" />
    <n-alert type="info" data-testid="module-unavailable">
      {{ t("moduleCenter.unavailable") }}
    </n-alert>
  </main>
  <organization-room v-else-if="typeof route.query.room === 'string'" :id="route.query.room" :key="route.query.room" />
  <div v-else-if="typeof route.query.task === 'string'" class="mx-auto max-w-4xl p-4">
    <router-link to="/my-work?view=todos">
      ← {{ t("page.myWork.todos") }}
    </router-link><assigned-task :id="route.query.task" :key="route.query.task" />
  </div>
  <main v-else class="my-work">
    <work-header :active="view === 'shared' ? 'meetings' : view" />
    <work-reports v-if="view === 'reports'" />
    <work-calendar v-else-if="view === 'calendar'" :key="auth.userInfo.id" />
    <template v-else>
      <div v-if="view !== 'todos'" class="meeting-actions">
        <nav :aria-label="t('workCenter.meetings')" class="meeting-tabs">
          <router-link v-for="tab in (['meetings', 'shared'] as const)" :key="tab" :to="{ name: 'my-work', query: { view: tab } }" :class="{ selected: view === tab }">
            {{ t(`page.myWork.${tab}`) }}
          </router-link>
        </nav>
        <div class="flex flex-wrap items-center gap-3">
          <router-link class="text-primary" to="/my-work?room=new">
            {{ t("page.booking.record") }}
          </router-link>
          <router-link class="rounded-lg bg-primary px-4 py-2 text-white" to="/my-work?room=new&amp;booking=1">
            {{ t("page.booking.schedule") }}
          </router-link>
        </div>
      </div>
      <div class="todo-filters mb-5 flex flex-wrap gap-2">
        <n-select v-if="view !== 'shared'" :value="scope" :options="scopes" class="max-w-full w-42" :aria-label="t('page.myWork.scope')" @update:value="setFilter('scope', $event)" />
        <n-select
          v-if="view !== 'shared'" :value="project || null" :options="projects" value-field="id" label-field="name" filterable clearable
          class="max-w-full w-60" :aria-label="t('page.myWork.projects')" :placeholder="t('page.myWork.projects')" @update:value="setFilter('project', $event)"
        />
        <n-select v-if="view === 'todos'" :value="focus" :options="focuses" class="max-w-full w-40" :aria-label="t('page.actions.plan')" @update:value="setFilter('focus', $event)" />
        <n-select v-if="view !== 'todos'" :value="period" :options="periods" class="max-w-full w-40" :aria-label="t('page.myWork.period')" @update:value="setFilter('period', $event)" />
      </div>
      <n-alert v-if="failed || projectError" type="error" class="mb-4">
        {{ t("page.myWork.error") }} <n-button text @click="retry++">
          {{ t("common.retry") }}
        </n-button>
      </n-alert>
      <n-skeleton v-if="!result && !failed" text :repeat="3" />
      <div v-if="result" aria-live="polite">
        <div v-if="!result.items.length && view === 'todos'" class="empty-todos" data-testid="work-empty">
          <clear-icon aria-hidden="true" />
          <strong>{{ t(filtered ? "page.myWork.emptyTodos" : "workCenter.empty") }}</strong>
          <router-link v-if="filtered" class="text-primary" to="/my-work?view=todos&amp;scope=mine&amp;period=all">
            {{ t("workCenter.reset") }}
          </router-link>
          <template v-else>
            <span>{{ t("workCenter.emptyHint") }}</span>
            <router-link class="text-primary" to="/activity-review">
              {{ t("workCenter.openReview") }} →
            </router-link>
          </template>
        </div>
        <p v-else-if="!result.items.length" class="aira-type-body aira-text-muted py-6">
          {{ t(view === 'shared' ? 'page.myWork.emptyShared' : view === 'meetings' ? 'page.myWork.emptyMeetings' : 'page.myWork.emptyTodos') }}
        </p>
        <ol v-else class="m-0 list-none p-0" :class="{ 'todo-list': view === 'todos' }">
          <li v-for="(entry, index) in result.items" :key="entry.href + entry.id" class="min-w-0">
            <h2 v-if="sectionAt(index) && sectionAt(index) !== sectionAt(index - 1)" class="queue-section">
              {{ t(`workCenter.${sectionAt(index)}`) }}
            </h2>
            <template v-if="'open_count' in entry">
              <div v-if="!index || !('day' in result.items[index - 1]!) || (result.items[index - 1] as { day: string | null }).day !== entry.day" class="mt-4 font-semibold">
                {{ entry.day || t("page.myWork.undated") }}
              </div>
              <div class="meeting-line my-1 border-l-2 border-gray-200 py-2 pl-4">
                <router-link :to="entry.href" class="break-words font-medium hover:underline">
                  {{ entry.title }}
                </router-link>
                <div class="aira-type-meta mt-1 flex flex-wrap items-center gap-x-2">
                  <time v-if="entry.at && entry.time_precision === 'datetime'" :datetime="entry.at">{{ new Date(entry.at).toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' }) }}</time>
                  <span>{{ entry.project }}</span>
                  <template v-if="needsConfirmation(entry, now.getTime())">
                    <span class="text-amber-800">{{ t("page.meetingPlan.awaiting") }}</span>
                    <router-link class="text-primary hover:underline" :to="`${entry.href}&tab=record`">{{ t("page.meetingPlan.backfill") }}</router-link>
                  </template>
                  <span v-else>{{ t(`page.meetings.${entry.status}`) }}</span>
                  <router-link v-if="entry.open_count" class="text-primary" :to="`${entry.href}#meeting-actions`">
                    {{ t("page.myWork.open", { count: entry.open_count }) }}
                  </router-link>
                </div>
              </div>
            </template>
            <article v-else class="todo">
              <div class="todo-head">
                <div>
                  <action-status class="status" :state="entry.status">
                    {{ statusLabel(entry.kind, entry.status) }}
                  </action-status>
                  <span v-if="entry.work_number" class="mr-1 text-sm text-gray-500 font-mono">#{{ entry.work_number }}</span><router-link :to="entry.href" class="font-semibold hover:underline">
                    {{ entry.title }}
                  </router-link>
                </div>
                <n-button v-if="!['manual', 'approval', 'research'].includes(entry.kind)" secondary type="primary" size="small" @click="active = { id: entry.id, restricted: entry.kind === 'followup' }">
                  <template #icon>
                    <message-icon />
                  </template>
                  {{ t("page.actions.follow") }}
                </n-button>
              </div>
              <div class="todo-meta aira-type-meta">
                <span>{{ entry.project ? `${entry.project} · ` : "" }}{{ kindLabel(entry.kind) }}</span>
                <span><person-avatar :name="entry.assignee || t('page.projectWork.unassigned')" :unassigned="!entry.assignee" />{{ entry.assignee ? t("page.myWork.assignee", { name: entry.assignee }) : t("page.projectWork.unassigned") }}</span>
                <span v-if="entry.plan_week || entry.long_term">{{ entry.long_term ? t("page.actions.long") : t("page.actions.weekOf", { date: entry.plan_week }) }}</span>
                <span v-if="entry.due" :class="{ 'text-red-700': focus !== 'closed' && entry.due < localDocumentDate() }">
                  <template v-if="focus !== 'closed' && entry.due < localDocumentDate()">{{ t("page.myWork.overdue") }} · </template>
                  {{ entry.due === localDocumentDate() ? t("page.myWork.today") : t("page.myWork.due", { day: entry.due }) }}
                </span>
              </div>
              <dependency-status v-if="entry.status !== 'done' && entry.status !== 'cancelled'" :items="entry.prerequisites" />
              <dependency-status v-if="entry.status !== 'done' && entry.status !== 'cancelled'" reverse :items="entry.dependents" />
              <router-link v-for="meeting in entry.meetings" :key="meeting.id" :to="meeting.href" class="meeting-ref text-sm text-primary hover:underline">
                <calendar-icon />{{ t(meeting.relation === 'created' ? 'page.myWork.created' : 'page.myWork.discussed') }} · {{ meeting.title }}
              </router-link>
            </article>
          </li>
        </ol>
        <div v-if="page > 1 || result.has_more" class="mt-5 flex items-center gap-3">
          <n-button :disabled="page <= 1" @click="setFilter('page', page - 1)">
            {{ t("common.previous") }}
          </n-button>
          <span>{{ t("page.myWork.page", { page }) }}</span>
          <n-button :disabled="!result.has_more" @click="setFilter('page', page + 1)">
            {{ t("common.next") }}
          </n-button>
        </div>
      </div>
      <action-panel v-if="active" :id="active.id" :key="active.id" :restricted="active.restricted" @saved="retry++" @close="active = undefined" />
    </template>
  </main>
</template>

<style scoped>
.my-work { width:100%; min-width:0; max-width:66rem; margin-inline:auto; padding:clamp(1rem, 3vw, 2rem) clamp(.75rem, 2vw, 1.5rem); color:var(--aira-text-primary); }
.my-work > header { margin-bottom:1rem; }
.meeting-actions { display:flex; justify-content:space-between; flex-wrap:wrap; align-items:center; gap:.8rem; margin-bottom:1rem; }
.meeting-tabs { display:flex; flex-wrap:wrap; gap:.15rem; background:#f0f4f9; border-radius:9px; padding:3px; }
.meeting-tabs a { padding:.45rem .7rem; color:#496281; border-radius:7px; font-size:.875rem; }
.meeting-tabs .selected { background:white; font-weight:600; color:#1656a3; box-shadow:0 1px 3px #1c3c6420; }
.queue-section { font-size:.875rem; padding:.6rem 1.1rem; margin:0; background:#f5f8fc; color:#415776; }
.empty-todos { display:flex; align-items:center; flex-direction:column; gap:.45rem; border:1px solid #dee6f0; border-radius:12px; padding:clamp(2rem,5vw,4rem) 1.2rem; text-align:center; color:#596c84; }
.empty-todos svg { color:#13836d; background:#eaf9f5; border-radius:50%; padding:.5rem; width:44px; height:44px; margin-bottom:.3rem; }
.empty-todos strong { font-size:1.05rem; color:#23384e; }
.empty-todos a { padding:.55rem; }
.meeting-line { overflow-wrap: anywhere; }
.todo-list { border:1px solid #dee6f0; border-radius:12px; overflow:hidden; }
.todo-list li + li { border-top:1px solid #e7edf5; }
.todo { padding:1rem 1.2rem; overflow-wrap:anywhere; }
.todo:hover { background:#f9fbfe; }
.todo-head, .todo-meta, .todo-meta > span, .meeting-ref { display:flex; align-items:center; gap:5px; }
.todo-head { justify-content:space-between; gap:.65rem; font-size:1rem; }
.todo-head > div { min-width:0; }
.todo-meta { flex-wrap:wrap; gap:.35rem 1rem; margin-top:.35rem; }
.todo-meta svg, .meeting-ref svg { flex:none; width:16px; height:16px; }
.meeting-ref { margin-top:.5rem; width:fit-content; }
.status { margin-right:.45rem; }
@media(max-width:640px) {
  .todo { padding:.8rem; }
  .todo-head { align-items:flex-start; }
  .todo-head button { min-height:38px; }
  .todo-filters { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); }
  .todo-filters :deep(.n-select) { width:100%; min-width:0; }
  .todo-filters :deep(.n-select:nth-child(2)) { grid-area:2 / 1 / auto / -1; }
  .meeting-tabs { width:100%; }
  .meeting-tabs a { flex:1 1 auto; text-align:center; }
}
@media(max-width:370px) {
  .todo-filters { grid-template-columns:minmax(0,1fr); }
}
</style>
