<script setup lang="ts">
import type { PrivateDraft } from "./private-draft"
import { prepareAimdChange } from "@/utils/documentSelection"
import { useI18n } from "vue-i18n"
import ChangeReview from "./change-review.vue"

const props = defineProps<{ state: PrivateDraft, disabled?: boolean, compare?: { title: string, body: string } }>()
const { locale, t } = useI18n()
const cn = computed(() => locale.value.startsWith("zh"))
function date(value: string) {
  return new Date(value).toLocaleString(locale.value, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  })
}
const details = ref<HTMLDetailsElement>()
const preview = shallowRef<{ revision: number, title: string, body: string }>()
const loading = ref<number>()
const failed = ref(false)
const diff = computed(() => {
  const current = props.compare
  const target = preview.value
  if (current && target && current.body !== target.body)
    return prepareAimdChange(current.body, target.body)
  return undefined
})
function clearPreview() {
  preview.value = undefined
  loading.value = undefined
  failed.value = false
}
watch(() => [props.state.id, props.state.meta?.revision, props.state.saving, props.disabled], clearPreview)
async function compareVersion(revision: number) {
  clearPreview()
  loading.value = revision
  try {
    const result = await props.state.preview(revision)
    if (loading.value === revision)
      preview.value = { ...result, revision }
  }
  catch {
    if (loading.value === revision)
      failed.value = true
  }
  finally {
    if (loading.value === revision)
      loading.value = undefined
  }
}
function showVersions() {
  if (!details.value?.open)
    clearPreview()
  if (details.value?.open)
    details.value.scrollIntoView({ block: "nearest" })
}
function revert(version: number) {
  if (details.value)
    details.value.open = false
  void props.state.restore(version)
}
</script>

<template>
  <div class="private-status" data-testid="private-draft-status">
    <div v-if="state.conflict" class="error" role="alert">
      {{ cn ? "草稿已更改或不可用。请先复制本地修改。" : "Draft changed or unavailable. Copy local edits first." }}
      <button v-if="state.meta" type="button" :disabled="state.busy || disabled" @click="state.restore()">
        {{ cn ? "重新加载" : "Reload" }}
      </button>
    </div>
    <div v-else-if="state.failed" role="alert" class="error">
      {{ cn ? "草稿未保存，请保留此页面。" : "Draft not saved. Keep this page open." }}
      <button type="button" @click="state.retry">{{ t('common.retry') }}</button>
    </div>
    <span v-else-if="state.saving || state.busy" role="status">
      {{ cn ? "正在保存草稿…" : "Saving draft…" }}
    </span>
    <details v-else-if="state.meta" ref="details" @toggle="showVersions">
      <summary>
        <icon-tabler-lock aria-hidden="true" />
        {{ cn ? "已自动保存 · 仅自己可见" : "Autosaved · Only you" }}
        <span v-if="state.meta.versions.length > 1"><icon-tabler-history /> {{ cn ? "历史版本" : "Versions" }}</span>
        <icon-tabler-chevron-down class="arrow" />
      </summary>
      <div class="versions">
        <p>{{ cn ? "最后修改后保留 30 天，到期时间为 " : "Kept for 30 days after the last edit. Expires " }}{{ date(state.meta.expires_at) }}</p>
        <div v-for="item in state.meta.versions" :key="item.revision" class="version">
          <span>v{{ item.revision }} · {{ date(item.at) }}</span>
          <span v-if="item.revision === state.meta.revision">{{ cn ? "当前" : "Current" }}</span>
          <button v-else-if="compare" type="button" :disabled="disabled || !!loading" @click="compareVersion(item.revision)">
            {{ loading === item.revision ? "…" : cn ? "比较" : "Compare" }}
          </button>
          <button v-else type="button" :disabled="disabled" @click="revert(item.revision)">{{ cn ? "恢复此版" : "Restore" }}</button>
        </div>
        <p v-if="failed" role="alert">{{ cn ? "版本已变化或不可用，请重新打开草稿。" : "Version changed or unavailable. Reopen this draft." }}</p>
        <div v-if="preview && compare" class="snapshot" data-testid="canvas-version">
          <strong>{{ cn ? "当前草稿" : "Current draft" }} → v{{ preview.revision }}</strong>
          <p v-if="compare.title !== preview.title">{{ compare.title }} → {{ preview.title }}</p>
          <change-review v-if="diff" :change="diff" readonly />
          <p v-else>{{ cn ? "正文相同" : "No changes to the text" }}</p>
          <div class="version">
            <button type="button" @click="clearPreview">{{ cn ? "关闭对比" : "Close comparison" }}</button>
            <button type="button" :disabled="disabled" @click="revert(preview.revision)">{{ cn ? "恢复此版" : "Restore" }}</button>
          </div>
        </div>
      </div>
    </details>
  </div>
</template>

<style scoped>
.snapshot { font-size:14px; overflow-wrap:anywhere; padding-top:10px; }
.snapshot .version { margin-top:10px; }
@media (pointer:coarse) { .version button { min-height:40px; } }
.private-status { color:#526986; font-size:12px; line-height:1.55; min-width:0 }
summary,.version,summary span { display:flex; align-items:center; gap:5px; flex-wrap:wrap }
summary { min-height:32px; cursor:pointer; list-style:none }
summary::-webkit-details-marker { display:none }
summary span { margin-inline-start:auto; color:#205eab }
details[open] .arrow { transform:rotate(180deg) }
.versions { padding:8px 10px; border-radius:8px; background:#f5f8fc; max-height:210px; overflow:auto }
.versions p { margin:0 0 4px }
.version { justify-content:space-between; min-height:32px }
button { color:#175fbe; padding:5px; min-height:32px; font-weight:500 }
button:disabled { opacity:.5 }
.error { color:#a4401b }
@media(pointer:coarse) { summary,button { min-height:42px } }
</style>
