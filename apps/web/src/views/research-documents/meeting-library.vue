<script setup lang="ts">
import type { MeetingAsset } from "@/service/api/meetings"
import { meetingLibrary } from "@/service/api/meetings"
import MeetingAssetList from "@/views/meetings/meeting-asset-list.vue"
import { useI18n } from "vue-i18n"

const props = defineProps<{ project: string, files: boolean }>()
const { t } = useI18n()
const tr = (key: string) => t(`page.meetingPlan.${key}`)
const rows = ref<MeetingAsset[]>([])
const more = ref(false)
const loading = ref(false)
const failed = ref(false)
const query = ref("")
const expanded = ref(false)
let seq = 0
async function load(append = false) {
  const id = ++seq
  loading.value = true
  failed.value = false
  if (!append) {
    rows.value = []
    more.value = false
  }
  try {
    const result = await meetingLibrary(props.project, props.files ? "file" : "document", query.value, rows.value.length)
    if (id === seq) {
      rows.value = [...rows.value, ...result.items]
      more.value = result.more
    }
  }
  catch {
    if (id === seq)
      failed.value = true
  }
  finally {
    if (id === seq)
      loading.value = false
  }
}
watch([() => props.project, () => props.files], () => {
  query.value = ""
  expanded.value = false
  void load()
}, { immediate: true })
watch(query, (_, __, cleanup) => {
  seq++
  const timer = window.setTimeout(() => load(), 250)
  cleanup(() => window.clearTimeout(timer))
})
</script>

<template>
  <section v-if="rows.length || expanded || failed" class="library" data-testid="meeting-library">
    <button type="button" class="flex w-full items-center gap-2" :aria-expanded="expanded" @click="expanded = !expanded">
      <icon-tabler-calendar-event class="text-primary" />
      {{ tr('library') }}
      <span v-if="!loading && !failed" class="text-sm text-gray-500">{{ rows.length }}{{ more ? '+' : '' }}</span>
      <icon-tabler-chevron-down class="ml-auto" :class="{ 'rotate-180': expanded }" />
    </button>
    <div v-if="expanded" class="mt-3">
      <n-input v-model:value="query" clearable :maxlength="200" :placeholder="tr('sourceFilter')" :aria-label="tr('sourceFilter')" />
      <p v-if="failed" role="alert">{{ tr('assetFailed') }} <n-button text @click="load()">{{ t('common.retry') }}</n-button></p>
      <p v-else-if="!rows.length && !loading">{{ tr('noFiles') }}</p>
      <meeting-asset-list library :items="rows" @changed="load()" />
      <n-button v-if="more" text :loading="loading" @click="load(true)">{{ tr('moreFiles') }}</n-button>
    </div>
  </section>
</template>

<style scoped>
.library { border:1px solid #dbe4ef; padding:12px 16px; border-radius:10px; font-weight:500; }
</style>
