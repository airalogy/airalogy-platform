<script setup lang="ts">
import type { ReviewReport, ReviewSource, ReviewWindow } from "@/service/api/activity-review"
import type { CalendarPeriod } from "@/utils/activity-review-period"
import { reviewApi } from "@/service/api/activity-review"
import { createResearchDocument } from "@/service/api/research-documents"
import { activityReportBody } from "@/utils/activityReport"
import { createResearchDocumentId } from "@/utils/research-document-id"
import CodexWriting from "@/views/external-access/components/codex-writing.vue"
import FileIcon from "~icons/tabler/file-text"
import SparklesIcon from "~icons/tabler/sparkles"
import { useI18n } from "vue-i18n"

const props = defineProps<{
  period: CalendarPeriod | "custom"
  window: ReviewWindow
  scope: string
  ai: boolean
  disabled: boolean
  quickStart?: boolean
  analysis?: ReviewReport
}>()
const emit = defineEmits<{ started: [], adjust: [] }>()
const { t, locale } = useI18n()
const router = useRouter()
const type = computed(() => t(`writing.${props.period}`))
const label = computed(() => t("writing.generate", { type: type.value.toLocaleLowerCase(locale.value) }))
const reusable = computed(() => props.analysis?.findings.length && props.analysis.findings.every(finding =>
  finding.sources.every(source => source.day >= props.window.date_from && source.day <= props.window.date_to),
))
const dates = computed(() => [props.window.date_from, props.window.date_to].join(" – "))
const open = ref(false)
const busy = ref(false)
const saving = ref(false)
const title = ref("")
const draft = ref("")
const count = ref(0)
const problem = ref("")
const prepared = ref(false)
let request: AbortController | undefined
let creation: { key: string, id: string } | undefined
function stop() {
  request?.abort()
  busy.value = false
}
onScopeDispose(stop)
watch(() => JSON.stringify([props.window, props.period]), () => {
  stop()
  open.value = false
  prepared.value = false
  problem.value = ""
})
function start() {
  if (!prepared.value)
    title.value = `${type.value} · ${dates.value}`
  open.value = true
  emit("started")
}
defineExpose({ start })
watch(() => props.quickStart && !props.disabled, (ready) => {
  if (ready)
    start()
}, { immediate: true })

async function activities(signal: AbortSignal): Promise<ReviewReport> {
  const items: ReviewSource[] = []
  for (;;) {
    const result = await reviewApi.detail(props.window, items.length, signal)
    items.push(...result.items)
    if (!result.has_more)
      break
    if (items.length >= 1000 || !result.items.length)
      throw new RangeError("Report exceeds the drafting limit")
  }
  return {
    reviewed: items.length,
    total: items.length,
    findings: items.map(source => ({
      category: "observation",
      text: [source.day, source.member, source.project, source.title].join(" · "),
      sources: [source],
    })),
  }
}
async function prepare(mode: "aira" | "analysis" | "list" | "manual") {
  if (busy.value || saving.value)
    return
  problem.value = ""
  busy.value = true
  const controller = new AbortController()
  request = controller
  try {
    let report: ReviewReport = { total: 0, reviewed: 0, findings: [] }
    if (mode === "aira")
      report = await reviewApi.analyze({ ...props.window, period_only: true }, t("writing.reportPrompt", { type: type.value }), locale.value, controller.signal)
    else if (mode === "analysis" && props.analysis)
      report = props.analysis
    else if (mode === "list")
      report = await activities(controller.signal)
    if (controller.signal.aborted)
      return
    const result = activityReportBody([dates.value, props.scope].join(" · "), report, {
      progress: t("writing.progress"),
      blocker: t("writing.blocker"),
      plan: t("writing.plan"),
      suggestion: t("page.activityReview.suggestion"),
      evidence: t("writing.evidence"),
      verify: t("writing.verify"),
    })
    if (result.body.length > 200_000)
      throw new RangeError("Report exceeds the drafting limit")
    draft.value = result.body
    count.value = result.count
    prepared.value = true
    if (!result.count && mode !== "manual")
      problem.value = t(report.total ? "page.activityReview.noFinding" : "writing.empty")
  }
  catch (error) {
    if (!controller.signal.aborted)
      problem.value = t(error instanceof RangeError ? "writing.reportLimit" : "writing.reportError")
  }
  finally {
    if (request === controller)
      busy.value = false
  }
}
async function save() {
  if (saving.value || !draft.value.trim() || !title.value.trim())
    return
  saving.value = true
  problem.value = ""
  const data = {
    scope_type: "personal" as const,
    kind: "progress" as const,
    body_format: "aimd" as const,
    title: title.value.trim(),
    body: draft.value,
    collection: t("writing.reportCollection"),
    tags: [type.value, dates.value],
  }
  const key = JSON.stringify(data)
  if (creation?.key !== key)
    creation = { key, id: createResearchDocumentId() }
  try {
    const result = await createResearchDocument({ ...data, id: creation.id })
    open.value = false
    await router.push({ name: "research-document-detail", params: { documentId: result.id }, query: { from: "work-reports", writing: props.ai ? "1" : undefined } })
  }
  catch {
    problem.value = t("writing.reportSaveError")
  }
  finally {
    saving.value = false
  }
}
</script>

<template>
  <n-button type="primary" secondary :disabled="disabled" data-testid="review-create-report" @click="start">
    <template #icon>
      <file-icon />
    </template>{{ label }}
  </n-button>
  <n-modal
    :show="open" preset="card" class="aira-dialog" style="--aira-dialog-width: 42rem"
    :title="label" :closable="!saving" :mask-closable="!saving" :close-on-esc="!saving"
    @update:show="value => { open = value; if (!value) stop() }"
  >
    <div class="report-draft" data-testid="review-report-draft">
      <header>
        <strong>{{ dates }}</strong><span>{{ scope }}</span>
        <n-button v-if="!busy && !prepared" text type="primary" class="adjust" @click="open = false; emit('adjust')">
          {{ t("workCenter.adjust") }}
        </n-button>
      </header>
      <p v-if="problem" role="alert">
        {{ problem }}
      </p>
      <template v-if="prepared">
        <n-input v-model:value="title" :disabled="saving" :maxlength="512" :input-props="{ 'aria-label': t('writing.reportTitle') }" />
        <n-input v-model:value="draft" data-testid="report-body" type="textarea" :disabled="saving" :maxlength="200000" :input-props="{ 'aria-label': t('writing.reportBody') }" />
        <small v-if="count">{{ t("writing.sourceCount", { count }) }}</small>
      </template>
      <div v-else-if="busy" class="choices" role="status">
        <n-spin :size="18" />{{ t("writing.generating") }}<n-button text @click="stop">
          {{ t("writing.stop") }}
        </n-button>
      </div>
      <template v-else>
        <strong>{{ t("writing.prepare") }}</strong>
        <p v-if="ai">
          {{ t("writing.reportHint") }}
        </p>
        <div class="choices">
          <n-button v-if="ai" type="primary" data-testid="report-ai" @click="prepare('aira')">
            <template #icon>
              <sparkles-icon />
            </template>{{ t("writing.draft") }}
          </n-button>
          <codex-writing :window="window" :period="period" :label="scope" :disabled="disabled" />
          <n-button v-if="reusable" @click="prepare('analysis')">
            {{ t("writing.editExisting") }}
          </n-button>
          <n-button data-testid="report-list" @click="prepare('list')">
            {{ t("writing.outline") }}
          </n-button>
          <n-button data-testid="report-manual" @click="prepare('manual')">
            {{ t("writing.manual") }}
          </n-button>
        </div>
      </template>
      <small>{{ t("writing.private") }}</small>
    </div>
    <template v-if="prepared" #footer>
      <div class="choices footer">
        <n-button :disabled="saving" @click="prepared = false; problem = ''">
          {{ t("writing.dismiss") }}
        </n-button>
        <n-button type="primary" data-testid="report-save" :disabled="!draft.trim() || !title.trim()" :loading="saving" @click="save">
          {{ t("writing.save") }}
        </n-button>
      </div>
    </template>
  </n-modal>
</template>

<style scoped>
.report-draft { display:grid; grid-template-columns:minmax(0, 1fr); gap:12px; color:#314763; }
.report-draft header { display:grid; gap:2px; background:#f2f6fc; border-radius:10px; padding:12px 14px; overflow-wrap:anywhere; }
.adjust { justify-self:start; margin-top:.45rem; }
.report-draft header span, small { color:#546982; font-size:13px; }
.report-draft :deep(textarea) { min-height:min(36dvh, 360px) !important; line-height:1.65; }
.choices { display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
.footer { justify-content:flex-end; }
[role=alert] { color:#98500c; }
@media(max-width:540px) { .report-draft .choices > :deep(.n-button) { width:100%; min-height:42px; } }
</style>
