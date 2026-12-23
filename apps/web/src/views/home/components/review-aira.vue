<script setup lang="ts">
import type { ReviewTurn, ReviewWindow } from "@/service/api/activity-review"
import type { CalendarPeriod } from "@/utils/activity-review-period"
import ContextAiraPanel from "@/components/common/context-aira-panel.vue"
import { groupReviewFindings } from "@/service/api/activity-review"
import AiraReply from "@airalogy/components/chat/modules/aira-reply.vue"
import SendIcon from "~icons/tabler/arrow-up"
import TrendIcon from "~icons/tabler/chart-line"
import CheckIcon from "~icons/tabler/checklist"
import ReportIcon from "~icons/tabler/file-text"
import ScopeIcon from "~icons/tabler/focus-2"
import BlockerIcon from "~icons/tabler/road-sign"
import { useI18n } from "vue-i18n"
import ReviewSourceList from "./review-source-list.vue"

const props = defineProps<{
  scope: (string | undefined)[]
  period: CalendarPeriod | "custom"
  window: ReviewWindow
  ready: boolean
  turns: ReviewTurn[]
  pending: string
  error: string
  retry?: () => unknown
  calendarOnly: boolean
  reports: boolean
}>()
const emit = defineEmits<{ ask: [interpret: boolean], stop: [], adjust: [], report: [] }>()
const question = defineModel<string>({ required: true })
const detectScope = defineModel<boolean>("detectScope", { required: true })
const { t, locale } = useI18n()
const composer = ref<HTMLTextAreaElement>()
const stream = ref<HTMLElement>()
const suggestions = [
  { key: "askProgress", icon: TrendIcon },
  { key: "askBlockers", icon: BlockerIcon },
  { key: "askFollowUp", icon: CheckIcon },
] as const
const dates = computed(() => {
  const { date_from: from, date_to: to } = props.window
  if (!from || !to || from > to)
    return t("page.activityReview.invalidDates")
  return new Intl.DateTimeFormat(locale.value, { dateStyle: "medium", timeZone: "UTC" }).formatRange(new Date(from), new Date(to))
})
const canSend = computed(() => !!question.value.trim() && props.ready && !props.pending)
const reportAction = computed(() => t("page.activityReview.draft", { type: t(`writing.${props.period}`).toLocaleLowerCase(locale.value) }))
function fill(prompt: string) {
  detectScope.value = false
  question.value = prompt
  composer.value?.focus()
}
function send() {
  if (canSend.value)
    emit("ask", props.calendarOnly || detectScope.value)
}
function onEnter(event: KeyboardEvent) {
  if (event.isComposing || event.shiftKey || event.keyCode === 229)
    return
  event.preventDefault()
  send()
}
const messages = computed(() => props.turns.map(turn => ({
  ...turn,
  groups: groupReviewFindings(turn.report),
})))
watch([() => props.turns, () => props.pending], async () => {
  await nextTick()
  const last = stream.value?.lastElementChild
  if (stream.value && last instanceof HTMLElement)
    stream.value.scrollTop = last.offsetTop
})
</script>

<template>
  <context-aira-panel :title="t('page.activityReview.title')" handles-field-selection enabled-for-scope>
    <div class="review-chat" data-testid="review-aira-panel">
      <header class="scope" data-testid="review-aira-scope">
        <div><scope-icon aria-hidden="true" />{{ t("page.activityReview.activeScope") }}
          <n-button size="small" text type="primary" @click="emit('adjust')">{{ t("workCenter.adjust") }}</n-button>
        </div>
        <strong :title="scope.join(' / ')">{{ scope.join(' / ') }}</strong>
        <span>{{ dates }}</span>
      </header>
      <div ref="stream" class="stream" aria-live="polite">
        <section v-if="!turns.length && !pending && !calendarOnly" class="starters">
          <h3>{{ t("page.activityReview.starters") }}</h3>
          <button v-for="item in suggestions" :key="item.key" type="button" :data-testid="`review-${item.key}`" @click="fill(t(`page.activityReview.${item.key}`))">
            <component :is="item.icon" aria-hidden="true" />{{ t(`page.activityReview.${item.key}`) }}
          </button>
          <button v-if="reports" type="button" :disabled="!ready" data-testid="review-aira-report" @click="emit('report')">
            <report-icon aria-hidden="true" />{{ reportAction }}
          </button>
        </section>
        <article v-for="({ question: prompt, report, groups }, index) in messages" :key="index" class="turn">
          <p class="bubble">{{ prompt }}</p>
          <p class="meta">{{ t("page.activityReview.coverage", { count: report.reviewed, total: report.total }) }}</p>
          <p v-if="!report.findings.length">{{ t(report.total ? "page.activityReview.noFinding" : "page.activityReview.empty") }}</p>
          <section v-for="[key, group] in groups" :key="key">
            <h3 v-if="!window.project_id">{{ key === 'cross' ? t('page.activityReview.crossProject') : group.title }}</h3>
            <div v-for="(finding, i) in group.findings" :key="i" class="finding">
              <strong>{{ t(finding.category === 'plan' ? 'writing.plan' : `page.activityReview.${finding.category || 'observation'}`) }}</strong>
              <aira-reply :source="finding.text" />
              <review-source-list :sources="finding.sources" show-date show-member />
            </div>
          </section>
          <n-button v-if="reports && !pending && index === turns.length - 1 && report.findings.length" secondary type="primary" data-testid="review-aira-report" @click="emit('report')">
            <template #icon><report-icon /></template>
            {{ reportAction }}
          </n-button>
        </article>
        <div v-if="pending">
          <p class="bubble">{{ pending }}</p>
          <p class="status" role="status">
            <n-spin :size="16" />{{ t("page.activityReview.analyzing") }}
            <n-button size="small" text @click="emit('stop')">{{ t("writing.stop") }}</n-button>
          </p>
        </div>
      </div>
      <footer>
        <div v-if="error" class="warning" role="alert">
          {{ t(`page.activityReview.${error}`) }}
          <n-button v-if="retry" text type="primary" @click="retry()">{{ t("common.retry") }}</n-button>
          <n-button v-else text type="primary" @click="emit('adjust')">{{ t("workCenter.adjust") }}</n-button>
        </div>
        <form @submit.prevent="send">
          <textarea
            ref="composer" v-model="question" rows="3" maxlength="4000" :readonly="!!pending" data-testid="review-aira-input"
            :aria-label="t('page.activityReview.prompt')" :placeholder="t(turns.length ? 'page.activityReview.followUp' : 'page.activityReview.prompt')"
            @keydown.enter="onEnter"
          />
          <div class="actions">
            <n-checkbox v-if="question.trim() && !calendarOnly" v-model:checked="detectScope" size="small" :disabled="!!pending" data-testid="review-aira-detect">
              {{ t("page.activityReview.interpretQuestion") }}
            </n-checkbox>
            <span v-else>{{ t(calendarOnly ? "page.activityReview.calendarOnly" : "page.activityReview.selectedScope") }}</span>
            <n-button attr-type="submit" type="primary" circle :disabled="!canSend" data-testid="review-aira-send" :aria-label="t('writing.send')" :title="t('writing.send')">
              <template #icon><send-icon /></template>
            </n-button>
          </div>
        </form>
        <small>{{ t("page.activityReview.privacy") }}</small>
      </footer>
    </div>
  </context-aira-panel>
</template>

<style scoped>
.review-chat { display: flex; flex-direction: column; flex: 1; min-height: 0; color: var(--aira-text-primary); font-size: 14px; line-height: 1.55; }
.scope { display: grid; gap: 3px; margin: 14px; padding: 12px 14px; border-radius: 12px; background: #f2f7ff; overflow: auto; max-height: 28%; flex: none; }
.scope div, .status, .actions, .starters button { display: flex; gap: 8px; align-items: center; }
.scope div { color: #29588e; font-size: 13px; margin-bottom: 3px; }
.scope strong { overflow-wrap: anywhere; }
.scope .n-button, .status .n-button, .actions .n-button:last-child { margin-left: auto; }
.scope span, .meta, .status, .actions span, small { color: var(--aira-text-secondary); font-size: 13px; }
.stream { position: relative; min-height: 0; flex: 1; overflow: auto; overscroll-behavior: contain; padding: 0 15px 16px; overflow-wrap: anywhere; }
.starters { display: grid; gap: 8px; }
h3 { margin: 8px 0 3px; font-size: 15px; font-weight: 600; }
.starters button { text-align: start; padding: 11px; border: 1px solid #dfe6f0; border-radius: 10px; }
.starters button:hover, .starters button:focus-visible { border-color: #8cb7f1; color: #155ab7; background: #f6faff; }
.starters svg, .scope svg { width: 18px; height: 18px; flex: none; color: #346bc1; }
.bubble { background: #e9f2ff; max-width: 92%; width: fit-content; margin: 0 0 12px auto; white-space: pre-wrap; padding: 9px 13px; border-radius: 13px 13px 3px 13px; }
.turn { margin-bottom: 22px; }
.finding { display: grid; grid-template-columns: minmax(0, 1fr); gap: 6px; margin: 12px 0 18px; }
.finding > strong { color: #28548b; font-size: 13px; }
footer { padding: 10px 14px max(12px, env(safe-area-inset-bottom)); }
form { border: 1px solid #cdd9e8; border-radius: 14px; padding: 11px; }
form:focus-within { border-color: #4588e2; box-shadow: 0 0 0 3px #327dff15; }
textarea { width: 100%; display: block; outline: none; resize: none; font: inherit; }
.actions { margin-top: 6px; }
.warning { background: #fff5e9; border-radius: 8px; padding: 8px; margin-bottom: 8px; color: #884514; }
small { display: block; margin-top: 7px; font-size: 12px; }
@media (max-height: 560px) {
  .scope { margin-block: 6px; padding-block: 6px; }
  .scope div { display: none; }
  footer { padding-top: 0; }
  textarea { height: 2.9em; }
}
</style>
