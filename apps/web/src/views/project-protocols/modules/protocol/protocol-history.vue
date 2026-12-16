<script setup lang="ts">
import type { Comparison, Release } from "@/service/api/protocol-releases"
import type { ProtocolModels } from "@airalogy/shared/types"
import ProtocolDownload from "@/components/protocol/protocol-download.vue"
import { compareReleases, getReleases } from "@/service/api/protocol-releases"
import ProtocolFileDiff from "@/views/external-access/components/protocol-file-diff.vue"
import { formatBytes } from "@airalogy/shared/utils"
import ArrowLeft from "~icons/tabler/arrow-left"
import ArrowSwap from "~icons/tabler/arrows-exchange"
import Expand from "~icons/tabler/chevron-down"
import Check from "~icons/tabler/circle-check"
import Dots from "~icons/tabler/dots"
import Edit from "~icons/tabler/file-pencil"
import Tag from "~icons/tabler/tag"
import { computed, ref, watch } from "vue"
import { useI18n } from "vue-i18n"
import { useRouter } from "vue-router"
import ProtocolSourceUsage from "./protocol-source-usage.vue"

const props = defineProps<{ item: ProtocolModels.ProjectProtocolInfo }>()
const emit = defineEmits<{ view: [version: string] }>()
const { t, locale } = useI18n()
const router = useRouter()
const id = computed(() => String(props.item.id))
const current = computed(() => props.item.metadata?.version || props.item.latest_version)
const versions = ref<Release[]>([])
const latest = ref("")
const canEdit = ref(false)
const showStorage = ref(false)
const pending = ref(false)
const failure = ref(false)
const pair = ref<[string, string] | null>(null)
const result = ref<Comparison | null>(null)
const expanded = ref("")
const refresh = ref(0)
const limit = ref(15)
const fileLimit = ref(12)
const options = computed(() => versions.value.map(v => ({ value: v.version, label: `v${v.version}` })))

watch(id, () => {
  versions.value = []
  canEdit.value = false
  showStorage.value = false
  expanded.value = ""
  pair.value = null
  limit.value = 15
})
watch([id, pair, refresh], async ([protocolId, selected], _, cleanup) => {
  const controller = new AbortController()
  const { signal } = controller
  cleanup(() => controller.abort())
  pending.value = true
  failure.value = false
  result.value = null
  fileLimit.value = 12
  try {
    if (selected) {
      const { data, error } = await compareReleases(protocolId, selected[0], selected[1], signal)
      if (signal.aborted)
        return
      if (error || !data)
        throw new Error("Could not compare Protocol versions")
      result.value = data
    }
    else if (!versions.value.length) {
      const { data, error } = await getReleases(protocolId, signal)
      if (signal.aborted)
        return
      if (error || !data)
        throw new Error("Could not load Protocol versions")
      versions.value = data.versions
      latest.value = data.latest
      canEdit.value = data.can_edit
    }
  }
  catch {
    if (!signal.aborted)
      failure.value = true
  }
  finally {
    if (!signal.aborted)
      pending.value = false
  }
}, { immediate: true })

function startCompare(index = 0) {
  const target = Math.min(index, versions.value.length - 2)
  if (target >= 0)
    pair.value = [versions.value[target + 1].version, versions.value[target].version]
}
function choose(index: number, value: string) {
  if (!pair.value)
    return
  const [a, b] = pair.value
  if (pair.value[1 - index] === value)
    pair.value = [b, a]
  else
    pair.value = index === 0 ? [value, b] : [a, value]
}
function navigate(version: string, draft: boolean) {
  const { lab, project, uid } = props.item
  const params = { labUid: lab.uid, projectUid: project.uid, protocolUid: uid }
  return draft
    ? router.push({ name: "protocol-editor", params: { ...params, protocolVersion: version }, query: { draft_from_release: "1" } })
    : router.push({ name: "protocol-records", params, query: { protocol_version: version } })
}
function summary(v: Release, index: number) {
  if (v.notes)
    return v.notes
  if (index === versions.value.length - 1)
    return t("protocolReleases.initial")
  const { field_added: added, field_removed: removed, ...other } = v.changes
  return [
    added && t("protocolReleases.added", { count: added }),
    removed && t("protocolReleases.removed", { count: removed }),
    Object.keys(other).length > 0 && t("protocolReleases.modified"),
  ].filter(Boolean).join(" · ") || t("protocolReleases.noNotes")
}
function describe(value: unknown) {
  if (value == null)
    return "—"
  if (typeof value === "object" && "type" in value && typeof value.type === "string"
    && ["number", "integer", "string", "boolean", "object", "array"].includes(value.type)) {
    return t(`protocolReleases.type_${value.type}`)
  }
  return typeof value === "object" ? JSON.stringify(value) : String(value)
}
</script>

<template>
  <section class="releases" data-testid="protocol-releases">
    <header v-if="!pair" class="bar history-bar">
      <h2>{{ t("protocolReleases.history") }} <small>{{ versions.length }}</small></h2>
      <div class="tools">
        <button v-if="versions.length > 1" type="button" class="compare-link" :aria-label="t('protocolReleases.compare')" @click="startCompare()">
          <span :class="{ full: t('protocolReleases.shortCompare') !== t('protocolReleases.compare') }">{{ t("protocolReleases.compare") }}</span>
          <span v-if="t('protocolReleases.shortCompare') !== t('protocolReleases.compare')" class="short">{{ t("protocolReleases.shortCompare") }}</span>
        </button>
        <n-dropdown
          v-if="canEdit && versions.length" trigger="click" placement="bottom-end"
          :options="[{ label: t('protocolReleases.storage'), key: 'storage' }]"
          @select="showStorage = true"
        >
          <n-button class="more-actions" quaternary size="small" :title="t('protocolReleases.moreActions')" :aria-label="t('protocolReleases.moreActions')" aria-haspopup="menu">
            <template #icon><n-icon :component="Dots" :size="18" /></template>
          </n-button>
        </n-dropdown>
      </div>
    </header>
    <template v-else>
      <header class="bar">
        <n-button text type="primary" @click="pair = null">
          <template #icon><n-icon :component="ArrowLeft" /></template>
          {{ t("protocolReleases.history") }}
        </n-button>
        <n-button size="small" @click="emit('view', pair[1])">
          {{ t("protocolReleases.view") }} · v{{ pair[1] }}
        </n-button>
      </header>
      <div class="pair">
        <div>
          <small>{{ t("protocolReleases.base") }}</small>
          <n-select :value="pair[0]" :options="options" :aria-label="t('protocolReleases.base')" @update:value="choose(0, $event)" />
        </div>
        <n-button quaternary :aria-label="t('protocolReleases.switch')" @click="choose(0, pair[1])">
          <template #icon><n-icon :component="ArrowSwap" /></template>
        </n-button>
        <div>
          <small>{{ t("protocolReleases.target") }}</small>
          <n-select :value="pair[1]" :options="options" :aria-label="t('protocolReleases.target')" @update:value="choose(1, $event)" />
        </div>
      </div>
    </template>
    <n-skeleton v-if="pending" text :repeat="4" />
    <n-result v-else-if="failure" status="warning" :title="t('protocolReleases.loadFailed')">
      <template #footer><n-button @click="refresh++">{{ t("protocolReleases.retry") }}</n-button></template>
    </n-result>
    <template v-else-if="!pair">
      <n-empty v-if="!versions.length" :description="t('protocolReleases.empty')" />
      <div v-for="(v, index) in versions.slice(0, limit)" :key="v.version" class="release" :class="{ expanded: expanded === v.version }">
        <div class="row">
          <button type="button" class="main" :aria-expanded="expanded === v.version" @click="expanded = expanded === v.version ? '' : v.version">
            <n-icon :component="v.version === latest ? Check : Tag" :class="{ live: v.version === latest }" :size="18" />
            <strong>
              v{{ v.version }}
              <n-tag v-if="v.version === latest" size="tiny" type="success" :bordered="false">{{ t("protocolReleases.latest") }}</n-tag>
              <n-tag v-else-if="v.version === current" size="tiny" type="info" :bordered="false">{{ t("protocolReleases.current") }}</n-tag>
              <n-icon :component="Expand" :size="14" class="expand" />
            </strong>
            <span class="summary">{{ summary(v, index) }}</span>
            <span class="publisher">{{ v.publisher || t("protocolReleases.unknown") }}<small>{{ new Date(v.created_at).toLocaleDateString(locale) }}</small></span>
          </button>
          <n-button v-if="v.records !== null" text type="primary" class="records" @click="navigate(v.version, false)">
            {{ v.records === 1 ? t("protocolReleases.oneRecord") : t("protocolReleases.viewRecords", { count: v.records }) }}
          </n-button>
        </div>
        <div v-if="expanded === v.version" class="actions" role="group" :aria-label="t('protocolReleases.actions')">
          <n-button size="small" @click="emit('view', v.version)">{{ t("protocolReleases.view") }}</n-button>
          <n-button v-if="versions.length > 1" size="small" @click="startCompare(index)">{{ t("protocolReleases.compare") }}</n-button>
          <protocol-download :protocol-id="id" :version="v.version" size="small" />
          <n-button v-if="canEdit" size="small" type="primary" secondary @click="navigate(v.version, true)">
            <template #icon><n-icon :component="Edit" /></template>
            {{ t("protocolReleases.draft") }}
          </n-button>
          <small v-if="canEdit" class="w-full">{{ t("protocolReleases.draftHint") }}</small>
        </div>
      </div>
      <n-button v-if="versions.length > limit" text type="primary" class="mt-3" @click="limit += 15">{{ t("protocolReleases.more") }}</n-button>
      <n-modal
        v-if="canEdit" v-model:show="showStorage" preset="card" :title="t('protocolReleases.storage')"
        style="width: min(560px, calc(100vw - 24px))" :bordered="false"
      >
        <protocol-source-usage v-if="showStorage" :id="id" :key="id" />
      </n-modal>
    </template>
    <template v-else-if="result">
      <section class="impact">
        <div class="bar">
          <h3>{{ t("protocolReleases.impact") }}</h3>
          <n-tag size="small" :type="result.schema.status === 'compatible' ? 'success' : result.schema.status === 'breaking' ? 'error' : 'warning'" :bordered="false">
            {{ t(`protocolReleases.${result.schema.status === 'unknown' ? 'unknownImpact' : result.schema.status}`) }}
          </n-tag>
        </div>
        <p v-if="!result.schema.changes.length">{{ t("protocolReleases.unchangedSchema") }}</p>
        <div v-for="(change, idx) in result.schema.changes" :key="idx" class="change">
          <n-tag :bordered="false" size="small" :type="change.classification === 'breaking' ? 'error' : 'info'">
            {{ change.kind === "field_added" ? t(change.classification === "compatible" ? "protocolReleases.optionalAddition" : "protocolReleases.requiredAddition") : t(`protocolReleases.${change.kind}`) }}
          </n-tag>
          <code>{{ change.path.replace(/\bproperties\./g, "") }}</code>
          <span v-if="change.kind === 'field_added' || change.kind === 'field_removed'">{{ describe(change.after ?? change.before) }}</span>
          <span v-else-if="change.before != null || change.after != null">{{ describe(change.before) }} → {{ describe(change.after) }}</span>
        </div>
        <p v-if="result.calculations_changed">{{ t("protocolReleases.calculations") }}</p>
        <p v-for="key in result.structure_changed" :key="key">{{ t(`protocolReleases.${key}`) }}</p>
        <small>{{ t("protocolReleases.preserve") }}</small>
      </section>
      <h3>{{ t("protocolReleases.source") }}</h3>
      <n-alert v-if="!result.files" type="warning">
        {{ t("protocolReleases.unavailable") }}
        <n-button text type="primary" @click="refresh++">{{ t("protocolReleases.retry") }}</n-button>
      </n-alert>
      <template v-else>
        <small>{{ result.files.changes.length ? t("protocolReleases.unchanged", { count: result.files.unchanged }) : t("protocolReleases.noFileChanges") }}</small>
        <div v-for="file in result.files.changes.slice(0, fileLimit)" :key="file.path" class="pt-2">
          <protocol-file-diff v-if="file.diff" :change="file" :initially-open="false" />
          <div v-else class="metadata">
            <strong>{{ file.path }}</strong>
            {{ t(file.status === "added" ? "externalResearch.fileAdded" : file.status === "removed" ? "externalResearch.fileRemoved" : "externalResearch.fileModified") }}
            <span v-if="file.before">{{ formatBytes(file.before.size) }}</span>
            <span v-if="file.before && file.after"> → </span>
            <span v-if="file.after">{{ formatBytes(file.after.size) }}</span>
            <details v-if="canEdit">
              <summary>{{ t("protocolReleases.checksum") }}</summary>
              <code v-if="file.before">− {{ file.before.sha256 }}</code>
              <code v-if="file.after">+ {{ file.after.sha256 }}</code>
            </details>
          </div>
        </div>
        <n-button v-if="result.files.changes.length > fileLimit" text type="primary" class="mt-3" @click="fileLimit += 12">{{ t("protocolReleases.more") }}</n-button>
      </template>
    </template>
  </section>
</template>

<style scoped>
.releases { container-type: inline-size; max-width: 960px; margin: auto; padding-block: 14px; color: #1d304c; overflow-wrap: anywhere; font-variant-numeric: tabular-nums; }
.bar, .actions, .change, strong, h2 { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.bar { justify-content: space-between; margin-bottom: 14px; }
.history-bar { margin-bottom: 8px; padding-inline: 4px; }
.tools { display: flex; align-items: center; gap: 2px; margin-inline-start: auto; }
.compare-link, .tools .more-actions { height: 36px; color: #435a74; border-radius: 6px; }
.tools .more-actions { width: 36px; }
.compare-link { padding: 0 8px; font: inherit; font-size: 14px; font-weight: 500; cursor: pointer; background: transparent; border: none; }
.compare-link:hover, .compare-link:focus-visible { color: #155ec9; background: #f0f6ff; }
.compare-link:focus-visible { outline: 2px solid #155ec9; outline-offset: 1px; }
.compare-link .short { display: none; }
.metadata summary { margin-top: 6px; color: #52657b; cursor: pointer; font-size: 12px; }
h2, h3 { margin: 0; font-weight: 600; font-size: 18px; }
h2 small { padding: 1px 8px; border-radius: 5px; background: #eff4fa; }
h3 { font-size: 15px; }
small { display: block; color: #62748d; font-size: 12px; font-weight: normal; }
.release { border-top: 1px solid #e1e8f1; }
.expanded { background: #f6faff; }
.row { display: grid; grid-template-columns: 1fr auto; align-items: center; column-gap: 12px; padding-inline: 8px; }
.main { display: grid; grid-template-columns: 20px 150px 1fr 120px; align-items: center; gap: 10px; padding: 16px 0; font: inherit; border: 0; background: none; text-align: left; color: inherit; cursor: pointer; }
.expanded .expand { transform: rotate(180deg); }
.main:hover strong, .expanded .main strong { color: #155ec9; }
.main .n-icon { color: #637892; }
.main .live { color: #098568; }
.main, .pair > *, .summary, .publisher { min-width: 0; }
.publisher { font-size: 13px; color: #435a74; }
strong { font-weight: 600; font-size: 15px; }
.records { font-size: 13px; min-height: 36px; }
.actions { padding: 0 8px 15px 38px; }
.pair { display: grid; grid-template-columns: minmax(0,1fr) auto minmax(0,1fr); gap: 8px; align-items: end; margin: 12px 0 18px; }
.pair small { margin-bottom: 5px; }
.metadata, .impact { border-radius: 9px; padding: 14px; background: #f5f8fc; }
.impact { margin-bottom: 20px; }
.impact > small { margin-top: 10px; }
.change { margin: 7px 0; }
.change span { color: #506782; font-size: 13px; }
.metadata code { display: block; font-size: 12px; }
@container (max-width: 665px) {
  .main { grid-template-columns: 18px minmax(0, 1fr); gap: 5px 8px; padding: 12px 0; }
  .publisher, .summary { grid-column: 2; }
  .publisher { display: flex; flex-wrap: wrap; gap: 4px 10px; align-items: center; font-size: 12px; }
  .row { align-items: start; gap: 4px; padding-inline: 4px; }
  .records { margin-top: 6px; }
  .actions { padding-left: 4px; }
  .pair { gap: 3px; }
}
@container (max-width: 340px) {
  .history-bar { padding-inline: 0; gap: 3px; }
  .history-bar h2 { font-size: 16px; gap: 5px; }
  .history-bar small { padding-inline: 5px; }
  .compare-link { padding-inline: 5px; font-size: 13px; }
  .compare-link .full { display: none; }
  .compare-link .short { display: inline; }
}
</style>
