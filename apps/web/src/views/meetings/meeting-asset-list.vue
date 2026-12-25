<script setup lang="ts">
import type { MeetingAsset } from "@/service/api/meetings"
import DocumentMarkdown from "@/components/common/document-markdown.vue"
import { fetchMeetingAsset, setMaterialLink } from "@/service/api/meetings"
import { downloadBlob } from "@/utils/downloadBlob"
import { useI18n } from "vue-i18n"

const props = defineProps<{ items: MeetingAsset[], manage?: boolean, library?: boolean }>()
const emit = defineEmits<{ changed: [item: MeetingAsset] }>()
const route = useRoute()
const { t, locale } = useI18n()
const tr = (key: string) => t(`page.meetingPlan.${key}`)
const busy = ref("")
const preview = ref<{ title: string, body: string }>()
const failed = ref(false)
watch(() => props.items, () => {
  preview.value = undefined
  failed.value = false
})
function size(bytes: number) {
  return bytes < 1024 ? `${bytes} B` : bytes < 1048576 ? `${Math.ceil(bytes / 1024)} KB` : `${(bytes / 1048576).toFixed(1)} MB`
}
async function act(item: MeetingAsset, action: "link" | "read" | "download") {
  busy.value = item.id
  failed.value = false
  try {
    if (action === "link") {
      const result = await setMaterialLink(item, !item.linked)
      emit("changed", { ...item, linked: result.linked })
      return
    }
    const blob = await fetchMeetingAsset(item)
    if (action === "read" && item.kind === "document") {
      const body = await blob.text()
      if (props.items.some(row => row.id === item.id))
        preview.value = { title: item.filename, body }
    }
    else {
      downloadBlob(blob, item.filename)
    }
  }
  catch {
    failed.value = true
  }
  finally {
    busy.value = ""
  }
}
</script>

<template>
  <ul v-if="items.length" class="asset-list">
    <li v-for="item in items" :key="item.id" data-testid="asset-row">
      <span class="glyph" :class="{ doc: item.kind === 'document' }">
        <icon-tabler-file-text v-if="item.kind === 'document'" /><icon-tabler-paperclip v-else />
      </span>
      <div class="info">
        <button type="button" :disabled="!!busy" @click="act(item, 'read')">{{ item.filename }}</button>
        <div class="detail">
          <span>{{ size(item.size_bytes) }}</span>
          <span><icon-tabler-lock v-if="item.audience !== 'meeting'" />{{ tr(item.audience) }}</span>
          <span>{{ new Date(item.created_at).toLocaleDateString(locale) }}</span>
          <span v-if="!item.linked">{{ tr('removed') }}</span>
        </div>
        <router-link v-if="library" class="origin" :title="tr('meetingLink')" :to="{ name: 'project-meetings', params: route.params, query: { meeting: item.meeting_id, tab: 'materials' } }">
          <icon-tabler-calendar-event />{{ item.meeting_title }}
        </router-link>
      </div>
      <n-button quaternary circle :loading="busy === item.id" :disabled="!!busy" :aria-label="t('common.download')" :title="t('common.download')" @click="act(item, 'download')">
        <template #icon><icon-tabler-download /></template>
      </n-button>
      <n-popconfirm v-if="item.own && (manage || (library && !item.linked))" @positive-click="act(item, 'link')">
        <template #trigger>
          <n-button quaternary circle :disabled="!!busy" :aria-label="tr(item.linked ? 'unlink' : 'relink')" :title="tr(item.linked ? 'unlink' : 'relink')">
            <template #icon><icon-tabler-link-off v-if="item.linked" /><icon-tabler-link v-else /></template>
          </n-button>
        </template>
        <span class="inline-block max-w-60">{{ tr(item.linked ? 'unlinkNote' : 'relink') }}</span>
      </n-popconfirm>
    </li>
  </ul>
  <p v-if="failed" role="alert">{{ tr("assetFailed") }}</p>
  <n-modal :show="!!preview" preset="card" class="aira-dialog max-w-3xl" :title="preview?.title" @close="preview = undefined" @mask-click="preview = undefined" @esc="preview = undefined">
    <document-markdown v-if="preview" :body="preview.body" format="aimd" />
  </n-modal>
</template>

<style scoped>
.asset-list { margin:0; padding:0; list-style:none; min-width:0; }
li { display:flex; align-items:center; padding:12px 0; gap:6px; }
li+li { border-top:1px solid #e7edf4; }
.glyph,.detail span,.origin { display:inline-flex; align-items:center; gap:4px; }
.glyph { flex:none; background:#f0f4fa; color:#556d90; border-radius:9px; justify-content:center; width:36px; height:40px; font-size:20px; margin-right:6px; }
.doc { background:#e9f2ff; color:#1865c8; }
.info { min-width:0; flex:1; overflow-wrap:anywhere; }
.info button { font-weight:550; color:var(--aira-text-primary); text-align:left; }
.info button:hover,.origin { color:#165cb6; }
.detail { display:flex; flex-wrap:wrap; gap:2px 12px; margin-top:3px; color:#63758d; font-size:12px; }
.origin { font-size:13px; margin-top:4px; }
@media (max-width:520px) { .glyph {display:none;} li {gap:0;} }
</style>
