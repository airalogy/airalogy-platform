<script setup lang="ts">
import type { ChatDocument } from "@/components/aira/chat-document"
import type { TemplateScope } from "@/service/api/document-templates"
import AiraCanvas from "@/components/aira/aira-canvas.vue"
import DraftStatus from "@/components/aira/draft-status.vue"
import DocumentMarkdown from "@/components/common/document-markdown.vue"
import { useOrganizationTranslation } from "@/composables/useOrganizationTranslation"
import { useWorkspaceAira } from "@/composables/useWorkspaceAira"
import { scopeKey, scopeParams, templateError, templateScopes } from "@/service/api/document-templates"
import { createResearchDocument } from "@/service/api/research-documents"
import { createResearchDocumentId } from "@/utils/research-document-id"
import CopyToClip from "@airalogy/components/copy-to-clip.vue"
import { useI18n } from "vue-i18n"
import DocumentSelect from "./document-select.vue"
import SurveySources from "./survey-sources.vue"

const props = defineProps<{ doc: ChatDocument }>()
const emit = defineEmits<{ navigate: [] }>()
const { t, locale } = useI18n()
const aira = useWorkspaceAira()
const { t: audienceText } = useOrganizationTranslation()
const doc = props.doc
const target = toRef(doc, "target")
const picker = toRef(doc, "picker")
const writing = toRef(doc, "writing")
const expanded = ref(false)
const showTranscript = Boolean(doc.transcript) || doc.clipped
const outline = computed(() => Array.from(doc.draft?.body.matchAll(/^##[ \t]+(\S.*)$/gm) || [], m => m[1])
  .filter(title => !doc.draft?.sources?.length || !/^(?:来源|Sources)$/i.test(title))
  .slice(0, 5))
const scopes = ref<TemplateScope[]>([])
const projectId = doc.sourceScope.project_id
const selected = ref(projectId ? `project:${projectId}` : "personal")
const scope = computed(() => scopes.value.find(item => scopeKey(item) === selected.value))
const options = computed(() => scopes.value.map(s => ({ value: scopeKey(s), label: s.name || t("page.documentTemplates.personal") })))
const scopeError = ref(false)
const saveError = ref("")
const canSave = computed(() => doc.draft?.body.trim() && doc.draft.body.length <= 200000 && doc.draft.title.trim()
  && scope.value && !doc.saving && !doc.pending)
const creationId = createResearchDocumentId()
let alive = true
onBeforeUnmount(() => {
  alive = false
})
function navigate() {
  if (aira)
    aira.visible.value = false
  emit("navigate")
}
function finishEdit() {
  writing.value?.flush()
  doc.editing = false
}
async function choose() {
  finishEdit()
  expanded.value = false
  doc.materials = false
  doc.choosing = true
  scopeError.value = false
  saveError.value = ""
  doc.reveal()
  try {
    const result = await templateScopes()
    if (!alive)
      return
    scopes.value = result.items.filter(s => s.can_write && (s.scope_type === "personal"
      || (s.scope_type === "project" && (!projectId || s.project_id === projectId))))
    if (!scope.value)
      selected.value = "personal"
    scopeError.value = !scope.value
    doc.reveal()
  }
  catch { scopeError.value = true }
}
async function confirm() {
  if (!canSave.value || !doc.draft || !scope.value)
    return
  doc.saving = true
  saveError.value = ""
  try {
    if (!await doc.storage.flush() || !alive)
      return
    const saved = await createResearchDocument({
      ...scopeParams(scope.value),
      id: doc.storage.meta?.id || creationId,
      aira_draft_revision: doc.storage.meta?.revision,
      kind: "document",
      body_format: "aimd",
      title: doc.draft.title.trim(),
      body: doc.draft.body,
    })
    if (alive) {
      doc.saved.push({ id: saved.id, title: saved.title, url: saved.project_document_url })
      doc.consumed()
      doc.reveal()
    }
  }
  catch (err) {
    if (!alive)
      return
    const status = (err as { response?: { status?: number } }).response?.status
    doc.uncertain = !status || status >= 500
    saveError.value = doc.uncertain ? t("page.survey.retrySave") : templateError(err, t("page.survey.failed"))
  }
  finally {
    if (alive)
      doc.saving = false
  }
}
</script>

<template>
  <div class="document-turn">
    <div v-for="item in doc.saved" :key="item.id" class="card saved" data-testid="draft-saved">
      <span role="status"><icon-tabler-check /> {{ t("page.survey.saved") }}</span>
      <router-link :to="item.url || { path: '/research-documents', query: { read: item.id, standalone: '1' } }" @click="navigate">
        <icon-tabler-file-text /> {{ item.title }}
      </router-link>
      <router-link :to="{ name: 'research-document-detail', params: { documentId: item.id } }" data-testid="draft-editor" @click="navigate">
        {{ t("page.survey.editSaved") }} <icon-tabler-arrow-right />
      </router-link>
    </div>
    <div v-if="doc.visible" ref="target" class="min-w-0 space-y-3" data-testid="chat-document">
      <details v-if="doc.instructions.length > 1">
        <summary>{{ t("page.survey.earlier") }}</summary>
        <p v-for="(text, i) in doc.instructions.slice(0, -1)" :key="i" class="request">
          {{ text === t("page.survey.summarize") ? t("page.survey.create") : text }}
        </p>
      </details>
      <p v-if="doc.instructions.length" class="request">
        {{ doc.instructions.at(-1) === t("page.survey.summarize") ? t("page.survey.create") : doc.instructions.at(-1) }}
      </p>
      <div class="card space-y-3">
        <div v-if="doc.pending" class="actions text-primary" role="status">
          <n-spin :size="15" /> {{ doc.progress }}
        </div>
        <template v-if="doc.draft">
          <div class="flex items-start gap-2">
            <span class="file"><icon-tabler-file-text /></span>
            <h3 class="m-0 min-w-0 flex-1 pt-1 text-base font-semibold">{{ doc.draft.title }}</h3>
            <copy-to-clip v-if="!doc.editing" :text="`${doc.draft.title}\n\n${doc.draft.body}`" :show-text="false" :button-props="{ quaternary: true, circle: true, size: 'small' }" data-testid="draft-copy" />
          </div>
          <aira-canvas v-if="doc.editing" :doc="doc" @close="finishEdit" @save="choose" />
          <template v-else>
            <div v-if="!expanded" class="outline-list">
              <div v-for="(heading, i) in outline" :key="i">{{ heading }}</div>
              <div v-if="!outline.length" class="line-clamp-3">{{ doc.draft.body.slice(0, 250) }}</div>
            </div>
            <document-markdown v-else :body="doc.draft.body" format="aimd" data-testid="survey-preview" />
            <div class="actions">
              <n-button v-if="!doc.choosing" size="small" secondary type="primary" :disabled="doc.locked" data-testid="open-canvas" @click="doc.editing = true">
                <template #icon><icon-tabler-layout-sidebar-right /></template>
                {{ locale.startsWith("zh") ? "打开画布" : "Open canvas" }}
              </n-button>
              <button type="button" :aria-expanded="expanded" data-testid="draft-preview" @click="expanded = !expanded">
                {{ t(expanded ? "page.survey.hidePreview" : "page.survey.openPreview") }}
                <icon-tabler-chevron-up v-if="expanded" /><icon-tabler-chevron-down v-else />
              </button>
              <button v-if="doc.previous && !doc.choosing && !doc.storage.meta" type="button" :disabled="doc.locked" @click="doc.undo">
                <icon-tabler-history /> {{ t("page.survey.earlier") }}
              </button>
            </div>
          </template>
          <draft-status v-if="!doc.editing" :state="doc.storage" :disabled="doc.locked || doc.editing || doc.choosing" />
          <details v-if="doc.draft.sources?.length">
            <summary>{{ t("page.survey.sourceCount", { count: doc.draft.sources.length }) }}</summary>
            <ol class="list-decimal pl-5 space-y-2">
              <li v-for="(source, i) in doc.draft.sources" :key="i">
                <strong>{{ source.label }}</strong><p v-if="source.excerpt" class="whitespace-pre-wrap">{{ source.excerpt }}</p>
              </li>
            </ol>
          </details>
        </template>
        <p v-if="doc.error" role="alert" class="text-red-700">{{ doc.error }}</p>
        <div v-show="doc.materials" class="materials space-y-2">
          <strong>{{ t("page.survey.materials") }}</strong>
          <p v-if="doc.clipped">{{ t("page.survey.clip") }}</p>
          <label v-if="showTranscript || doc.transcript">{{ t("page.survey.excerpts") }}
            <n-input v-model:value="doc.transcript" type="textarea" :disabled="doc.locked" :autosize="{ minRows: 2, maxRows: 7 }" data-testid="draft-transcript" />
          </label>
          <p v-if="doc.transcript.length > 32000">{{ t("page.survey.trim") }}</p>
          <survey-sources ref="picker" :scope="doc.sourceScope" :locked="doc.locked" :initial="doc.initial" :initial-papers="doc.initialPapers" :excerpts-only="!!projectId" />
          <p class="hint">{{ t("page.survey.processing") }}</p>
        </div>
        <div v-if="doc.choosing" class="destination space-y-2">
          <n-button v-if="scopeError" @click="choose">{{ t("common.retry") }}</n-button>
          <n-spin v-else-if="!scope" :size="16" />
          <template v-else>
            <label class="grid min-w-0 grid-cols-1 gap-1">
              {{ t("page.survey.destination") }}
              <document-select v-model:value="selected" :label="t('page.survey.destination')" :options="options" :disabled="doc.locked" />
            </label>
            <p class="hint" data-testid="document-audience">
              <icon-tabler-lock class="inline-block" />
              {{ audienceText(scope.project_id ? "page.documentBrowse.audienceproject" : "page.documentBrowse.audiencepersonal") }}
            </p>
            <p v-if="scope.project_id" class="hint">{{ t("page.survey.review", { name: scope.name }) }}</p>
          </template>
          <p v-if="saveError" role="alert" class="text-red-700">{{ saveError }}</p>
          <div class="actions">
            <n-button type="primary" :loading="doc.saving" :disabled="!canSave" data-testid="survey-save" @click="confirm">
              {{ t(doc.uncertain ? "common.retry" : "page.survey.confirmSave") }}
            </n-button>
            <n-button :disabled="doc.locked" @click="doc.choosing = false">{{ t("common.cancel") }}</n-button>
          </div>
        </div>
        <template v-else-if="!doc.pending">
          <p v-if="doc.draft && !doc.materials" class="hint">{{ t("page.survey.draftHint") }}</p>
          <div class="actions">
            <n-button v-if="doc.materials || !doc.draft || doc.error" type="primary" :disabled="picker?.sourceLimit || doc.transcript.length > 32000" data-testid="survey-generate" @click="doc.retry">
              {{ t(doc.error ? "common.retry" : doc.draft ? "page.survey.update" : "page.survey.preview") }}
            </n-button>
            <n-button v-if="doc.draft && !doc.materials" :disabled="!doc.draft.title.trim() || !doc.draft.body.trim()" type="primary" data-testid="draft-save-options" @click="choose">{{ t("page.survey.save") }}</n-button>
            <n-button v-if="!doc.active" @click="doc.resume">{{ t("page.survey.refine") }}</n-button>
            <button v-if="doc.materials && doc.draft" type="button" @click="doc.materials = false">{{ t("common.cancel") }}</button>
            <button type="button" class="muted" data-testid="draft-discard" :disabled="doc.locked" @click="doc.discard">{{ t(doc.draft ? "page.survey.discard" : "common.cancel") }}</button>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped>
.document-turn { min-width: 0; padding: 0 2px 14px; font-size: 14px; line-height: 1.55; overflow-wrap: anywhere; }
.card { padding: 14px; border-radius: 14px; border: 1px solid #dbe5f3; background: #fff; box-shadow: 0 3px 10px #183f7710; color:#192f4b; }
.request { width: fit-content; max-width: 90%; margin-left: auto; border-radius: 14px 14px 4px 14px; padding: 9px 13px; background:#edf4ff; }
.file { flex:none; display:grid; place-items:center; width:32px; height:32px; border-radius:9px; color:#1460ca; background:#eef5ff; font-size:19px; }
.actions { display:flex; align-items:center; flex-wrap:wrap; gap:6px 12px; }
button:not(.n-button), .saved a, .saved span { display:inline-flex; align-items:center; gap:4px; font-size:13px; min-height:32px; color:#145db8; }
button.muted:not(.n-button), .hint, summary { font-size:13px; color:#566c87; }
summary { cursor:pointer; padding-block:6px; }
button:disabled { opacity:.5; }
button:enabled:hover, .saved a:hover { text-decoration:underline; }
.outline-list { padding-left:12px; border-left:2px solid #e1ebfa; color:#405774; }
.outline-list div + div { margin-top:5px; }
.saved { display:grid; gap:4px; margin-block:12px; }
.saved span { color:#087858; }
.saved a:first-of-type { font-size:15px; font-weight:600; }
.saved svg { flex:none; }
.materials label { display:grid; gap:4px; }
@media (pointer:coarse) { button:not(.n-button), summary { min-height:40px; } }
</style>
