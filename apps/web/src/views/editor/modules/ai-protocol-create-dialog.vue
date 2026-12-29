<template>
  <aira-canvas v-if="canvasOpen && current && showModal" :doc="session" from-generator @close="canvasOpen = false" @save="confirm" />
  <n-modal v-else
           v-model:show="showModal"
           preset="card"
           :title="$t('editor.aiCreate.dialogTitle')"
           :bordered="false"
           size="huge"
           class="max-w-4xl w-90vw"
           content-class="max-h-80vh overflow-y-auto"
           :mask-closable="false"
  >
    <div v-if="current" class="mb-4 space-y-2">
      <draft-status :state="storage" :disabled="props.loading" />
      <n-button type="primary" data-testid="reopen-protocol-canvas" @click="canvasOpen = true">
        {{ locale.startsWith("zh") ? "打开画布" : "Open canvas" }} · {{ current.title }}
      </n-button>
    </div>
    <n-alert type="info" :bordered="false" class="mb-4">
      {{ $t("editor.aiCreate.dialogDescription") }}
    </n-alert>

    <n-form-item :label="$t('editor.aiCreate.nameLabel')" required>
      <n-input
        v-model:value="protocolName"
        data-testid="ai-protocol-name"
        :placeholder="$t('editor.aiCreate.namePlaceholder')"
        maxlength="80"
        :disabled="props.loading"
      />
    </n-form-item>

    <protocol-generator
      :generate-aimd="props.generateAimd"
      :extract-instruction-file="props.extractInstructionFile"
      :initial-instruction="props.initialInstruction"
      :disabled="props.loading || !protocolName.trim()"
      :on-save-file="handleGeneratedProtocol"
    />
  </n-modal>
</template>

<script setup lang="ts">
import type { ProtocolTurn } from "@/components/aira/tools"
import type { ChatModelConfig } from "@airalogy/shared"
import AiraCanvas from "@/components/aira/aira-canvas.vue"
import DraftStatus from "@/components/aira/draft-status.vue"
import { type DraftMeta, draftUrl, usePrivateDraft } from "@/components/aira/private-draft"
import { useProtocolCanvas } from "@/components/aira/protocol-canvas"
import { useClosableMessage } from "@/composables"
import { getProjectInfo } from "@/service/api/projects"
import { documentRequest } from "@/service/api/research-documents"
import { organizationUid } from "@/service/request/organization"
import ProtocolGenerator from "@airalogy/components/monaco-editor/modules/panel/protocol-generator.vue"
import { $t } from "@airalogy/shared/locales"
import { useI18n } from "vue-i18n"

interface ExtractedInstructionFile {
  filename: string
  text: string
  was_trimmed: boolean
  content_type: string
}

const props = withDefaults(defineProps<{
  show: boolean
  loading?: boolean
  generateAimd: (
    payload: { instruction: string, model: ChatModelConfig },
    requestId?: string,
  ) => Promise<{ data: string | null, error: any }>
  extractInstructionFile?: (
    file: File,
  ) => Promise<{ data: ExtractedInstructionFile | null, error: any }>
  createProtocol: (payload: { name: string, content: string }) => Promise<void>
  sourceProject?: string | null
  initialName?: string
  initialInstruction?: string
}>(), {
  loading: false,
  extractInstructionFile: undefined,
  initialName: "",
  initialInstruction: "",
})

const emit = defineEmits<{
  (e: "update:show", value: boolean): void
}>()

const message = useClosableMessage()
const showModal = ref(props.show)
const protocolName = ref(props.initialName || $t("editor.aiCreate.defaultName"))

const { locale } = useI18n()
const route = useRoute()
const current = ref<ProtocolTurn>()
const canvasOpen = ref(false)
const storage = usePrivateDraft((value) => {
  current.value = value as ProtocolTurn
  protocolName.value = current.value.title
})
let project: string | undefined
function persist(turn: ProtocolTurn, manual: boolean) {
  const content = { ...turn }
  const scope = project
  return storage.schedule((key, revision) => documentRequest<DraftMeta>({
    url: `${draftUrl}/${key}`,
    method: "PUT",
    metadata: { noRetry: true },
    data: { project: scope, manual, content, revision },
  }), !manual)
}
const session = useProtocolCanvas(() => current.value, storage, persist, () => props.loading)
async function confirm() {
  const turn = current.value
  if (!turn?.valid || !turn.title.trim() || props.loading)
    return
  try {
    await props.createProtocol({ name: turn.title.trim(), content: turn.content })
    canvasOpen.value = false
    showModal.value = false
  }
  catch {
    // The host reports creation errors. Keep the private copy open for retry.
  }
}

async function handleGeneratedProtocol(content: string) {
  const name = protocolName.value.trim()
  if (!name) {
    message.warning($t("editor.aiCreate.nameRequired"))
    return
  }

  const { projectUid } = route.params
  const labUid = route.params.labUid || organizationUid.value
  let projectId = props.sourceProject || undefined
  if (projectUid) {
    const scope = await getProjectInfo({ labUid: String(labUid), projectUid: String(projectUid) })
    if (!scope || (projectId && projectId !== scope.id))
      throw new Error($t("editor.aiCreate.createFailed"))
    projectId = scope.id
  }
  if (!await storage.flush())
    throw new Error($t("editor.aiCreate.createFailed"))
  project = projectId
  storage.reset()
  current.value = { kind: "protocol-draft", question: "", title: name, content, valid: false }
  canvasOpen.value = true
  await persist(current.value, false)
}

watch(() => props.show, (value) => {
  showModal.value = value
  if (!value)
    canvasOpen.value = false
})

watch(() => props.initialName, (value) => {
  if (value)
    protocolName.value = value
})

watch(showModal, (value) => {
  emit("update:show", value)
})
</script>
