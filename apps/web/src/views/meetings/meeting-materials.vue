<script setup lang="ts">
import type { MaterialAudience, Meeting, MeetingAgenda, MeetingMember, PendingMaterial } from "@/service/api/meetings"
import type { WorkEvidence } from "@/service/api/project-work"
import AimdWriting from "@/components/common/aimd-writing.vue"
import { useConfirmDocumentChange } from "@/composables/useConfirmDocumentChange"
import { importAimdBody } from "@/utils/aimdBody"
import EvidenceLinks from "@/views/project-work/evidence-links.vue"
import { useDialog } from "naive-ui"
import { useI18n } from "vue-i18n"
import MeetingAssetList from "./meeting-asset-list.vue"

const props = defineProps<{
  projectId: string
  meeting?: Meeting
  previous?: Meeting
  editing?: boolean
  members: MeetingMember[]
  busy: boolean
  failed: boolean
  changed: boolean
}>()
const emit = defineEmits<{ unlink: [id: string], upload: [], saveLinks: [], resetLinks: [] }>()
const agenda = defineModel<MeetingAgenda>({ required: true })
const pending = defineModel<PendingMaterial[]>("pending", { required: true })
const { t } = useI18n()
const tr = (key: string) => t(`page.meetingPlan.${key}`)
const dialog = useDialog()
const links = ref<InstanceType<typeof EvidenceLinks>>()
const chooser = ref<HTMLInputElement>()
const documentInput = ref<HTMLInputElement>()
const confirmChange = useConfirmDocumentChange()
const invalidFile = ref(false)
const mode = ref<"file" | "document">()
const title = ref("")
const body = ref("")
const materialEditor = ref<InstanceType<typeof AimdWriting>>()
const audience = ref<MaterialAudience>("invited")
const recipients = ref<string[]>([])
const files = ref<File[]>([])
const over = ref(false)
const canAdd = computed(() => props.editing || props.meeting?.can_edit)
const locked = computed(() => agenda.value.materials.some(m => m.available === false))
const visible = computed(() => agenda.value.materials.filter(m => m.available !== false))
const suggested = computed(() => props.previous?.deliveries?.filter(d => !agenda.value.materials.some(m => m.id === d.id && m.version === d.version)) || [])
const ready = computed(() => (mode.value === "file" ? files.value.length && files.value.every(f => f.size > 0) : title.value.trim() && body.value.trim() && body.value.length <= 200000)
  && (audience.value !== "selected" || recipients.value.length))
const options = computed(() => [
  { key: "file", label: tr("uploadFiles") },
  { key: "document", label: tr("writeFile") },
  { key: "existing", label: tr("existing"), disabled: locked.value || agenda.value.materials.length >= 30 },
])
function start(key: string) {
  if (key === "existing") {
    links.value?.choose()
    return
  }
  mode.value = key === "file" ? "file" : "document"
  files.value = []
  invalidFile.value = false
  title.value = body.value = ""
  recipients.value = []
  audience.value = "invited"
}
async function importText(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ""
  if (!file)
    return
  const previous = body.value
  const text = await importAimdBody(file)
  invalidFile.value = text === undefined
  if (text === undefined || (previous && !(await confirmChange(t("page.meetingSpace.replace")))))
    return
  if (mode.value !== "document" || previous !== body.value || props.busy)
    return
  if (!title.value.trim())
    title.value = file.name.replace(/\.(?:aimd|md)$/i, "").slice(0, 200)
  body.value = text
}
function close() {
  if (files.value.length || title.value || body.value) {
    dialog.warning({
      title: tr("discardFile"),
      positiveText: t("common.confirm"),
      negativeText: t("common.cancel"),
      onPositiveClick: () => { mode.value = undefined },
    })
  }
  else {
    mode.value = undefined
  }
}
function pick(list?: FileList | null) {
  over.value = false
  if (props.busy || !canAdd.value || !list?.length)
    return
  if (!mode.value)
    start("file")
  for (const file of Array.from(list)) {
    if (!files.value.some(f => f.name === file.name && f.size === file.size && f.lastModified === file.lastModified))
      files.value.push(file)
  }
  if (chooser.value)
    chooser.value.value = ""
}
function queue() {
  materialEditor.value?.flush()
  const kind = mode.value
  if (!kind || !ready.value || props.busy)
    return
  const chosen = kind === "file" ? files.value : [new File([body.value], `${title.value.trim().replace(/\.(?:aimd|md)$/i, "")}.aimd`, { type: "text/plain" })]
  pending.value = [...pending.value, ...chosen.map(file => ({
    id: crypto.randomUUID(),
    file,
    kind,
    audience: audience.value,
    recipients: audience.value === "selected" ? [...recipients.value] : [],
  }))]
  mode.value = undefined
  if (!props.editing)
    emit("upload")
}
function replaceMaterials(rows: WorkEvidence[]) {
  if (locked.value)
    return
  for (const topic of agenda.value.topics) {
    topic.material_indexes = topic.material_indexes?.map(i => rows.indexOf(agenda.value.materials[i])).filter(i => i >= 0)
  }
  agenda.value.materials = rows
}
</script>

<template>
  <section class="materials" :class="{ editing, over }" data-testid="meeting-materials"
           @dragover.prevent="over = !!canAdd" @dragleave.prevent="over = false" @drop.prevent="pick($event.dataTransfer?.files)">
    <header>
      <strong v-if="editing"><icon-tabler-paperclip />{{ tr('assetTitle') }}</strong>
      <span v-if="canAdd" class="hint">{{ tr(editing ? 'savingHint' : 'dropFiles') }}</span>
      <n-dropdown v-if="canAdd" trigger="click" :options="options" @select="start">
        <n-button class="ml-auto" size="small" secondary type="primary" :disabled="busy" data-testid="add-material">
          <template #icon><icon-tabler-plus /></template>{{ tr('addAsset') }}<icon-tabler-chevron-down class="ml-1" />
        </n-button>
      </n-dropdown>
    </header>
    <meeting-asset-list :items="meeting?.assets || []" :manage="canAdd && !editing && !busy" @changed="emit('unlink', $event.id)" />
    <div v-if="!editing && !meeting?.assets?.length && !visible.length && !pending.length" class="empty">
      <icon-tabler-folder class="text-3xl" />{{ tr('noFiles') }}
    </div>
    <div v-if="pending.length" class="pending">
      <p v-if="failed" role="alert">{{ tr('failure') }}</p>
      <div v-for="(item, i) in pending" :key="item.id" class="row">
        <span class="min-w-0 flex-1">{{ item.file.name }} · {{ tr(item.audience) }}</span>
        <n-button size="small" quaternary :disabled="busy" :aria-label="tr('removeFile')" @click="pending.splice(i, 1)"><icon-tabler-x /></n-button>
      </div>
      <n-spin v-if="!editing && busy" size="small" />
      <n-button v-else-if="!editing" size="small" @click="emit('upload')">{{ tr('retry') }}</n-button>
    </div>
    <p v-if="locked && editing">{{ tr("locked") }}</p>
    <div v-if="visible.length" class="link-note">
      <strong>{{ tr('projectLinks') }}</strong>
      <small>{{ tr('existingNote') }}</small>
    </div>
    <evidence-links ref="links" :model-value="visible" :project-id="projectId" :editable="!!canAdd && !locked && !busy" hide-picker purpose="agenda" @update:model-value="replaceMaterials" />
    <div v-if="!editing && changed" class="row">
      <n-button size="small" type="primary" :loading="busy" @click="emit('saveLinks')">{{ t("common.save") }}</n-button>
      <n-button size="small" :disabled="busy" @click="emit('resetLinks')">{{ t("common.cancel") }}</n-button>
    </div>
    <template v-if="editing && suggested.length && !locked">
      <small>{{ tr('submitted') }}</small>
      <button v-for="doc in suggested" :key="`${doc.id}:${doc.version}`" type="button" class="suggestion" :disabled="agenda.materials.length >= 30" @click="agenda.materials.push(doc)">
        <icon-tabler-file-text />{{ doc.label }} · v{{ doc.version }}<icon-tabler-plus class="ml-auto" />
      </button>
    </template>
    <n-modal :show="!!mode" preset="card" class="aira-dialog max-w-xl" :title="tr(mode === 'document' ? 'writeFile' : 'uploadFiles')" :mask-closable="false" :close-on-esc="false" @close="close">
      <section class="editor">
        <template v-if="mode === 'file'">
          <input ref="chooser" hidden multiple type="file" data-testid="asset-input" @change="pick(($event.target as HTMLInputElement).files)">
          <button type="button" class="drop" @click="chooser?.click()" @dragover.prevent @drop.stop.prevent="pick($event.dataTransfer?.files)">
            <icon-tabler-upload class="text-2xl" />{{ tr("drag") }}<small>{{ tr("fileHint") }}</small>
          </button>
          <div v-for="(file, i) in files" :key="i" class="row">
            <span class="min-w-0 flex-1">{{ file.name }}</span>
            <n-button quaternary size="small" :aria-label="tr('removeFile')" @click="files.splice(i, 1)"><icon-tabler-x /></n-button>
          </div>
        </template>
        <template v-else>
          <div class="flex min-w-0 items-center gap-2">
            <n-input v-model:value="title" :placeholder="tr('documentTitle')" :aria-label="tr('documentTitle')" :maxlength="200" data-testid="asset-title" />
            <input ref="documentInput" type="file" hidden accept=".md,.aimd" data-testid="asset-import" @change="importText">
            <n-button secondary size="small" @click="documentInput?.click()">{{ t("page.meetingSpace.importDoc") }}</n-button>
          </div>
          <small v-if="invalidFile" role="alert">{{ t("page.meetingSpace.invalidFile") }}</small>
          <aimd-writing ref="materialEditor" v-model="body" :label="tr('writeFile')" :placeholder="tr('newBody')" data-testid="asset-body" />
        </template>
        <strong><icon-tabler-lock />{{ tr("visibility") }}</strong>
        <n-select v-model:value="audience" data-testid="asset-scope" :aria-label="tr('visibility')" :options="['invited', 'meeting', 'selected'].map(value => ({ value, label: tr(value) }))" />
        <n-select v-if="audience === 'selected'" v-model:value="recipients" multiple filterable :options="members.map(m => ({ value: m.id, label: `${m.name} @${m.username}` }))" :aria-label="tr('pickMembers')" :placeholder="tr('pickMembers')" />
        <small>{{ audience === 'invited' ? tr('invitedNote') : '' }} {{ tr("scopeNote") }}</small>
      </section>
      <template #footer>
        <div class="flex justify-end gap-3">
          <n-button @click="close">{{ t("common.cancel") }}</n-button>
          <n-button type="primary" data-testid="asset-confirm" :disabled="!ready || busy" @click="queue">{{ tr('sheetSave') }}</n-button>
        </div>
      </template>
    </n-modal>
  </section>
</template>

<style scoped>
.materials,.editor,.link-note { display:grid; min-width:0; grid-template-columns:minmax(0,1fr); gap:10px; overflow-wrap:anywhere; }
.editing { padding:12px 14px; border:1px solid #dce6f1; border-radius:10px; }
header,.row,strong,.suggestion { display:flex; align-items:center; gap:8px; }
header { flex-wrap:wrap; }
strong { font-weight:600; }
.hint,small,.empty { color:#60748e; font-size:13px; }
.link-note { gap:2px; }
.suggestion,.pending { color:#2058a3; background:#f2f7ff; border-radius:8px; padding:8px 12px; text-align:left; }
.drop,.empty { display:grid; justify-items:center; gap:8px; padding:28px 12px; }
.drop,.over { background:#f4f8ff; border:1px dashed #89afe4; border-radius:10px; color:#165cba; }
.pending p { color:#a54512; margin:0; }
@media(max-width:540px) { .hint { display:none; } }
</style>
