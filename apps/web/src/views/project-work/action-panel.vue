<script setup lang="ts">
import type { Task } from "@/service/api/meeting-workspace"
import type { ProjectWork, WorkEvent, WorkState } from "@/service/api/project-work"
import { useConfirmDocumentChange } from "@/composables/useConfirmDocumentChange"
import { workspaceGet, workspaceSave } from "@/service/api/meeting-workspace"
import { addWorkActivity, getProjectWork, moveProjectWork, projectWorkHistory, scheduleProjectWork, workStates } from "@/service/api/project-work"
import CodexHandoff from "@/views/external-access/components/codex-handoff.vue"
import WorkReferences from "@/views/project-work/work-references.vue"
import CalendarIcon from "~icons/tabler/calendar-event"
import CheckIcon from "~icons/tabler/circle-check"
import CommentIcon from "~icons/tabler/message-circle"
import { useI18n } from "vue-i18n"
import { closed, period, type Timing } from "./action-plan"
import ActionStatus from "./action-status.vue"
import PlanPicker from "./plan-picker.vue"

const props = defineProps<{ id: string, restricted?: boolean }>()
const emit = defineEmits<{ close: [], saved: [item: ProjectWork | Task] }>()
const { t, locale } = useI18n()
const tr = (key: string) => t(`page.actions.${key}`)
const confirm = useConfirmDocumentChange()
const route = useRoute()
const taskPath = `/meeting-workspace/tasks/${props.id}`
type Mode = "comment" | "schedule" | WorkState
const mode = ref<Mode>("comment")
const item = ref<ProjectWork | Task>()
const project = computed(() => item.value && "project_id" in item.value ? item.value : undefined)
const canWrite = computed(() => item.value && ("project_id" in item.value ? item.value.can_write : item.value.can_update))
const busy = ref(false)
const failed = ref(false)
const error = ref("")
const message = ref("")
const note = ref("")
const acceptance = ref("")
const week = ref<string | null>(null)
const long = ref(false)
const due = ref("")
const currentEnd = computed(() => item.value && ("project_id" in item.value ? item.value.planned_end : item.value.due))
const events = ref<WorkEvent[]>([])
const total = ref(0)
const page = ref(0)
const needAcceptance = computed(() => project.value && mode.value === "done" && !project.value.acceptance.trim())
const planChanged = computed(() => week.value !== (item.value?.plan_week || null) || long.value !== !!item.value?.long_term || due.value !== (currentEnd.value || ""))
const unsaved = computed(() => !!note.value.trim() || !!acceptance.value.trim() || planChanged.value)
const transitions = computed(() => {
  const state = item.value?.state || ""
  return (closed(state) ? ["pending"] : workStates.filter(s => s !== "pending" && s !== state))
    .map(value => ({ key: value, label: tr(value) }))
})
const valid = computed(() => note.value.trim()
  && (!needAcceptance.value || acceptance.value.trim())
  && (mode.value !== "schedule" || (planChanged.value && (!due.value || !project.value?.planned_start || due.value >= project.value.planned_start))))
let key = ""
let payload = ""
async function choose(next: Mode) {
  if (busy.value || next === mode.value)
    return
  if (planChanged.value || acceptance.value.trim()) {
    if (!await confirm(tr("discard")))
      return
    week.value = item.value?.plan_week || null
    long.value = !!item.value?.long_term
    due.value = currentEnd.value || ""
    acceptance.value = ""
  }
  mode.value = next
  message.value = error.value = ""
}
async function history(next: number) {
  const data = props.restricted
    ? await workspaceGet<{ events: WorkEvent[], total: number }>(`${taskPath}/activity`, { page: next })
    : await projectWorkHistory(props.id, next)
  events.value = next === 1 ? data.events : [...events.value, ...data.events]
  total.value = data.total
  page.value = next
}
async function refresh(notify = false) {
  failed.value = false
  error.value = ""
  busy.value = true
  try {
    const result = props.restricted ? await workspaceGet<Task>(taskPath) : await getProjectWork(props.id)
    item.value = result
    week.value = result.plan_week || null
    long.value = !!result.long_term
    due.value = currentEnd.value || ""
    if (!note.value.trim() || (closed(result.state) && mode.value !== "comment"))
      mode.value = "comment"
    if (notify)
      emit("saved", result)
    await history(1)
  }
  catch {
    failed.value = true
  }
  finally {
    busy.value = false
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
  return !busy.value && (!unsaved.value || await confirm(t("page.meetings.unsavedLeave")))
}
async function close() {
  if (await leave())
    emit("close")
}
onBeforeRouteLeave(leave)
onBeforeRouteUpdate(leave)
watch(() => route.fullPath, () => emit("close"))
onMounted(() => refresh())
async function submit() {
  if (!item.value || !canWrite.value || !valid.value || busy.value)
    return
  const action = mode.value
  const body = note.value.trim()
  const plan = { plan_week: week.value, long_term: long.value }
  const version = item.value.revision
  const signature = JSON.stringify([version, action, body, plan, due.value, acceptance.value])
  if (payload !== signature) {
    payload = signature
    key = crypto.randomUUID()
  }
  const meta = { expected_revision: version, request_id: key }
  busy.value = true
  error.value = message.value = ""
  try {
    if (props.restricted) {
      await workspaceSave(taskPath, "PATCH", {
        ...meta,
        note: body,
        ...(action === "schedule" ? { ...plan, due: due.value || null } : action === "comment" ? {} : { state: action }),
      })
    }
    else if (action === "comment") {
      await addWorkActivity(props.id, { ...meta, body, kind: "comment", evidence: [], rationale: "", scope: "", occurred_at: null, outcome: null, supersedes: null })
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
    note.value = acceptance.value = ""
    message.value = tr("saved")
    await refresh(true)
  }
  catch (e) {
    const code = (e as { response?: { status?: number } }).response?.status
    error.value = tr(code === 409 ? "conflict" : code === 422 ? "invalid" : "saveError")
  }
  finally {
    busy.value = false
  }
}
function eventState(e: WorkEvent) {
  return e.payload.snapshot?.state || e.payload.state
}
function eventLabel(e: WorkEvent) {
  const state = eventState(e)
  if (e.payload.schedule_changed)
    return tr("planChange")
  if (e.payload.state_changed && state)
    return state === "pending" ? tr("pending") : t(`page.projectWork.states.${state}`)
  return t(`page.projectWork.events.${e.kind}`)
}
function planText(plan: Timing) {
  const label = plan.plan_week ? t("page.actions.weekOf", { date: plan.plan_week }) : plan.long_term ? tr("long") : ""
  const end = plan.planned_end ? t("page.myWork.due", { day: plan.planned_end }) : ""
  return [label, end].filter(Boolean).join(" · ") || tr("unscheduled")
}
</script>

<template>
  <n-drawer :show="true" width="min(480px, 100vw)" :block-scroll="true" @update:show="!$event && close()">
    <n-drawer-content :title="tr('follow')" closable :native-scrollbar="true">
      <div class="action-panel" data-testid="action-panel">
        <p v-if="message" class="flash" role="status">{{ message }}</p>
        <div v-if="failed" role="alert">{{ tr("loadError") }} <n-button text @click="refresh(true)">{{ t("common.retry") }}</n-button></div>
        <n-skeleton v-else-if="!item" text :repeat="5" />
        <template v-else>
          <header>
            <h2><span v-if="item.work_number" class="mr-1 font-mono text-sm text-gray-500">#{{ item.work_number }}</span>{{ item.title }}</h2>
            <div class="meta">
              <action-status :state="item.state" />
              <span>{{ item.assignee_name || (project?.assignee_person_id || project?.assignee_user_id || ('assignee_id' in item && item.assignee_id) ? t("page.projectWork.formerMember") : t("page.projectWork.unassigned")) }}</span>
              <span>{{ item.plan_week ? t("page.actions.weekOf", { date: item.plan_week }) : tr(period({ long_term: item.long_term, planned_end: currentEnd })) }}</span>
              <span v-if="currentEnd">{{ t("page.myWork.due", { day: currentEnd }) }}</span>
              <codex-handoff v-if="project" kind="work" :project-id="project.project_id" :source-id="project.id" :title="project.title" />
            </div>
            <p v-if="project?.goal || 'description' in item && item.description">{{ 'description' in item ? item.description : item.goal }}</p>
            <p v-if="project?.acceptance"><b>{{ t('page.projectWork.acceptance') }}</b> · {{ project.acceptance }}</p>
            <p v-if="project?.state === 'blocked'"><b>{{ t('page.projectWork.blocker') }}</b> · {{ project.blocker }}</p>
          </header>
          <form v-if="canWrite" class="compose" @submit.prevent="submit">
            <div class="controls">
              <button type="button" :aria-pressed="mode === 'comment'" @click="choose('comment')"><comment-icon />{{ tr("comment") }}</button>
              <button v-if="!closed(item.state)" type="button" :aria-pressed="mode === 'schedule'" @click="choose('schedule')"><calendar-icon />{{ tr("schedule") }}</button>
              <n-dropdown trigger="click" :options="transitions" @select="choose">
                <button type="button" :aria-pressed="mode !== 'comment' && mode !== 'schedule'" data-testid="choose-action">
                  <check-icon />{{ mode === 'comment' || mode === 'schedule' ? tr('status') : tr(mode) }} <span aria-hidden="true">▾</span>
                </button>
              </n-dropdown>
            </div>
            <template v-if="mode === 'schedule'">
              <plan-picker v-model:week="week" v-model:long-term="long" :disabled="busy" />
              <label>{{ tr("deadline") }} <input v-model="due" type="date" :min="project?.planned_start || undefined" :disabled="busy"></label>
              <small>{{ tr("timingHint") }}</small>
            </template>
            <label v-if="needAcceptance">{{ t("page.projectWork.acceptance") }}
              <n-input v-model:value="acceptance" maxlength="10000" :disabled="busy" data-testid="action-acceptance" />
            </label>
            <label>
              <span v-if="mode !== 'comment'">{{ tr("reason") }}</span>
              <n-input v-model:value="note" :aria-label="tr(mode === 'comment' ? 'comment' : 'reason')" type="textarea" :autosize="{ minRows: 3, maxRows: 7 }" :placeholder="tr(`${mode}Hint`)" :disabled="busy" maxlength="4000" data-testid="action-note" />
            </label>
            <div class="submit">
              <small>{{ tr(restricted ? "private" : "shared") }}</small>
              <n-button attr-type="submit" :type="mode === 'cancelled' ? 'error' : 'primary'" :disabled="!valid" :loading="busy" data-testid="save-action">{{ mode === "comment" ? tr("send") : mode === "schedule" ? tr("savePlan") : tr(mode) }}</n-button>
            </div>
          </form>
          <div v-if="error" role="alert">{{ error }} <n-button text type="primary" @click="refresh(true)">{{ tr("refresh") }}</n-button></div>
          <section>
            <h3>{{ tr("history") }}</h3>
            <p v-if="!events.length">{{ tr("empty") }}</p>
            <ol class="timeline">
              <li v-for="event in events" :key="event.id">
                <div class="meta">
                  <b>{{ event.actor }}</b>
                  <span class="event-label" :class="event.payload.state_changed ? eventState(event) : ''">{{ eventLabel(event) }}</span>
                  <time>{{ new Date(event.created_at).toLocaleString(locale, { dateStyle: "short", timeStyle: "short" }) }}</time>
                </div>
                <p v-if="event.payload.body || event.payload.reason">{{ event.payload.body || event.payload.reason }}</p>
                <work-references v-if="project && event.payload.body" :body="event.payload.body" :project-uid="project.project_uid" />
                <small v-if="event.payload.schedule_changed">
                  <template v-if="event.payload.previous_plan">{{ planText(event.payload.previous_plan) }} → </template>
                  {{ planText(event.payload.snapshot || event.payload) }}
                </small>
                <small v-else-if="event.kind === 'created' && event.payload.snapshot">{{ planText(event.payload.snapshot) }}</small>
              </li>
            </ol>
            <n-button v-if="events.length < total && events.length === page * 30" text type="primary" :disabled="busy" @click="more">{{ tr("more") }}</n-button>
          </section>
        </template>
      </div>
    </n-drawer-content>
  </n-drawer>
</template>

<style scoped>
.action-panel, .compose, label { display:grid; min-width:0; gap:.65rem; overflow-wrap:anywhere; }
.action-panel { gap:1.25rem; color:var(--aira-text-primary); }
h2,h3,p,ol { margin:0; }
h2 { font-weight:650; font-size:1.23rem; line-height:1.4; margin-bottom:.65rem; }
h3 { font-weight:600; font-size:1rem; margin-bottom:1rem; }
p { white-space:pre-line; margin-top:.5rem; line-height:1.65; }
.meta, .controls, .controls button, .submit { display:flex; align-items:center; flex-wrap:wrap; gap:.4rem; }
.meta, small { color:var(--aira-text-secondary); font-size:.82rem; }
.meta b { color:var(--aira-text-primary); }
.event-label { background:#edf3fc; color:#376094; padding:2px 7px; border-radius:5px; }
.event-label.done { background:#dcf7ed; color:#076244; }
.event-label.cancelled, .event-label.blocked { background:#fff0e9; color:#923e1a; }
time { margin-inline-start:auto; font-size:.77rem; }
.timeline p { margin:5px 0 2px; }
.timeline small { display:block; line-height:1.6; }
.compose { border:1px solid #dae4f1; background:#f7faff; padding:.85rem; border-radius:12px; }
.controls { gap:4px; }
.controls button { padding:.45rem .55rem; min-height:36px; border-radius:6px; font-weight:550; color:#465e7b; }
.controls svg { width:16px; height:16px; }
.controls button[aria-pressed=true] { background:#dfedff; color:#1257ac; }
.controls button:focus-visible { outline:2px solid #2976d7; }
label { gap:5px; }
input[type=date] { width:100%; min-width:0; max-width:100%; padding:7px; border-radius:6px; border:1px solid #ccd8e5; background:white; }
.submit { justify-content:space-between; }
.submit small { flex:1 1 8rem; }
.timeline { padding-left:7px; list-style:none; }
.timeline li { position:relative; padding:0 0 1.15rem 18px; border-left:1px solid #d7e2ef; }
.timeline li:before { content:""; position:absolute; width:9px; height:9px; background:#93adcc; left:-5px; top:5px; border-radius:50%; }
.timeline li:first-child:before { background:#2776cb; box-shadow:0 0 0 3px #e3effe; }
.timeline li:last-child { border-color:transparent; }
.flash { color:#087352; }
[role=alert] { color:#b73736; }
@media(max-width:520px) { .controls button { min-height:42px; padding:.4rem; } }
</style>
