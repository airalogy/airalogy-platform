<script setup lang="ts">
import type { ResearchDocument } from "@/service/api/research-documents"
import type { SectionLink } from "@/service/request/aira-stream"
import type { WritingSnapshot } from "@/utils/documentWriting"
import DocumentMarkdown from "@/components/common/document-markdown.vue"
import { useOrganizationTranslation } from "@/composables/useOrganizationTranslation"
import { useWorkspaceAira } from "@/composables/useWorkspaceAira"
import { fetchResearchFile } from "@/service/api/knowledge"
import { getResearchDocument, pinProjectDocument } from "@/service/api/research-documents"
import { useInstanceStore } from "@/store/modules/instance"
import { documentBrowseQuery, documentHeadingLength, localDocumentDate } from "@/utils/documentBrowse"
import { revealDocumentSection } from "@/utils/documentWriting"
import { AimdRecorderWysiwygSurface } from "@airalogy/aimd-recorder"
import { useI18n } from "vue-i18n"
import DocumentAudience from "./document-audience.vue"
import DocumentWriting from "./document-writing.vue"

const props = defineProps<{ id: string, previous: boolean, next: boolean, pending?: boolean }>()
const emit = defineEmits<{ previous: [], next: [], close: [] }>()
const { locale } = useI18n()
const { t } = useOrganizationTranslation()
const route = useRoute()
const instance = useInstanceStore()
const editorQuery = computed(() => ({
  ...documentBrowseQuery(route.query),
  browse: route.query.standalone === "1" ? "single" : "1",
  ...(route.name === "project-documents" ? { projectUid: route.params.projectUid, labUid: route.params.labUid } : {}),
}))
const doc = ref<ResearchDocument>()
// Only elide an exact duplicate heading in this view, never in stored AIMD.
const readerBody = computed(() => {
  const body = doc.value?.body || ""
  return body.slice(documentHeadingLength(body, doc.value?.title))
})
const pinBusy = ref(false)
const pinFailed = ref(false)
async function togglePin() {
  const current = doc.value
  if (!current || pinBusy.value)
    return
  pinBusy.value = true
  pinFailed.value = false
  try {
    current.overview_pin = (await pinProjectDocument(current.id, !current.overview_pin)).pinned
  }
  catch {
    pinFailed.value = true
  }
  finally {
    pinBusy.value = false
  }
}
const surveyOpen = ref(false)
// Keep the conversation in this reader only, never across documents.
const surveyMounted = ref(false)
watch(surveyOpen, (open) => {
  if (open)
    surveyMounted.value = true
})
const router = useRouter()
const aira = useWorkspaceAira()!
const researchAvailable = computed(() => doc.value?.can_edit && !doc.value.meeting_id && instance.aiEnabled)
watchEffect((cleanup) => {
  if (!researchAvailable.value || !doc.value)
    return
  const action = {
    title: doc.value.title,
    open: () => {
      surveyOpen.value = true
    },
  }
  aira.readerAction.value = action
  cleanup(() => {
    if (aira.readerAction.value === action)
      aira.readerAction.value = undefined
  })
})
async function reviewDraft() {
  if (!doc.value)
    return
  surveyOpen.value = false
  await router.push({ name: "research-document-detail", params: { documentId: doc.value.id }, query: editorQuery.value })
}
const loading = ref(false)
const error = ref("")
const heading = ref<HTMLElement>()
const bodyEl = ref<HTMLElement>()
function locateSection(section: SectionLink, snapshot: WritingSnapshot) {
  return doc.value?.revision === snapshot.revision && doc.value.body === snapshot.body
    && revealDocumentSection(bodyEl.value, section, readerBody.value !== snapshot.body ? heading.value : undefined)
}
const readerRoot = ref<HTMLElement>()
const denyCollector = () => false
let sequence = 0
async function load() {
  surveyOpen.value = false
  surveyMounted.value = false
  const ticket = ++sequence
  loading.value = true
  doc.value = undefined
  error.value = ""
  try {
    const result = await getResearchDocument(props.id)
    if (ticket === sequence) {
      doc.value = result
      await nextTick()
      if (ticket !== sequence)
        return
      readerRoot.value?.scrollIntoView({ block: "start" })
      heading.value?.focus({ preventScroll: true })
    }
  }
  catch {
    if (ticket === sequence)
      error.value = t("page.researchDocuments.failed")
  }
  finally {
    if (ticket === sequence)
      loading.value = false
  }
}
async function attachment(id: string) {
  try {
    // Read authorization is rechecked by the normal file API.
    const blob = await fetchResearchFile(id, "download")
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement("a")
    anchor.href = url
    anchor.download = doc.value?.files.find(file => file.id === id)?.filename || "material"
    anchor.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  catch { error.value = t("page.researchDocuments.failed") }
}
watch(() => props.id, load, { immediate: true })
onBeforeUnmount(() => sequence++)
</script>

<template>
  <section ref="readerRoot" class="document-reader min-w-0 border rounded-xl bg-white" data-testid="document-reader" :aria-label="t('page.documentBrowse.reading')">
    <nav class="reader-navigation" :aria-label="t('page.documentBrowse.reading')">
      <n-button quaternary size="small" :aria-label="t('page.documentBrowse.backList')" @click="emit('close')">
        <template #icon>
          <icon-tabler-arrow-left />
        </template>
        <span class="back-text">{{ t('page.documentBrowse.backList') }}</span>
      </n-button>
      <div v-if="previous || next" class="reader-pages">
        <n-button
          v-for="step in (['previous', 'next'] as const)" :key="step" size="small" quaternary
          :disabled="!(step === 'previous' ? previous : next) || pending || loading" :data-testid="`document-${step}`"
          :aria-label="t(`page.documentBrowse.${step}`)" :title="t(`page.documentBrowse.${step}`)"
          @click="step === 'previous' ? emit('previous') : emit('next')"
        >
          <icon-tabler-chevron-left v-if="step === 'previous'" />
          <span class="step-text">{{ t(`page.documentBrowse.${step}`) }}</span>
          <icon-tabler-chevron-right v-if="step === 'next'" />
        </n-button>
      </div>
      <n-button v-if="researchAvailable" class="reader-survey" :aria-expanded="surveyOpen" size="small" quaternary data-testid="reader-continue-survey" @click="surveyOpen = true">
        <template #icon>
          <icon-tabler-sparkles />
        </template>{{ t("page.survey.withAira") }}
      </n-button>
      <template v-if="doc">
        <n-button
          v-if="doc.project_id && doc.can_edit && !doc.meeting_id" quaternary circle size="small" :aria-pressed="!!doc.overview_pin"
          :title="t(doc.overview_pin ? 'page.meetingPlan.unpin' : 'page.meetingPlan.pin')" :loading="pinBusy" data-testid="document-pin" @click="togglePin"
        >
          <template #icon>
            <icon-tabler-pin :class="{ 'text-primary': doc.overview_pin }" />
          </template><span class="sr-only">{{ t(doc.overview_pin ? 'page.meetingPlan.unpin' : 'page.meetingPlan.pin') }}</span>
        </n-button>
        <n-popover trigger="click" placement="bottom" :style="{ maxWidth: 'min(350px, calc(100vw - 32px))' }">
          <template #trigger>
            <n-button size="small" quaternary data-testid="document-info" :aria-label="t('page.meetings.documentInfo')">
              <template #icon>
                <icon-tabler-info-circle />
              </template>
              <span class="step-text">{{ t("page.meetings.documentInfo") }}</span>
            </n-button>
          </template>
          <div class="p-1 text-sm space-y-2" data-testid="document-meta">
            <strong>{{ t("page.meetings.documentInfo") }} · v{{ doc.revision }}</strong>
            <p class="aira-type-meta">
              {{ t('page.documentBrowse.recordedDate') }}：{{ localDocumentDate(doc.occurred_at || doc.created_at) }} · {{ t('page.documentBrowse.updated') }}：{{ new Date(doc.updated_at).toLocaleString() }}
            </p>
            <div class="flex flex-wrap items-center gap-x-3 gap-y-1">
              <document-audience compact :scope="doc" :name="doc.scope_name" />
            </div>
          </div>
        </n-popover>
        <router-link
          v-if="route.name === 'research-documents' && doc.project_document_url"
          :to="doc.project_document_url" class="min-h-8 inline-flex items-center gap-1 px-1 text-sm text-primary hover:underline"
          :title="t('page.documentBrowse.openInProject')"
          data-testid="document-open-in-project"
        >
          <span class="step-text">{{ t('page.documentBrowse.openInProject') }}</span>
          <icon-tabler-folder aria-hidden="true" />
        </router-link>
      </template>
      <router-link v-if="doc" :to="{ name: 'research-document-detail', params: { documentId: doc.id }, query: editorQuery }" class="reader-edit" data-testid="document-open-editor">
        <icon-tabler-edit v-if="doc.can_edit" />
        {{ t(doc.can_edit ? 'page.documentBrowse.edit' : 'page.documentBrowse.details') }}
      </router-link>
    </nav>
    <n-alert v-if="pinFailed" type="error" role="alert">
      {{ t('page.meetingPlan.failed') }}
    </n-alert>
    <n-alert v-if="error" type="error" role="alert">
      {{ error }} <n-button @click="load">
        {{ t('common.retry') }}
      </n-button>
    </n-alert>
    <n-spin :show="loading">
      <template v-if="doc">
        <n-alert v-if="doc.meeting_url" type="info" class="mb-4">
          <router-link :to="doc.meeting_url" class="text-primary">
            {{ t('page.meetings.openMeeting') }}
          </router-link>
        </n-alert>
        <h2 ref="heading" tabindex="-1" class="reader-title aira-type-page-title break-words" data-testid="document-reader-title">
          {{ doc.title }}
        </h2>
        <div ref="bodyEl" class="reader-body mt-2 min-w-0">
          <document-markdown v-if="doc.body_format === 'md'" :body="readerBody" format="md" />
          <aimd-recorder-wysiwyg-surface v-else :key="doc.id" :content="readerBody" :model-value="doc.record_data" readonly :show-mode-switch="false" :locale="locale" :min-height="200" :request-collector-permission="denyCollector" />
        </div>
        <ul v-if="doc.files.length" class="mt-4 pl-5">
          <li v-for="file in doc.files" :key="file.id" class="break-words">
            <span v-if="file.unavailable">{{ t('page.researchDocuments.unavailable') }}</span>
            <n-button v-else text @click="attachment(file.id)">
              {{ file.filename }}
            </n-button>
          </li>
        </ul>
      </template>
    </n-spin>
  </section>
  <document-writing v-if="surveyMounted && researchAvailable && doc" :key="doc.id" :reader-open="surveyOpen" :doc="doc" :locate="locateSection" reading @close="surveyOpen = false" @applied="reviewDraft" />
</template>

<style scoped>
/* The SDK enforces readonly state; this reading surface has no authoring toolbar. */
.document-reader :deep(.aimd-editor-toolbar) { display: none; }
.reader-title { margin: 0 0 8px; outline: none; }
/* The workspace scrolls on the page. Avoid making its non-scrolling
   wrappers capture the sticky reader navigation. */
:global(.workspace-shell.overflow-y-auto:has(.document-reader)),
:global(.workspace-shell.overflow-y-auto > .workspace-body > main.overflow-y-hidden:has(.document-reader)) { overflow: clip; }
.document-reader {
  width: 100%;
  max-width: 62rem;
  margin-inline: auto;
  scroll-margin-top: 12px;
  container-type: inline-size;
  padding: 0 clamp(12px, 3vw, 36px) 32px;
}
.reader-navigation {
  position: sticky;
  top: 0;
  z-index: 5;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
  padding-block: 10px;
  margin-bottom: 24px;
  box-shadow: 0 1px 0 #fff;
  background: #fff;
  border-bottom: 1px solid #e5ebf3;
}
.reader-pages { display: flex; align-items: center; border-left: 1px solid #e1e7ef; padding-left: 4px; }
.reader-navigation :deep(.n-button) { min-height: 34px; padding-inline: 8px; color: #415570; }
.reader-edit { display: inline-flex; align-items: center; gap: 6px; margin-left: auto; min-height: 34px; padding: 0 12px; border-radius: 8px; color: #145ac9; background: #edf4ff; font-weight: 500; }
.reader-edit:hover { background: #dfebff; }
.step-text { margin-inline: 4px; }
.reader-body { overflow-wrap: anywhere; overflow-x: auto; }
.reader-body :deep(.aimd-editor-wysiwyg-mode) { overflow: visible !important; border: 0; }
.reader-body :deep(.milkdown) { height: auto; }
.reader-body :deep(.milkdown-editor-content) { display: flow-root; min-height: 0; padding-inline: 0; }
@container (max-width: 650px) {
  .step-text { display: none; }

  .reader-navigation { margin-bottom: 16px; }
  .reader-navigation :deep(.n-button), .reader-edit { font-size: 13px; min-height: 38px; padding-inline: 6px; }
}
@container (max-width: 470px) {
  .back-text { display: none; }
  .reader-navigation { gap: 2px; }
  .reader-navigation :deep(.n-button), .reader-edit { padding-inline: 4px; }
  .reader-navigation :deep(.n-button__icon) { margin-right: 0; }
}
</style>
