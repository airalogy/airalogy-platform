<script setup lang="ts">
import type { ProjectWork, WorkEvent } from "@/service/api/project-work"
import type { Timing } from "./action-plan"
import DocumentMarkdown from "@/components/common/document-markdown.vue"
import PersonAvatar from "@/components/common/person-avatar.vue"
import { workActivityKey } from "@/utils/workActivity"
import ReplyIcon from "~icons/tabler/arrow-back-up"
import CalendarIcon from "~icons/tabler/calendar-event"
import StatusIcon from "~icons/tabler/circle-check"
import CreateIcon from "~icons/tabler/circle-plus"
import EditIcon from "~icons/tabler/edit"
import { useI18n } from "vue-i18n"
import EvidenceLinks from "./evidence-links.vue"
import WorkReferences from "./work-references.vue"
import WorkReply from "./work-reply.vue"
import WorkSnapshot from "./work-snapshot.vue"

const props = defineProps<{
  events: WorkEvent[]
  total: number
  project?: ProjectWork
  members?: { id: string, name: string }[]
  items?: ProjectWork[]
  canReply: boolean
  busy: boolean
}>()
defineEmits<{ reply: [event: WorkEvent], more: [] }>()
const { t, locale } = useI18n()
const expanded = reactive(new Set<string>())
function toggle(id: string, event: Event) {
  if ((event.target as HTMLDetailsElement).open)
    expanded.add(id)
  else
    expanded.delete(id)
}
function eventState(e: WorkEvent) {
  return e.payload.snapshot?.state || e.payload.state
}
function eventLabel(e: WorkEvent) {
  if (e.payload.schedule_changed)
    return t("page.actions.planChange")
  return t(workActivityKey(e.kind, e.payload.state_changed ? eventState(e) : undefined, e.payload.previous_state))
}
function planText(plan: Timing) {
  const label = plan.plan_week ? t("page.actions.weekOf", { date: plan.plan_week }) : plan.long_term ? t("page.actions.long") : ""
  const end = plan.planned_end ? t("page.myWork.due", { day: plan.planned_end }) : ""
  return [label, end].filter(Boolean).join(" · ") || t("page.actions.unscheduled")
}
function dateText(value: string) {
  return new Date(value).toLocaleString(locale.value, { dateStyle: "short", timeStyle: "short" })
}
function isUpdate(event: WorkEvent) {
  return event.kind === "created" || event.kind === "updated"
}
const decisions = computed(() => new Map(props.events.filter(e => e.kind === "decision").map(e => [e.id, e.payload.body])))
</script>

<template>
  <section class="history">
    <h3>{{ t("page.actions.history") }} <span v-if="total">{{ total }}</span></h3>
    <p v-if="!events.length && !busy" class="secondary">{{ t("page.actions.empty") }}</p>
    <ol class="timeline">
      <li v-for="event in events" :key="event.id" data-testid="work-event">
        <span v-if="isUpdate(event)" class="symbol" aria-hidden="true" :class="event.payload.state_changed && eventState(event)">
          <create-icon v-if="event.kind === 'created'" />
          <calendar-icon v-else-if="event.payload.schedule_changed" />
          <status-icon v-else-if="event.payload.state_changed" />
          <edit-icon v-else />
        </span>
        <person-avatar v-else :name="event.actor || t('common.unknown')" />
        <article :class="{ note: !isUpdate(event) }">
          <header>
            <strong>{{ event.actor || t("common.unknown") }}</strong>
            <span class="event-label">{{ eventLabel(event) }}</span>
            <time :datetime="event.created_at">{{ dateText(event.created_at) }}</time>
          </header>
          <p v-if="event.payload.state_changed && event.payload.previous_state" class="secondary">
            {{ t(`page.projectWork.states.${event.payload.previous_state}`) }} → {{ t(`page.projectWork.states.${eventState(event)}`) }}
          </p>
          <p v-if="event.payload.schedule_changed" class="secondary">
            <template v-if="event.payload.previous_plan">{{ planText(event.payload.previous_plan) }} → </template>
            {{ planText(event.payload.snapshot || event.payload) }}
          </p>
          <p v-else-if="event.kind === 'created' && event.payload.snapshot" class="secondary">{{ planText(event.payload.snapshot) }}</p>
          <work-reply v-if="event.payload.reply_to" :preview="event.payload.reply_preview" />
          <div v-if="event.payload.outcome || event.payload.occurred_at" class="result">
            <b v-if="event.payload.outcome" :class="event.payload.outcome">{{ t(`page.projectWork.outcomes.${event.payload.outcome}`) }}</b>
            <span v-if="event.payload.occurred_at" class="secondary">{{ t('page.projectWork.occurredAt') }} · {{ dateText(event.payload.occurred_at) }}</span>
          </div>
          <document-markdown v-if="event.payload.body || event.payload.reason" :body="event.payload.body || event.payload.reason || ''" format="aimd" />
          <work-references v-if="project && event.payload.body" :body="event.payload.body" :project-uid="project.project_uid" />
          <p v-if="event.payload.rationale">{{ t("page.projectWork.rationale") }} · {{ event.payload.rationale }}</p>
          <p v-if="event.payload.scope">{{ t("page.projectWork.decisionScope") }} · {{ event.payload.scope }}</p>
          <p v-if="event.payload.supersedes" class="secondary">
            {{ t("page.projectWork.replacesDecision") }} {{ decisions.get(event.payload.supersedes) || t('page.projectWork.earlierDecision') }}
          </p>
          <evidence-links v-if="project && event.payload.evidence?.length" :project-id="project.project_id" :model-value="event.payload.evidence" />
          <details v-if="project && event.payload.snapshot" @toggle="toggle(event.id, $event)">
            <summary>{{ t("page.projectWork.version", { revision: event.payload.snapshot.revision }) }}</summary>
            <work-snapshot
              v-if="expanded.has(event.id)" :item="event.payload.snapshot" :members="members || []"
              :items="items || []" :project-id="project.project_id"
            />
          </details>
          <n-button
            v-if="canReply && ['comment', 'progress'].includes(event.kind)" text size="small" type="primary"
            :disabled="busy" data-testid="reply-work-note" @click="$emit('reply', event)"
          >
            <template #icon><reply-icon /></template>{{ t("page.projectWork.reply") }}
          </n-button>
        </article>
      </li>
    </ol>
    <n-button v-if="events.length && events.length < total" text type="primary" :disabled="busy" @click="$emit('more')">
      {{ t("page.actions.more") }}
    </n-button>
  </section>
</template>

<style scoped>
.history { min-width:0; }
h3 { display:flex; align-items:center; gap:8px; margin:0 0 16px; font-size:16px; font-weight:600; }
h3 span { font-size:12px; line-height:20px; min-width:20px; text-align:center; padding:0 5px; color:#526582; background:#eef3fa; border-radius:6px; }
.timeline { padding:0; margin:0; list-style:none; }
.timeline > li { display:grid; position:relative; grid-template-columns:26px minmax(0, 1fr); align-items:start; gap:10px; padding-bottom:18px; }
.timeline > li:not(:last-child)::after { content:""; position:absolute; left:12px; top:30px; bottom:4px; width:2px; background:#e6edf5; }
.symbol { display:grid; place-items:center; width:26px; height:26px; border-radius:50%; background:#f0f4fa; color:#52729c; font-size:16px; }
.symbol.done, .accepted, .passed, .adopted { color:#0b795d; background:#e5f8f1; }
.symbol.blocked, .failed, .rejected { color:#ab3c21; background:#fff1ea; }
article { min-width:0; display:grid; grid-template-columns:minmax(0,1fr); gap:6px; justify-items:start; }
article > * { max-width:100%; }
.note { border:1px solid #dfe7f1; padding:10px 14px; border-radius:10px; gap:10px; }
header, .result { display:flex; flex-wrap:wrap; align-items:center; gap:4px 9px; width:100%; }
header { font-size:14px; min-height:26px; }
.event-label, .secondary, summary { font-size:13px; color:var(--aira-text-secondary); }
time { margin-inline-start:auto; font-size:12px; color:var(--aira-text-secondary); }
.note .event-label, .result b { font-weight:500; font-size:12px; padding:2px 7px; border-radius:5px; }
.note .event-label { color:#345f99; background:#eef4fc; }
p { white-space:pre-wrap; margin:0; line-height:1.6; }
details { width:100%; }
summary { cursor:pointer; width:fit-content; padding:3px 0; }
summary:hover { color:#1257ac; }
@container (max-width: 400px) {
  .note { padding:8px 10px; }
  .timeline > li { gap:7px; }
  header { gap:4px 6px; }
}
</style>
