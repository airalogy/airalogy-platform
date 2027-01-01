<script setup lang="ts">
import type { Task } from "@/service/api/meeting-workspace"
import type { ProjectPerson } from "@/service/api/project-people"
import type { ProjectWork, WorkEvent } from "@/service/api/project-work"
import AimdWriting from "@/components/common/aimd-writing.vue"
import DocumentMarkdown from "@/components/common/document-markdown.vue"
import { useConfirmDocumentChange } from "@/composables/useConfirmDocumentChange"
import { templateError } from "@/service/api/document-templates"
import { workspaceGet, workspaceSave } from "@/service/api/meeting-workspace"
import { addWorkActivity, getProjectWork, moveProjectWork, projectWorkHistory, scheduleProjectWork, workStates } from "@/service/api/project-work"
import { useAuthStore } from "@/store/modules/auth"
import CodexHandoff from "@/views/external-access/components/codex-handoff.vue"
import DependencyStatus from "@/views/project-work/dependency-status.vue"
import { createReusableTemplate, useEventListener } from "@vueuse/core"
import CalendarIcon from "~icons/tabler/calendar-event"
import TestIcon from "~icons/tabler/checklist"
import ChevronIcon from "~icons/tabler/chevron-down"
import CheckIcon from "~icons/tabler/circle-check"
import AcceptanceIcon from "~icons/tabler/clipboard-check"
import DotsIcon from "~icons/tabler/dots"
import DecisionIcon from "~icons/tabler/git-branch"
import CommentIcon from "~icons/tabler/message-circle"
import ClipIcon from "~icons/tabler/paperclip"
import RefreshIcon from "~icons/tabler/refresh"
import ProgressIcon from "~icons/tabler/trending-up"
import { h } from "vue"
import { useI18n } from "vue-i18n"
import { closed } from "./action-plan"
import ActionStatus from "./action-status.vue"
import { useCompletionUndo } from "./completion"
import EvidenceLinks from "./evidence-links.vue"
import PlanPicker from "./plan-picker.vue"
import { activityPayload, blankActivity, decisionsToReplace, type FollowMode, hasActivityInput, isActivity, readActivityDraft, resultsFor, validActivity } from "./work-activity"
import WorkReply from "./work-reply.vue"
import WorkTimeline from "./work-timeline.vue"

const props = defineProps<{
  id: string
  restricted?: boolean
  embedded?: boolean
  initial?: ProjectWork
  people?: ProjectPerson[]
  members?: { id: string, name: string }[]
  items?: ProjectWork[]
  editing?: boolean
}>()
const emit = defineEmits<{ close: [], details: [], saved: [item: ProjectWork | Task] }>()
const { t } = useI18n()
const tr = (key: string) => t(`page.actions.${key}`)
const [DefinePanel, ReusePanel] = createReusableTemplate()
const auth = useAuthStore()
const offerUndo = useCompletionUndo()
const confirm = useConfirmDocumentChange()
const taskPath = `/meeting-workspace/tasks/${props.id}`
const item = ref<ProjectWork | Task>()
const project = computed(() => !props.restricted && item.value && "project_id" in item.value ? item.value : undefined)
const canWrite = computed(() => !!item.value && ("project_id" in item.value ? !!item.value.can_write : !!item.value.can_update))
const canApprove = computed(() => !!project.value?.can_approve)
const busy = ref(false)
const writing = ref(false)
const failed = ref(false)
const error = ref("")
const message = ref("")
const draft = reactive(blankActivity())
const mode = toRef(draft, "kind")
const replyEditor = ref<InstanceType<typeof AimdWriting>>()
const evidence = ref<InstanceType<typeof EvidenceLinks>>()
const events = ref<WorkEvent[]>([])
const total = ref(0)
const page = ref(0)
const acceptance = ref("")
const week = ref<string | null>(null)
const long = ref(false)
const due = ref("")
const currentEnd = computed(() => item.value && ("project_id" in item.value ? item.value.planned_end : item.value.due))
const needAcceptance = computed(() => project.value && mode.value === "done" && !project.value.acceptance.trim())
const planChanged = computed(() => week.value !== (item.value?.plan_week || null) || long.value !== !!item.value?.long_term || due.value !== (currentEnd.value || ""))
const unsaved = computed(() => hasActivityInput(draft) || !!acceptance.value.trim() || planChanged.value)
const resumeState = computed(() => item.value?.state === "on_hold" ? item.value.resume_state === "pending" ? "pending" : "in_progress" : null)
const actionLabel = (value: string) => tr(value === resumeState.value ? "resume" : value)
const waiting = computed(() => project.value?.prerequisites?.some(parent => parent?.state !== "done"))
const transitions = computed(() => {
  const state = item.value?.state || ""
  const options = closed(state) ? ["pending"] : workStates.filter(s => (s !== "pending" || s === resumeState.value) && s !== state)
  return options.map(value => ({ key: value, label: actionLabel(value), disabled: value === "done" && waiting.value }))
})
const moreIcons = { schedule: CalendarIcon, decision: DecisionIcon, test: TestIcon, acceptance: AcceptanceIcon }
const moreActions = computed(() => {
  const result = []
  if (item.value && !closed(item.value.state))
    result.push({ key: "schedule", label: tr("schedule"), icon: () => h(CalendarIcon), disabled: props.editing })
  if (project.value) {
    for (const key of ["decision", "test", "acceptance"] as const) {
      if (key !== "acceptance" || canApprove.value)
        result.push({ key, label: t(`page.projectWork.events.${key}`), icon: () => h(moreIcons[key]) })
    }
  }
  return result
})
const currentMore = computed(() => moreActions.value.find(option => option.key === mode.value))
const activity = computed(() => !!project.value && isActivity(mode.value))
const advanced = computed(() => activity.value && mode.value !== "comment" && mode.value !== "progress")
const stateChange = computed(() => !isActivity(mode.value) && mode.value !== "schedule")
const optional = computed(() => ["pending", "in_progress", "on_hold", "done"].includes(mode.value))
const requireTime = computed(() => mode.value === "test" || mode.value === "acceptance")
const showTime = ref(false)
const outcomes = computed(() => resultsFor(mode.value, canApprove.value).map(value => ({ value, label: t(`page.projectWork.outcomes.${value}`) })))
const decisions = computed(() => decisionsToReplace(events.value, draft.outcome).map(e => ({ value: e.id, label: e.payload.body || e.id })))
const replyPreview = computed(() => {
  const parent = events.value.find(event => event.id === draft.replyTo)
  return parent && { actor: parent.actor, body: parent.payload.body || "" }
})
const valid = computed(() => {
  if (props.editing || !canWrite.value)
    return false
  if (activity.value)
    return validActivity(draft, canApprove.value)
  if (draft.body.length > 4000 || (!optional.value && !draft.body.trim()))
    return false
  if (mode.value === "schedule")
    return !!item.value && !closed(item.value.state) && planChanged.value && (!due.value || !project.value?.planned_start || due.value >= project.value.planned_start)
  if (stateChange.value && !transitions.value.some(o => o.key === mode.value && !o.disabled))
    return false
  return !needAcceptance.value || !!acceptance.value.trim()
})
const submitLabel = computed(() => {
  switch (mode.value) {
    case "comment": return tr("send")
    case "progress": return tr("report")
    case "schedule": return tr("savePlan")
    default: return advanced.value ? t("page.projectWork.post") : actionLabel(mode.value)
  }
})
const bodyLabel = computed(() => {
  if (advanced.value)
    return t(`page.projectWork.events.${mode.value}`)
  if (mode.value === "comment" || mode.value === "progress")
    return tr(mode.value === "comment" ? "comment" : "report")
  return tr(optional.value ? "optionalReason" : "reason")
})

// Use the original account/project/item key so unfinished discussions survive this upgrade.
// Personal and restricted meeting tasks never write drafts to the project store.
const draftKey = computed(() => project.value && canWrite.value && auth.userInfo.id
  ? `project-work-draft:${auth.userInfo.id}:${project.value.project_id}:${props.id}:activity`
  : undefined)
function restore() {
  if (!draftKey.value)
    return
  try {
    const cached = localStorage.getItem(draftKey.value)
    const saved = cached && readActivityDraft(cached, canApprove.value)
    if (saved) {
      Object.assign(draft, saved)
      showTime.value = !!draft.occurred
    }
  }
  catch { /* Local draft recovery is optional. */ }
}
function store() {
  if (!draftKey.value)
    return
  try {
    if (activity.value && hasActivityInput(draft))
      localStorage.setItem(draftKey.value, JSON.stringify(draft))
    else
      localStorage.removeItem(draftKey.value)
  }
  catch { /* Keep the in-memory draft and leave guard. */ }
}
watch(draft, () => {
  if (hasActivityInput(draft))
    message.value = ""
  store()
})
function flush() {
  replyEditor.value?.flush()
}
let focusRequested = false
async function focus() {
  if (busy.value || !replyEditor.value) {
    focusRequested = true
    return
  }
  await nextTick()
  replyEditor.value?.$el.scrollIntoView({ block: "nearest" })
  replyEditor.value?.focus()
}
async function replyTo(event: WorkEvent) {
  if (busy.value || mode.value !== "comment" || !project.value)
    return
  draft.replyTo = event.id
  await focus()
}
function resetPlan() {
  week.value = item.value?.plan_week || null
  long.value = !!item.value?.long_term
  due.value = currentEnd.value || ""
}
async function choose(next: FollowMode) {
  if (busy.value || next === mode.value || (props.editing && !isActivity(next)))
    return
  flush()
  const keepLinks = activity.value && isActivity(next)
  if (planChanged.value || acceptance.value.trim() || draft.rationale.trim() || draft.scope.trim()
    || draft.outcome || draft.supersedes || draft.replyTo || (!keepLinks && (draft.evidence.length || draft.occurred))) {
    if (!await confirm(tr("discard")))
      return
  }
  resetPlan()
  acceptance.value = ""
  Object.assign(draft, blankActivity(), {
    kind: next,
    body: draft.body,
    evidence: keepLinks ? draft.evidence : [],
    occurred: keepLinks ? draft.occurred : "",
  })
  showTime.value = !!draft.occurred
  message.value = error.value = ""
  if (next === "done" && !draft.body.trim() && !needAcceptance.value)
    await submit()
}
async function history(next: number) {
  const data = props.restricted
    ? await workspaceGet<{ events: WorkEvent[], total: number }>(`${taskPath}/activity`, { page: next })
    : await projectWorkHistory(props.id, next)
  events.value = next === 1 ? data.events : [...events.value, ...data.events]
  total.value = data.total
  page.value = next
}
async function refresh(notify = false, initial?: ProjectWork) {
  failed.value = false
  error.value = ""
  busy.value = true
  try {
    const result = initial ?? (props.restricted ? await workspaceGet<Task>(taskPath) : await getProjectWork(props.id))
    const first = !item.value
    const keepPlan = mode.value === "schedule" && planChanged.value
    item.value = result
    if (!keepPlan)
      resetPlan()
    if (first)
      restore()
    if (notify)
      emit("saved", result)
    await history(1)
  }
  catch {
    failed.value = true
  }
  finally {
    busy.value = false
    if (focusRequested) {
      focusRequested = false
      await focus()
    }
  }
}
async function more() {
  busy.value = true
  try {
    await history(page.value + 1)
  }
  catch {
    error.value = tr("loadError")
  }
  finally {
    busy.value = false
  }
}
async function leave() {
  flush()
  return !writing.value && (!unsaved.value || await confirm(tr("leaveFollow")))
}
async function close() {
  if (await leave())
    emit("close")
}
defineExpose({ flush, focus, unsaved, writing })
if (props.embedded) {
  // The enclosing issue drawer handles navigation and confirms both drafts together.
  watch(() => props.initial, (next) => {
    if (next && next.revision !== item.value?.revision)
      void refresh(false, next)
  })
}
else {
  const route = useRoute()
  onBeforeRouteLeave(leave)
  onBeforeRouteUpdate(leave)
  watch(() => route.fullPath, () => emit("close"))
  useEventListener("beforeunload", (event) => {
    flush()
    if (unsaved.value) {
      event.preventDefault()
      event.returnValue = ""
    }
  })
}
onMounted(() => refresh(false, props.initial))

let key = ""
let payload = ""
async function submit() {
  flush()
  if (!item.value || !valid.value || busy.value)
    return
  const before = item.value
  const action = mode.value
  const body = draft.body.trim() ? draft.body : ""
  const plan = { plan_week: week.value, long_term: long.value }
  const version = item.value.revision
  const signature = JSON.stringify([version, draft, plan, due.value, acceptance.value])
  if (payload !== signature) {
    payload = signature
    key = crypto.randomUUID()
  }
  const meta = { expected_revision: version, request_id: key }
  writing.value = busy.value = true
  error.value = message.value = ""
  try {
    if (props.restricted) {
      await workspaceSave(taskPath, "PATCH", {
        ...meta,
        note: body,
        ...(action === "schedule" ? { ...plan, due: due.value || null } : action === "comment" ? {} : { state: action }),
      })
    }
    else if (isActivity(action)) {
      await addWorkActivity(props.id, { ...meta, ...activityPayload(draft) })
    }
    else if (action === "schedule") {
      await scheduleProjectWork(props.id, { ...meta, ...plan, planned_end: due.value || null, change_reason: body })
    }
    else {
      await moveProjectWork(props.id, {
        ...meta,
        state: action,
        change_reason: body,
        blocker: action === "blocked" ? body : undefined,
        acceptance: needAcceptance.value ? acceptance.value.trim() : undefined,
      })
    }
    window.dispatchEvent(new Event("workspace-work-changed"))
    if (action === "done")
      offerUndo(before, () => { void refresh(true) })
    Object.assign(draft, blankActivity())
    resetPlan()
    showTime.value = false
    acceptance.value = ""
    message.value = tr("saved")
    await refresh(true)
  }
  catch (e) {
    const code = (e as { response?: { status?: number } }).response?.status
    const detail = templateError(e, "")
    if (detail === "Complete dependencies before completing this work item")
      error.value = t("page.projectWork.finishDependencies")
    else if (detail === "Reopen completed dependent work before reopening this prerequisite")
      error.value = t("page.projectWork.reopenDependents")
    else
      error.value = tr(code === 409 ? "conflict" : code === 422 ? "invalid" : "saveError")
  }
  finally {
    writing.value = busy.value = false
  }
}
</script>

<template>
  <define-panel>
    <div class="action-panel" data-testid="action-panel">
      <div v-if="failed" role="alert">{{ tr("loadError") }} <n-button text @click="refresh(true)">{{ t("common.retry") }}</n-button></div>
      <n-skeleton v-else-if="!item" text :repeat="5" />
      <template v-else>
        <header>
          <h2><span v-if="item.work_number">#{{ item.work_number }}</span>{{ item.title }}</h2>
          <div class="meta">
            <action-status :state="item.state" />
            <span>{{ item.assignee_name || (project?.assignee_person_id || project?.assignee_user_id || ('assignee_id' in item && item.assignee_id) ? t("page.projectWork.formerMember") : t("page.projectWork.unassigned")) }}</span>
            <span v-if="item.plan_week || item.long_term || !currentEnd">{{ item.plan_week ? t("page.actions.weekOf", { date: item.plan_week }) : tr(item.long_term ? "long" : "unscheduled") }}</span>
            <span v-if="currentEnd">{{ t("page.myWork.due", { day: currentEnd }) }}</span>
            <codex-handoff v-if="project" kind="work" :project-id="project.project_id" :source-id="project.id" :title="project.title" />
          </div>
          <template v-if="!embedded">
            <document-markdown v-if="project?.goal" :body="project.goal" format="aimd" />
            <p v-else-if="'description' in item && item.description">{{ item.description }}</p>
          </template>
          <p v-if="project?.acceptance && (!embedded || mode === 'done')"><b>{{ t('page.projectWork.acceptance') }}</b> · {{ project.acceptance }}</p>
          <p v-if="project?.state === 'blocked'"><b>{{ t('page.projectWork.blocker') }}</b> · {{ project.blocker }}</p>
          <div v-if="project?.prerequisites?.length" class="prerequisites">
            <dependency-status :detail="!embedded" :items="project.prerequisites" />
            <n-button
              v-if="waiting" quaternary size="small" :disabled="busy || unsaved || editing" :title="t('page.projectWork.dependsRefresh')"
              :aria-label="t('page.projectWork.dependsRefresh')" @click="refresh(true)"
            >
              <template #icon><refresh-icon /></template>
            </n-button>
          </div>
          <dependency-status v-if="!embedded" detail reverse :items="project?.dependents" />
        </header>
        <n-alert v-if="editing" type="warning">
          {{ t("page.projectWork.saveFirst") }}
          <n-button size="small" @click="$emit('details')">{{ t("page.projectWork.backToDetails") }}</n-button>
        </n-alert>
        <form v-if="canWrite" class="compose" @submit.prevent="submit">
          <div class="controls" role="group" :aria-label="tr('follow')">
            <button type="button" :disabled="busy" :aria-pressed="mode === 'comment'" @click="choose('comment')"><comment-icon />{{ tr("comment") }}</button>
            <button v-if="project" type="button" :disabled="busy" :aria-pressed="mode === 'progress'" @click="choose('progress')"><progress-icon />{{ tr("report") }}</button>
            <n-dropdown trigger="click" :disabled="busy || editing" :options="transitions" @select="choose">
              <button type="button" :disabled="busy || editing" :aria-pressed="stateChange" aria-haspopup="menu" data-testid="choose-action">
                <check-icon />{{ stateChange ? actionLabel(mode) : tr('status') }} <chevron-icon class="arrow" />
              </button>
            </n-dropdown>
            <n-dropdown v-if="project" trigger="click" :disabled="busy" :options="moreActions" @select="choose">
              <button type="button" :disabled="busy" :aria-pressed="!!currentMore" aria-haspopup="menu" data-testid="more-actions">
                <component :is="currentMore?.icon || DotsIcon" />{{ currentMore?.label || tr("moreActions") }} <chevron-icon class="arrow" />
              </button>
            </n-dropdown>
            <button v-else-if="!closed(item.state)" type="button" :disabled="busy" :aria-pressed="mode === 'schedule'" @click="choose('schedule')">
              <calendar-icon />{{ tr("schedule") }}
            </button>
          </div>
          <template v-if="mode === 'schedule'">
            <plan-picker v-model:week="week" v-model:long-term="long" :disabled="busy" />
            <label>{{ tr("deadline") }} <input v-model="due" type="date" :min="project?.planned_start || undefined" :disabled="busy"></label>
            <small>{{ tr("timingHint") }}</small>
          </template>
          <label v-if="needAcceptance">{{ t("page.projectWork.acceptance") }}
            <n-input v-model:value="acceptance" maxlength="10000" :disabled="busy" data-testid="action-acceptance" />
          </label>
          <div v-if="advanced || (activity && showTime)" class="fields">
            <label v-if="advanced">
              {{ t('page.projectWork.result') }} *
              <n-select
                v-model:value="draft.outcome" :options="outcomes" :disabled="busy" data-testid="work-activity-outcome"
                @update:value="draft.supersedes = null"
              />
            </label>
            <label>
              {{ t('page.projectWork.occurredAt') }}{{ requireTime ? ' *' : '' }}
              <input v-model="draft.occurred" type="datetime-local" :disabled="busy" :required="requireTime">
            </label>
          </div>
          <div class="body">
            <span v-if="advanced || stateChange || mode === 'schedule'">{{ bodyLabel }}{{ advanced ? ' *' : '' }}</span>
            <work-reply v-if="draft.replyTo" editing :disabled="busy" :preview="replyPreview" @cancel="draft.replyTo = null" />
            <aimd-writing
              ref="replyEditor" v-model="draft.body" purpose="followup" :label="bodyLabel" compact :min-height="78"
              :placeholder="advanced ? t('page.projectWork.activityBody') : tr(`${mode === 'progress' ? 'report' : mode}Hint`)"
              :disabled="busy" :maxlength="activity ? 20000 : 4000" data-testid="action-note"
              @input.capture="message = ''" @update:model-value="message = ''"
            />
          </div>
          <label v-if="advanced">
            {{ t('page.projectWork.rationale') }} *
            <n-input v-model:value="draft.rationale" :disabled="busy" type="textarea" :autosize="{ minRows: 2, maxRows: 6 }" :maxlength="10000" data-testid="activity-reason" />
          </label>
          <div v-if="mode === 'decision'" class="fields">
            <label>{{ t("page.projectWork.decisionScope") }}
              <n-input v-model:value="draft.scope" :disabled="busy" :maxlength="4000" />
            </label>
            <label>{{ t("page.projectWork.supersedes") }}
              <n-select v-model:value="draft.supersedes" :options="decisions" clearable :disabled="busy" data-testid="replace-decision" />
            </label>
          </div>
          <evidence-links
            v-if="project && activity" v-show="draft.evidence.length > 0"
            ref="evidence" v-model="draft.evidence" :project-id="project.project_id" :editable="!busy" hide-picker
          />
          <small v-if="draft.evidence.some(link => link.available === false)" role="alert">{{ t('page.projectWork.unavailableSave') }}</small>
          <div v-if="error" role="alert">{{ error }} <n-button text type="primary" @click="refresh(true)">{{ tr("refresh") }}</n-button></div>
          <div class="submit">
            <div v-if="project && activity" class="tools">
              <button type="button" :disabled="busy || draft.evidence.length >= 50" data-testid="attach-activity" @click="evidence?.choose()">
                <clip-icon />{{ mode === "progress" ? tr("deliver") : t("page.projectWork.related") }}{{ advanced ? " *" : "" }}
              </button>
              <button v-if="!advanced" type="button" :disabled="busy || !!draft.occurred" :aria-expanded="showTime" @click="showTime = !showTime">
                <calendar-icon />{{ t("page.projectWork.occurredAt") }}
              </button>
            </div>
            <small class="visibility">
              <span v-if="message" class="flash" role="status">{{ message }} · </span>
              <span v-else-if="unsaved" data-testid="follow-dirty">{{ t("page.projectWork.unsaved") }} · </span>
              {{ tr(restricted ? "private" : "shared") }}
            </small>
            <n-button attr-type="submit" :type="mode === 'cancelled' ? 'error' : 'primary'" :disabled="!valid || busy" :loading="writing" data-testid="save-action">{{ submitLabel }}</n-button>
          </div>
        </form>
        <div v-if="error && !canWrite" role="alert">{{ error }}</div>
        <work-timeline
          :events="events" :total="total" :project="project" :people="people" :members="members" :items="items"
          :busy="busy" :can-reply="!!project && canWrite && mode === 'comment'" @reply="replyTo" @more="more"
        />
      </template>
    </div>
  </define-panel>
  <reuse-panel v-if="embedded" />
  <n-drawer v-else :show="true" width="min(520px, 100vw)" :block-scroll="true" @update:show="!$event && close()">
    <n-drawer-content :title="tr('follow')" closable :native-scrollbar="true">
      <reuse-panel />
    </n-drawer-content>
  </n-drawer>
</template>

<style scoped>
.action-panel, .compose, label, .body { display:grid; grid-template-columns:minmax(0,1fr); min-width:0; gap:6px; overflow-wrap:anywhere; }
.action-panel { gap:16px; color:var(--aira-text-primary); container-type:inline-size; }
h2,p { margin:0; }
h2 { font-weight:650; font-size:1.15rem; line-height:1.4; margin-bottom:8px; }
h2 span { margin-right:7px; font-size:1rem; color:var(--aira-text-secondary); font-variant-numeric:tabular-nums; }
p { white-space:pre-line; margin-top:8px; line-height:1.65; }
.meta, .controls, .tools, .submit { display:flex; align-items:center; flex-wrap:wrap; gap:8px; }
.meta, small { color:var(--aira-text-secondary); font-size:13px; }
.compose { border:1px solid #dae4f1; background:#f8fafd; padding:14px; border-radius:12px; gap:12px; }
.controls { gap:4px; }
.controls button, .tools button { display:inline-flex; justify-content:center; align-items:center; gap:6px; padding:7px 10px; min-height:36px; border-radius:7px; font-weight:500; color:#445b7a; line-height:1.4; }
.controls button:hover, .tools button:hover { background:#eaf1fc; color:#1257ac; }
.controls svg, .tools svg { width:16px; height:16px; flex:none; }
.controls svg.arrow { width:13px; height:13px; margin-left:-2px; }
.controls button[aria-pressed=true] { background:#dfedff; color:#1157b8; font-weight:600; }
button:focus-visible { outline:2px solid #2976d7; }
button:disabled { cursor:default; opacity:.6; }
.fields { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(235px,100%),1fr)); gap:12px; }
label, .body > span { font-size:14px; color:#40516a; }
input[type=date], input[type=datetime-local] { width:100%; height:48px; min-width:0; max-width:100%; padding:7px 11px; border-radius:8px; border:1px solid #d6e0ea; background:white; box-sizing:border-box; color:inherit; }
.tools { gap:2px; margin-left:-6px; }
.tools button { font-size:13px; min-height:32px; padding:5px 7px; }
.submit { justify-content:space-between; border-top:1px solid #e3eaf4; padding-top:12px; }
.submit :deep(.n-button) { margin-inline-start:auto; }
.submit .visibility { flex:1 1 8rem; font-size:12px; }
.submit .tools + .visibility { text-align:right; }
.prerequisites { display:flex; align-items:start; justify-content:space-between; gap:6px; margin-top:6px; }
.prerequisites > :deep(.n-button) { flex:none; }
@container (max-width: 565px) {
  .submit .tools + .visibility { flex-basis:100%; order:3; text-align:left; }
  .submit { column-gap:5px; row-gap:5px; padding-top:8px; }
  .tools { gap:0; }
  .tools button { font-size:12px; padding-inline:5px; gap:4px; }
}
.flash { color:#087352; }
[role=alert] { color:#b73736; }
@container (max-width: 480px) {
  .compose { padding:10px; gap:10px; }
  .controls { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); }
  .controls button { min-height:40px; padding:5px; gap:4px; }
  .controls button:last-child:nth-child(odd) { grid-column:1 / -1; }
  .tools button { min-height:36px; }
}
@container (max-width: 320px) {
  .submit .tools { flex-basis:100%; }
  .submit .visibility, .submit .tools + .visibility { order:0; flex:1 1 5rem; }
}
</style>
