<script setup lang="ts">
import type { TemplateScope } from "@/service/api/document-templates"
import type { ResearchDocument } from "@/service/api/research-documents"
import type { SurveyDraft } from "@/service/api/survey-notes"
import AimdWriting from "@/components/common/aimd-writing.vue"
import DocumentMarkdown from "@/components/common/document-markdown.vue"
import { scopeKey, scopeParams, templateError, templateScopes } from "@/service/api/document-templates"
import { fetchPapers } from "@/service/api/knowledge"
import { createResearchDocument, getResearchDocument } from "@/service/api/research-documents"
import { appendSurvey, previewSurvey } from "@/service/api/survey-notes"
import { createResearchDocumentId } from "@/utils/research-document-id"
import { useI18n } from "vue-i18n"
import DocumentAudience from "./document-audience.vue"
import DocumentSelect from "./document-select.vue"

const props = defineProps<{ transcript?: string, references?: string[], projectId?: string, document?: ResearchDocument }>()
const emit = defineEmits<{ close: [], saved: [doc: ResearchDocument] }>()
const { t, locale } = useI18n()
const base = shallowRef(props.document)
const conversation = ref(props.transcript || "")
const references = ref((props.references || []).join("\n"))
const instruction = ref(props.transcript ? t("page.survey.summarize") : "")
const draft = ref<SurveyDraft>()
const previousDraft = ref("")
const refining = ref(false)
const pending = ref<"generate" | "save" | "reload">()
const error = ref("")
const conflict = ref(false)
const uncertain = ref(false)
const creationId = createResearchDocumentId()
const controller = new AbortController()
const scopes = ref<TemplateScope[]>([])
const selected = ref(props.projectId ? `project:${props.projectId}` : "personal")
const scope = computed(() => base.value || scopes.value.find(item => scopeKey(item) === selected.value))
const scopeOptions = computed(() => scopes.value.map(item => ({ value: scopeKey(item), label: item.name || t("page.documentTemplates.personal") })))
const query = ref("")
const paperIds = ref<string[]>([])
const paperOptions = ref<{ value: string, label: string }[]>([])
const catalogError = ref(false)
const scopeError = ref(false)
const requery = ref(0)
const locked = computed(() => Boolean(pending.value || uncertain.value))
const referenceLines = computed(() => references.value.split(/\r?\n/).map(line => line.trim()).filter(Boolean))
const sourceLimit = computed(() => paperIds.value.length > 12 || referenceLines.value.length > 24
  || referenceLines.value.some(line => line.length > 3000) || referenceLines.value.join("").length > 24000)
const scopeLabel = computed(() => base.value?.scope_name || scopeOptions.value.find(s => s.value === selected.value)?.label || "")
const canGenerate = computed(() => scope.value && !sourceLimit.value && instruction.value.trim()
  && conversation.value.length <= 32000 && previousDraft.value.length <= 24000 && !locked.value && !conflict.value)
const canSave = computed(() => draft.value?.body.trim() && draft.value.body.length <= 200000 && draft.value.title.trim() && scope.value && !pending.value && !conflict.value)
let alive = true
onBeforeUnmount(() => {
  alive = false
  controller.abort()
})

async function loadScopes() {
  scopeError.value = false
  if (base.value)
    return
  try {
    const result = await templateScopes()
    if (!alive)
      return
    scopes.value = result.items.filter(s => s.can_write && (s.scope_type === "personal"
      || (s.scope_type === "project" && (!props.projectId || s.project_id === props.projectId))))
    if (!scope.value)
      selected.value = "personal"
  }
  catch { scopeError.value = true }
}
onMounted(loadScopes)

watch([scope, query, requery], ([current], _, cleanup) => {
  let valid = true
  catalogError.value = false
  const timer = setTimeout(async () => {
    if (!current)
      return
    try {
      const result = await fetchPapers({ ...scopeParams(current), q: query.value, pageSize: 25 })
      if (!valid)
        return
      const retained = paperOptions.value.filter(p => paperIds.value.includes(p.value))
      const options = result.items.filter(p => p.visibility !== "restricted").map(p => ({ value: p.id, label: p.paper.title }))
      paperOptions.value = [...new Map([...retained, ...options].map(p => [p.value, p])).values()]
    }
    catch {
      if (valid)
        catalogError.value = true
    }
  }, 180)
  cleanup(() => {
    valid = false
    clearTimeout(timer)
  })
}, { immediate: true })

function changeScope(key: string) {
  refining.value = false
  selected.value = key
  paperIds.value = []
  paperOptions.value = []
  query.value = ""
  draft.value = undefined
  previousDraft.value = ""
}
function refine() {
  if (!draft.value)
    return
  previousDraft.value = `${draft.value.title}\n\n${draft.value.body}`
  instruction.value = ""
  refining.value = true
}
async function generate() {
  if (!canGenerate.value)
    return
  pending.value = "generate"
  error.value = ""
  try {
    const result = await previewSurvey({
      locale: locale.value,
      instruction: instruction.value.trim(),
      conversation: conversation.value,
      previous_draft: previousDraft.value,
      references: referenceLines.value,
      paper_ids: paperIds.value,
      document_id: base.value?.id,
      expected_revision: base.value?.revision,
      project_id: base.value ? undefined : scope.value?.project_id,
    }, controller.signal)
    if (alive) {
      draft.value = result
      refining.value = false
      previousDraft.value = ""
    }
  }
  catch (err) { showError(err) }
  finally { pending.value = undefined }
}
function showError(err: unknown) {
  if (!alive)
    return
  const status = (err as { response?: { status?: number } }).response?.status
  conflict.value = status === 409 && Boolean(base.value)
  error.value = conflict.value ? t("page.survey.conflict") : templateError(err, t("page.survey.failed"))
}
async function reload() {
  if (!base.value)
    return
  pending.value = "reload"
  try {
    const latest = await getResearchDocument(base.value.id)
    if (!latest.can_edit || latest.meeting_id)
      throw new Error("Unavailable")
    base.value = latest
    if (draft.value)
      previousDraft.value = `${draft.value.title}\n\n${draft.value.body}`
    draft.value = undefined
    conflict.value = false
    error.value = ""
  }
  catch (err) { showError(err) }
  finally { pending.value = undefined }
}
async function confirm() {
  if (!canSave.value || !draft.value || !scope.value)
    return
  pending.value = "save"
  error.value = ""
  try {
    const saved = base.value
      ? await appendSurvey(base.value, draft.value, t("page.survey.append"))
      : await createResearchDocument({
        ...scopeParams(scope.value),
        id: creationId,
        kind: "document",
        body_format: "aimd",
        title: draft.value.title.trim(),
        body: draft.value.body,
      })
    if (alive)
      emit("saved", saved)
  }
  catch (err) {
    const status = (err as { response?: { status?: number } }).response?.status
    uncertain.value = !status || status >= 500
    showError(err)
  }
  finally { pending.value = undefined }
}
</script>

<template>
  <n-modal :show="true" preset="card" class="aira-dialog" style="--aira-dialog-width: 48rem" :title="t(base ? 'page.survey.continue' : 'page.survey.create')" :mask-closable="false" :closable="!pending" :close-on-esc="!pending" @update:show="v => !v && emit('close')">
    <div class="space-y-4" data-testid="survey-dialog">
      <p v-if="base" class="m-0">{{ base.title }} · {{ scopeLabel }} · v{{ base.revision }}</p>
      <label v-else class="block">{{ t("page.survey.destination") }}
        <document-select :value="selected" :label="t('page.survey.destination')" :options="scopeOptions" :disabled="locked" @update:value="changeScope" />
      </label>
      <n-button v-if="scopeError" @click="loadScopes">{{ t("common.retry") }}</n-button>
      <document-audience v-if="scope" :scope="scope" :name="scopeLabel" compact />
      <template v-if="!draft || refining">
        <details v-if="previousDraft"><summary>{{ t("page.survey.previous") }}</summary>
          <n-input v-model:value="previousDraft" type="textarea" :disabled="locked" :aria-label="t('page.survey.previous')" :autosize="{ minRows: 3, maxRows: 7 }" />
        </details>
        <details v-if="props.transcript"><summary>{{ t("page.survey.excerpts") }}</summary>
          <n-input v-model:value="conversation" type="textarea" :disabled="locked" :aria-label="t('page.survey.excerpts')" :autosize="{ minRows: 3, maxRows: 8 }" />
          <span v-if="conversation.length > 32000">{{ t("page.survey.trim") }}</span>
        </details>
        <label class="block">{{ t("page.survey.question") }}
          <n-input v-model:value="instruction" type="textarea" :disabled="locked" :maxlength="4000" :autosize="{ minRows: 2, maxRows: 5 }" :placeholder="t('page.survey.questionHint')" data-testid="survey-question" />
        </label>
        <label class="block">{{ t("page.survey.papers") }}
          <n-select v-model:value="paperIds" multiple filterable remote clearable :max-tag-count="3" :options="paperOptions" :disabled="locked" :placeholder="t('page.survey.paperHint')" @search="q => query = q" />
        </label>
        <n-button v-if="catalogError" text @click="requery++">{{ t("page.survey.retryPapers") }}</n-button>
        <label class="block">{{ t("page.survey.references") }}
          <n-input v-model:value="references" type="textarea" :disabled="locked" :autosize="{ minRows: 2, maxRows: 6 }" :placeholder="t('page.survey.refHint')" data-testid="survey-references" />
        </label>
        <p v-if="sourceLimit" role="alert">{{ t("page.survey.sourceLimit") }}</p>
        <p v-if="previousDraft.length > 24000" role="alert">{{ t("page.survey.trimPrevious") }}</p>
        <p class="aira-type-meta">{{ t("page.survey.processing") }}</p>
        <n-button type="primary" :loading="pending === 'generate'" :disabled="!canGenerate" data-testid="survey-generate" @click="generate">{{ t("page.survey.preview") }}</n-button>
        <n-button v-if="draft" quaternary :disabled="locked" @click="refining = false">{{ t("common.cancel") }}</n-button>
      </template>
      <template v-else>
        <label class="block">{{ t("page.survey.title") }}<n-input v-model:value="draft.title" :disabled="locked" :maxlength="240" /></label>
        <section>
          <h3 class="mb-2 font-semibold">{{ t(base ? "page.survey.addition" : "page.survey.body") }}</h3>
          <document-markdown :body="draft.body" format="aimd" data-testid="survey-preview" />
          <details v-if="draft.sources?.length" class="mt-3">
            <summary>{{ t("page.survey.checkSources") }}</summary>
            <ol class="list-decimal space-y-2 pl-6">
              <li v-for="(source, i) in draft.sources" :key="i"><strong>{{ source.label }}</strong><p v-if="source.excerpt" class="whitespace-pre-wrap break-words">{{ source.excerpt }}</p></li>
            </ol>
          </details>
          <details class="mt-3"><summary>{{ t("page.survey.edit") }}</summary>
            <aimd-writing v-model="draft.body" :disabled="locked" :label="t('page.survey.edit')" data-testid="survey-body" />
          </details>
        </section>
        <p class="aira-type-meta">{{ t("page.survey.review", { name: scopeLabel }) }}</p>
        <div class="flex flex-wrap gap-2">
          <n-button type="primary" :loading="pending === 'save'" :disabled="!canSave" data-testid="survey-save" @click="confirm">{{ t(base ? "page.survey.append" : "page.survey.save") }}</n-button>
          <n-button :disabled="locked || conflict" @click="refine">{{ t("page.survey.refine") }}</n-button>
        </div>
      </template>
      <n-alert v-if="error" type="error" role="alert">{{ error }}
        <n-button v-if="conflict" @click="reload">{{ t("page.survey.reload") }}</n-button>
      </n-alert>
    </div>
  </n-modal>
</template>
