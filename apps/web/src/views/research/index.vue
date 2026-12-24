<template>
  <div class="research-page" :class="inProject ? 'project-automation space-y-4' : 'py-8'">
    <collection-header
      :title="inProject ? $t('page.research.projectTitle') : $t('page.research.title')"
      :count="activeView === 'tasks' && !loading && !loadError && (totalCount || filtered) ? totalCount : undefined"
    >
      <n-button quaternary circle :loading="loading" :aria-label="$t('page.research.refresh')" :title="$t('page.research.refresh')" @click="loadCurrentView">
        <template #icon><n-icon><icon-tabler-refresh /></n-icon></template>
      </n-button>
      <n-button v-if="activeView === 'tasks' && features.enabled('automation') && instance.aiEnabled" secondary type="primary" :disabled="projectContextPending" @click="taskCreator?.openAiraBrief('')">
        <template #icon><n-icon><icon-tabler-sparkles /></n-icon></template>
        {{ $t("page.research.createWithAira") }}
      </n-button>
      <create-research-task-modal
        v-if="activeView === 'tasks' && features.enabled('automation')"
        ref="taskCreator"
        :project="projectContext"
        :context-loading="projectContextPending"
        @created="openTask"
      />
    </collection-header>

    <div v-if="projectContext" class="automation-tools">
      <router-link :to="{ name: 'project-workflows', params: route.params }" class="automation-workflows">
        <n-icon><icon-tabler-hierarchy /></n-icon>{{ $t("page.workflowDefinitions.title") }}
      </router-link>
      <research-executor-bindings :project="projectContext" />
      <research-autonomy-policy :project="projectContext" />
    </div>
    <p v-else-if="!inProject" class="aira-type-body aira-text-secondary mt-2">
      {{ $t("page.research.description") }}
    </p>

    <n-alert v-if="loadError" type="error" class="mt-5" :title="$t('page.research.loadError')">
      <n-button size="small" class="mt-2" @click="loadCurrentView">
        {{ $t("common.retry") }}
      </n-button>
    </n-alert>

    <n-tabs
      v-if="!inProject"
      :value="activeView"
      type="line"
      animated
      class="mt-6"
      @update:value="handleViewChange"
    >
      <n-tab name="tasks">
        {{ $t("page.research.tasks") }}
      </n-tab>
      <n-tab name="work-items">
        {{ $t("page.research.workItems") }}
        <n-badge v-if="workItemCount" :value="workItemCount" :max="99" class="ml-1" />
      </n-tab>
      <n-tab name="approvals">
        {{ $t("page.research.approvals") }}
        <n-badge v-if="approvalCount" :value="approvalCount" :max="99" class="ml-1" />
      </n-tab>
      <n-tab name="notifications">
        {{ $t("page.research.notifications") }}
        <n-badge v-if="notificationCount" :value="notificationCount" :max="99" class="ml-1" />
      </n-tab>
    </n-tabs>

    <collection-filters
      v-if="activeView === 'tasks' && (totalCount > 0 || filtered)"
      v-model="keyword"
      clear-id="research-clear-filters"
      :maxlength="200"
      :filtered="filtered"
      :loading="loading"
      :placeholder="$t('page.research.searchTasks')"
      :class="{ 'mt-4': !inProject }"
      @search="search"
      @clear="resetFilters"
    >
      <n-select
        v-model:value="statusFilter"
        :aria-label="$t('page.research.searchState')"
        :options="statusOptions"
        data-testid="research-status-filter"
        @update:value="search"
      />
    </collection-filters>
    <n-spin :show="loading" class="min-h-60" :class="{ 'mt-4': !inProject }">
      <template v-if="activeView === 'tasks'">
        <div v-if="tasks.length" class="automation-list">
          <button v-for="task in tasks" :key="task.id" type="button" class="automation-row" data-testid="research-task-row" @click="openTask(task)">
            <span class="automation-title">
              <strong>{{ task.title }}</strong>
              <n-tag :type="statusType(task.status)" size="small">{{ taskStatusLabel(task.status) }}</n-tag>
            </span>
            <span v-if="task.goal && task.goal !== task.title" class="automation-goal line-clamp-2">{{ task.goal }}</span>
            <span class="automation-meta">
              <span v-if="!inProject">{{ projectPath(task.lab.name, task.project.name) }}</span>
              <span v-if="task.owner"><icon-tabler-user aria-hidden="true" />{{ task.owner.name || task.owner.username }}</span>
              <span v-if="task.latest_run"><icon-tabler-activity aria-hidden="true" />{{ runStatusLabel(task.latest_run.status) }}</span>
              <span v-if="task.open_work_items" class="automation-attention">{{ $t("page.research.openWorkCount", { count: task.open_work_items }) }}</span>
              <span v-if="task.pending_approvals" class="automation-attention">{{ $t("page.research.pendingApprovals") }} · {{ task.pending_approvals }}</span>
              <n-time class="automation-time" :time="new Date(task.updated_at)" type="relative" />
            </span>
          </button>
        </div>
        <n-empty v-else-if="!loading && !loadError && filtered" class="research-empty" :description="$t('page.research.noMatches')" />
        <section v-else-if="!loading && !loadError" class="automation-start" data-testid="research-empty">
          <h2>{{ $t("page.research.noTasks") }}</h2>
          <p>{{ $t("page.research.automationHint") }}</p>
          <ol>
            <li v-for="step in steps" :key="step.title">
              <component :is="step.icon" aria-hidden="true" />
              <div><strong>{{ $t(step.title) }}</strong><p>{{ $t(step.hint) }}</p></div>
            </li>
          </ol>
        </section>
      </template>

      <template v-else-if="activeView === 'work-items'">
        <div v-if="workItems.length" class="space-y-4">
          <article v-for="item in workItems" :key="item.id" class="research-card">
            <div class="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
              <div class="min-w-0 flex-1">
                <div class="flex flex-wrap items-center gap-2">
                  <n-tag :type="workItemType(item.status)" round size="small">
                    {{ workItemStatusLabel(item.status) }}
                  </n-tag>
                  <span class="aira-type-meta">
                    {{ projectPath(item.lab.name, item.project.name) }}
                  </span>
                </div>
                <button type="button" class="mt-2 text-left" @click="openWorkItem(item.id)">
                  <h2 class="aira-type-card-title mb-0 hover:text-primary">
                    {{ item.action.title }}
                  </h2>
                </button>
                <p class="aira-type-body aira-text-secondary mb-0 mt-2 whitespace-pre-wrap">
                  {{ item.instructions || item.task.goal }}
                </p>
                <div class="aira-type-meta mt-3">
                  {{ $t("page.research.partOfTask") }} · {{ item.task.title }}
                  <template v-if="item.due_at">
                    · {{ $t("page.research.due") }} <n-time :time="new Date(item.due_at)" />
                  </template>
                </div>
              </div>
              <div class="flex shrink-0 flex-wrap gap-2">
                <n-button secondary @click="openTaskById(item.task.id)">
                  {{ $t("page.research.viewTask") }}
                </n-button>
                <n-button
                  v-if="canExecute(item)"
                  type="primary"
                  :loading="startingId === item.id"
                  @click="executeWorkItem(item)"
                >
                  {{ item.action.kind === "protocol_run" ? $t("page.research.executeProtocol") : $t("page.research.completeHumanWork") }}
                </n-button>
              </div>
            </div>
          </article>
        </div>
        <n-empty v-else-if="!loading" class="research-empty" :description="$t('page.research.noWorkItems')" />
      </template>

      <template v-else-if="activeView === 'approvals'">
        <div v-if="approvals.length" class="space-y-4">
          <article v-for="approval in approvals" :key="approval.id" class="research-card">
            <div class="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
              <div class="min-w-0 flex-1">
                <div class="flex flex-wrap items-center gap-2">
                  <n-tag type="warning" round size="small">
                    {{ $t("page.research.approvalPending") }}
                  </n-tag>
                  <span class="aira-type-meta">
                    {{ projectPath(approval.lab.name, approval.project.name) }}
                  </span>
                </div>
                <button type="button" class="mt-2 text-left" @click="openTaskById(approval.task.id)">
                  <h2 class="aira-type-card-title mb-0 hover:text-primary">
                    {{ approval.action.title }}
                  </h2>
                </button>
                <p class="aira-type-body aira-text-secondary mb-0 mt-2 whitespace-pre-wrap">
                  {{ approval.action.description || approval.reason }}
                </p>
                <research-action-impact :action="approval.action" />
                <div class="aira-type-meta mt-3 flex flex-wrap gap-x-4 gap-y-1">
                  <span>{{ $t("page.research.partOfTask") }} · {{ approval.task.title }}</span>
                  <span v-if="approval.action.protocol">
                    {{ approval.action.protocol.name }} · v{{ approval.action.protocol.version }}
                  </span>
                  <span><n-time :time="new Date(approval.requested_at)" type="relative" /></span>
                </div>
              </div>
              <div class="flex shrink-0 flex-wrap gap-2">
                <n-button secondary @click="openTaskById(approval.task.id)">
                  {{ $t("page.research.viewTask") }}
                </n-button>
                <research-approval-actions
                  :approval="approval"
                  :action-revision="approval.action.revision"
                  @decided="loadCurrentView"
                />
              </div>
            </div>
          </article>
        </div>
        <n-empty v-else-if="!loading" class="research-empty" :description="$t('page.research.noApprovals')" />
      </template>

      <template v-else>
        <div v-if="notifications.length" class="space-y-4">
          <article
            v-for="notification in notifications"
            :key="notification.id"
            class="research-card"
            :class="{ 'research-card--unread': !notification.read_at }"
          >
            <div class="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
              <div class="min-w-0 flex-1">
                <div class="flex flex-wrap items-center gap-2">
                  <n-tag :type="notification.kind === 'approval_requested' ? 'warning' : 'info'" round size="small">
                    {{ notificationKindLabel(notification.kind) }}
                  </n-tag>
                  <span v-if="!notification.read_at" class="notification-unread-dot" />
                  <span class="aira-type-meta">
                    {{ projectPath(notification.lab.name, notification.project.name) }}
                  </span>
                </div>
                <button type="button" class="mt-2 text-left" @click="openNotification(notification)">
                  <h2 class="aira-type-card-title mb-0 hover:text-primary">
                    {{ notification.message || notification.title }}
                  </h2>
                </button>
                <div class="aira-type-meta mt-3 flex flex-wrap items-center gap-x-4 gap-y-1">
                  <span>{{ $t("page.research.partOfTask") }} · {{ notification.task.title }}</span>
                  <span><n-time :time="new Date(notification.created_at)" type="relative" /></span>
                  <span v-for="delivery in notification.deliveries" :key="delivery.id">
                    {{ $t("page.research.emailDelivery") }} · {{ deliveryStatusLabel(delivery.status) }}
                    <template v-if="delivery.destination"> · {{ delivery.destination }}</template>
                  </span>
                </div>
                <n-alert
                  v-if="notification.deliveries.some(delivery => delivery.status === 'failed')"
                  type="warning"
                  class="mt-3"
                >
                  {{ $t("page.research.emailDeliveryFailedHint") }}
                </n-alert>
              </div>
              <n-button type="primary" secondary @click="openNotification(notification)">
                {{ $t("page.research.reviewAttention") }}
              </n-button>
            </div>
          </article>
        </div>
        <n-empty v-else-if="!loading" class="research-empty" :description="$t('page.research.noNotifications')" />
      </template>
    </n-spin>

    <div v-if="totalCount > pageSize" class="mt-6 flex justify-end">
      <n-pagination
        v-model:page="page"
        :page-size="pageSize"
        :page-slot="5"
        :item-count="totalCount"
        @update:page="loadCurrentView"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import type {
  HumanWorkItemStatus,
  ResearchApprovalDetail,
  ResearchNotification,
  ResearchRunStatus,
  ResearchTaskDetail,
  ResearchTaskStatus,
  ResearchTaskSummary,
  ResearchWorkItemDetail,
} from "@/service/api/research-tasks"
import type { TagProps } from "naive-ui"
import { useAiraSkillHandoff } from "@/composables/useAiraSceneSkills"
import { useProjectLabels } from "@/composables/useProjectLabels"
import {
  fetchResearchApprovals,
  fetchResearchNotifications,
  fetchResearchTasks,
  fetchResearchWorkItems,
  readResearchNotification,
  startResearchWorkItem,
} from "@/service/api/research-tasks"
import { useInstanceStore } from "@/store/modules/instance"
import { useOrganizationModules } from "@/store/modules/organizationModules"
import CollectionFilters from "@/views/project/collection-filters.vue"
import CollectionHeader from "@/views/project/collection-header.vue"
import { useOrProvideProjectInfoStore } from "@/views/project-protocols/hooks/useProjectInfoStore"
import { $t } from "@airalogy/shared/locales"
import ReviewIcon from "~icons/tabler/file-check"
import PlanIcon from "~icons/tabler/git-branch"
import GoalIcon from "~icons/tabler/target"
import { useTemplateRef } from "vue"
import { useRoute, useRouter } from "vue-router"
import CreateResearchTaskModal from "./components/create-research-task-modal.vue"
import ResearchActionImpact from "./components/research-action-impact.vue"
import ResearchApprovalActions from "./components/research-approval-actions.vue"
import ResearchAutonomyPolicy from "./components/research-autonomy-policy.vue"
import ResearchExecutorBindings from "./components/research-executor-bindings.vue"

const features = useOrganizationModules()
const steps = [
  { title: "page.research.setupGoal", hint: "page.research.setupGoalHint", icon: GoalIcon },
  { title: "page.research.setupPlan", hint: "page.research.setupPlanHint", icon: PlanIcon },
  { title: "page.research.setupReview", hint: "page.research.setupReviewHint", icon: ReviewIcon },
] as const
const keyword = ref("")
const appliedKeyword = ref("")
const statusFilter = ref<ResearchTaskStatus | "all">("all")
const statuses: ResearchTaskStatus[] = ["draft", "active", "paused", "review_required", "completed", "failed", "cancelled"]
const filtered = computed(() => Boolean(appliedKeyword.value || statusFilter.value !== "all"))
const statusOptions = computed(() => [
  { value: "all", label: $t("page.projectWork.allStates") },
  ...statuses.map(value => ({ value, label: taskStatusLabel(value) })),
])
const { projectPath } = useProjectLabels()
const route = useRoute()
const router = useRouter()
const loading = ref(true)
const loadError = ref(false)
const tasks = ref<ResearchTaskSummary[]>([])
const workItems = ref<ResearchWorkItemDetail[]>([])
const approvals = ref<ResearchApprovalDetail[]>([])
const notifications = ref<ResearchNotification[]>([])
const workItemCount = ref(0)
const approvalCount = ref(0)
const notificationCount = ref(0)
const totalCount = ref(0)
const page = ref(1)
const pageSize = 20
const startingId = ref("")
const { projectInfo } = useOrProvideProjectInfoStore(null)
// The Project route must never open a context-free task dialog while its
// asynchronous context is still loading (or failed to load).
const inProject = computed(() => route.name === "project-research")
const projectContext = computed(() => {
  const info = projectInfo.value
  return inProject.value && info?.uid === route.params.projectUid
    && (!route.params.labUid || route.params.labUid === info?.lab_uid)
    ? info
    : null
})
const projectContextPending = computed(() => inProject.value && (loading.value || !projectContext.value))

const taskCreator = useTemplateRef("taskCreator")
const handoff = useAiraSkillHandoff()
const instance = useInstanceStore()
watch([taskCreator, projectContextPending, () => instance.aiEnabled, () => route.fullPath, () => handoff.revision], () => {
  if (!taskCreator.value || projectContextPending.value || !instance.aiEnabled)
    return
  const question = handoff.take("research-task-draft")
  if (question !== undefined)
    taskCreator.value.openAiraBrief(question)
}, { flush: "post" })

const activeView = computed<"tasks" | "work-items" | "approvals" | "notifications">(() => {
  if (route.name === "research-work-items")
    return "work-items"
  if (route.name === "research-approvals")
    return "approvals"
  if (route.name === "research-notifications")
    return "notifications"
  return "tasks"
})

function search() {
  appliedKeyword.value = keyword.value.trim()
  page.value = 1
  void loadCurrentView()
}

function resetFilters() {
  keyword.value = ""
  statusFilter.value = "all"
  search()
}

let sequence = 0
async function loadCurrentView() {
  const ticket = ++sequence
  loading.value = true
  loadError.value = false
  try {
    if (inProject.value && !projectContext.value) {
      return
    }
    if (activeView.value === "tasks") {
      const result = await fetchResearchTasks({
        q: appliedKeyword.value || undefined,
        status: statusFilter.value === "all" ? undefined : [statusFilter.value],
        projectId: projectContext.value ? String(projectContext.value.id) : undefined,
        page: page.value,
        pageSize,
      })
      if (ticket !== sequence)
        return
      tasks.value = result.tasks
      totalCount.value = result.total_count
      if (!projectContext.value) {
        const [assigned, pending, attention] = await Promise.all([
          fetchResearchWorkItems({ page: 1, pageSize: 1 }),
          fetchResearchApprovals({ page: 1, pageSize: 1 }),
          fetchResearchNotifications({ unreadOnly: true, page: 1, pageSize: 1 }),
        ])
        workItemCount.value = assigned.total_count
        approvalCount.value = pending.total_count
        notificationCount.value = attention.unread_count
      }
    }
    else if (activeView.value === "work-items") {
      const result = await fetchResearchWorkItems({ page: page.value, pageSize })
      workItems.value = result.work_items
      totalCount.value = result.total_count
      workItemCount.value = result.total_count
      const [pending, attention] = await Promise.all([
        fetchResearchApprovals({ page: 1, pageSize: 1 }),
        fetchResearchNotifications({ unreadOnly: true, page: 1, pageSize: 1 }),
      ])
      approvalCount.value = pending.total_count
      notificationCount.value = attention.unread_count
    }
    else if (activeView.value === "approvals") {
      const result = await fetchResearchApprovals({ page: page.value, pageSize })
      approvals.value = result.approvals
      totalCount.value = result.total_count
      approvalCount.value = result.total_count
      const [assigned, attention] = await Promise.all([
        fetchResearchWorkItems({ page: 1, pageSize: 1 }),
        fetchResearchNotifications({ unreadOnly: true, page: 1, pageSize: 1 }),
      ])
      workItemCount.value = assigned.total_count
      notificationCount.value = attention.unread_count
    }
    else {
      const result = await fetchResearchNotifications({ page: page.value, pageSize })
      notifications.value = result.notifications
      totalCount.value = result.total_count
      notificationCount.value = result.unread_count
      const [assigned, pending] = await Promise.all([
        fetchResearchWorkItems({ page: 1, pageSize: 1 }),
        fetchResearchApprovals({ page: 1, pageSize: 1 }),
      ])
      workItemCount.value = assigned.total_count
      approvalCount.value = pending.total_count
    }
  }
  catch {
    if (ticket === sequence) {
      tasks.value = []
      loadError.value = true
    }
  }
  finally {
    if (ticket === sequence)
      loading.value = false
  }
}

function handleViewChange(view: "tasks" | "work-items" | "approvals" | "notifications") {
  page.value = 1
  const name = view === "tasks"
    ? "research-tasks"
    : view === "work-items"
      ? "research-work-items"
      : view === "approvals"
        ? "research-approvals"
        : "research-notifications"
  void router.push({ name })
}

function openTask(task: ResearchTaskSummary | ResearchTaskDetail) {
  openTaskById(task.id)
}

function openTaskById(taskId: string) {
  void router.push({ name: "research-task-detail", params: { taskId } })
}

function openWorkItem(workItemId: string) {
  void router.push({ name: "research-work-item-detail", params: { workItemId } })
}

async function openNotification(notification: ResearchNotification) {
  if (!notification.read_at) {
    const updated = await readResearchNotification(notification.id)
    notification.read_at = updated.read_at
    notificationCount.value = Math.max(0, notificationCount.value - 1)
  }
  await router.push(notification.target_path || { name: "research-task-detail", params: { taskId: notification.task_id } })
}

function notificationKindLabel(kind: ResearchNotification["kind"]) {
  if (kind === "approval_requested")
    return $t("page.research.notificationApproval")
  if (kind === "work_item_review_requested")
    return $t("page.research.notificationReview")
  return $t("page.research.notificationWorkItem")
}

function deliveryStatusLabel(status: ResearchNotification["deliveries"][number]["status"]) {
  return $t(`page.research.deliveryStatus.${status}` as I18n.I18nKey)
}

function canExecute(item: ResearchWorkItemDetail) {
  if (item.action.kind === "human_work_item")
    return item.permissions.can_submit || item.permissions.can_review || item.status === "submitted"
  return Boolean(item.action.protocol && ["open", "in_progress", "changes_requested"].includes(item.status))
}

async function executeWorkItem(item: ResearchWorkItemDetail) {
  if (item.action.kind === "human_work_item") {
    openWorkItem(item.id)
    return
  }
  const protocol = item.action.protocol
  if (!protocol)
    return
  startingId.value = item.id
  try {
    if (item.status === "open" || item.status === "changes_requested")
      await startResearchWorkItem(item.id, item.revision)
    await router.push({
      name: "add-protocol-record",
      params: {
        labUid: protocol.lab_uid || item.lab.uid,
        projectUid: protocol.project_uid || item.project.uid,
        protocolUid: protocol.uid,
      },
      query: { researchWorkItem: item.id },
    })
  }
  finally {
    startingId.value = ""
  }
}

function statusType(status: ResearchTaskStatus): TagProps["type"] {
  if (status === "completed")
    return "success"
  if (status === "failed" || status === "cancelled")
    return "error"
  if (status === "review_required")
    return "warning"
  if (status === "active")
    return "info"
  return "default"
}

function workItemType(status: HumanWorkItemStatus): TagProps["type"] {
  if (status === "accepted")
    return "success"
  if (status === "cancelled")
    return "error"
  if (status === "changes_requested")
    return "warning"
  return "info"
}

function taskStatusLabel(status: ResearchTaskStatus) {
  return $t(`page.research.taskStatus.${status}` as I18n.I18nKey)
}

function runStatusLabel(status: ResearchRunStatus) {
  return $t(`page.research.runStatus.${status}` as I18n.I18nKey)
}

function workItemStatusLabel(status: HumanWorkItemStatus) {
  return $t(`page.research.workItemStatus.${status}` as I18n.I18nKey)
}

watch([() => route.fullPath, () => projectContext.value?.id], () => {
  page.value = 1
  keyword.value = appliedKeyword.value = ""
  statusFilter.value = "all"
  tasks.value = []
  totalCount.value = 0
  if (inProject.value && !projectContext.value) {
    sequence++
    loading.value = true
    loadError.value = false
    return
  }
  void loadCurrentView()
}, { immediate: true })
onBeforeUnmount(() => sequence++)
</script>

<style scoped>
.research-page {
  width: 100%;
}

.automation-tools, .automation-workflows, .automation-meta, .automation-title, .automation-meta > span {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}
.automation-tools { border-bottom: 1px solid #e4eaf2; padding-bottom: 10px; }
.automation-tools :deep(.n-button), .automation-workflows {
  padding: 0 10px; height: 34px; font-size: 14px; color: #455770; border-radius: 7px;
}
.automation-workflows:hover { background: #edf5ff; color: #165bb7; }
.automation-workflows .n-icon { font-size: 18px; }
.automation-list, .automation-start {
  border: 1px solid #e0e6ef;
  border-radius: 12px;
}
.automation-row {
  display: grid;
  gap: 8px;
  width: 100%;
  padding: 16px 18px;
  text-align: left;
  overflow-wrap: anywhere;
  border-radius: 10px;
}
.automation-row + .automation-row { border-top: 1px solid #e9edf3; border-top-left-radius: 0; border-top-right-radius: 0; }
.automation-row:hover, .automation-row:focus-visible { background: #f6f9ff; }
.automation-row:hover strong { color: #165bb7; }
.automation-title { justify-content: space-between; color: #202e45; font-size: 1.02rem; }
.automation-title strong { min-width: 0; flex: 1 1 160px; }
.automation-goal { color: #475569; line-height: 1.65; }
.automation-meta { gap: 6px 16px; font-size: .86rem; color: #64748b; }
.automation-time { margin-left: auto; }
.automation-attention { color: #995400; }
.automation-start { container: start / inline-size; padding: clamp(16px, 3vw, 36px); text-align: center; }
.automation-start h2 { margin: 0; font-size: 1.1rem; font-weight: 600; }
.automation-start p { color: #5d6c81; font-size: .92rem; line-height: 1.6; margin: 5px 0 0; }
.automation-start ol { display: grid; grid-template-columns: repeat(3, 1fr); gap: 24px; padding: 0; margin: 28px auto 0; max-width: 890px; list-style: none; text-align: left; }
.automation-start li { display: flex; align-items: flex-start; gap: 12px; }
.automation-start li > svg { flex: none; width: 36px; height: 36px; padding: 8px; border-radius: 10px; color: #1769d0; background: #edf5ff; }
@container start (max-width: 680px) {
  .automation-start ol { grid-template-columns: 1fr; gap: 18px; max-width: 380px; }
}
@media (max-width: 560px) {
  .automation-tools { gap: 2px; }
  .automation-tools :deep(.n-button), .automation-workflows { padding-inline: 5px; font-size: 13px; }
  .automation-row { padding: 12px; }
}
.research-card {
  display: block;
  width: 100%;
  border: 1px solid rgb(229 231 235);
  border-radius: 0.875rem;
  background: white;
  padding: 1.25rem;
  text-align: left;
  transition: border-color 160ms ease, box-shadow 160ms ease, transform 160ms ease;
}

.research-card--unread {
  border-color: rgb(var(--primary-color) / 35%);
  background: linear-gradient(135deg, rgb(var(--primary-color) / 5%), white 52%);
}

.notification-unread-dot {
  width: 0.5rem;
  height: 0.5rem;
  border-radius: 9999px;
  background: rgb(var(--primary-color));
}

.research-empty {
  min-height: 18rem;
  display: flex;
  align-items: center;
  justify-content: center;
}
</style>
