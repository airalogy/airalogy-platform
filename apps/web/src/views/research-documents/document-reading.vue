<script setup lang="ts">
import type { ReadingProgress, ReadingReceipt, SectionLink } from "@/service/request/aira-stream"
import { useI18n } from "vue-i18n"

const props = defineProps<{ receipt?: ReadingReceipt, progress?: ReadingProgress }>()
const emit = defineEmits<{ jump: [section: SectionLink] }>()
const { t } = useI18n()
const citations = computed(() => {
  const ids = new Set(props.receipt?.citations)
  return props.receipt?.sections.filter(section => ids.has(section.id))
})
const label = (section: SectionLink) => section.title || t("writing.readStart")
</script>

<template>
  <div v-if="progress" class="progress" data-testid="reading-progress">
    <span>{{ t(`writing.stage_${progress.stage}`) }}<template v-if="progress.title"> · {{ progress.title }}</template></span>
    <small v-if="progress.batches > 1 || progress.total > 1">
      {{ t("writing.readCount", { n: progress.completed, total: progress.total }) }}
      <template v-if="progress.batches > 1"> · {{ t("writing.readBatches", { n: progress.batch, total: progress.batches }) }}</template>
    </small>
  </div>
  <div v-else-if="receipt && (!receipt.reused || citations?.length)" class="receipt" data-testid="reading-receipt">
    <details>
      <summary>
        <template v-if="!receipt.reused">
          {{ t(receipt.full && !receipt.protected ? "writing.readFull" : receipt.full ? "writing.readText" : "writing.readPart") }}
          <template v-if="!receipt.full && receipt.total > 1">
            · {{ t("writing.readCount", { n: receipt.completed, total: receipt.total }) }}
          </template>
        </template>
        <template v-if="citations?.length">
          {{ receipt.reused ? "" : " · " }}{{ t("writing.citationCount", { n: citations.length }) }}
        </template>
      </summary>
      <p v-if="receipt.protected">{{ t("writing.readMasked") }}</p>
      <div v-if="citations?.length" class="citations" :aria-label="t('writing.readCited')">
        <button v-for="section in citations" :key="section.id" type="button" data-testid="section-citation" @click="emit('jump', section)">
          <icon-tabler-file-text /><span>{{ label(section) }}</span>
        </button>
      </div>
      <details v-if="!receipt.reused && receipt.sections.length">
        <summary>{{ t("writing.readCount", { n: receipt.completed, total: receipt.total }) }}</summary>
        <button v-for="section in receipt.sections" :key="section.id" type="button" @click="emit('jump', section)">
          <span>{{ section.complete ? "✓" : "◐" }}</span>
          <span>{{ label(section) }}<template v-if="!section.complete"> · {{ t("writing.readPartial") }}</template></span>
          <icon-tabler-arrow-up-right />
        </button>
      </details>
    </details>
  </div>
</template>

<style scoped>
.progress { min-width:0; flex:1; font-size:13px; }
.progress span { display:block; white-space:nowrap; text-overflow:ellipsis; overflow:hidden; }
.progress small { display:block; font-size:12px; color:#526a84; }
.receipt { margin:5px 0; overflow-wrap:anywhere; font-size:13px; color:#48617c; }
summary { cursor:pointer; padding-block:4px; width:fit-content; }
summary:hover { color:#175ea9; }
button { color:#175ea9; display:flex; gap:6px; align-items:center; padding:5px 8px; border-radius:6px; text-align:left; min-width:0; max-width:100%; }
button svg { flex:none; }
button:hover, button:focus-visible { background:#e2eeff; text-decoration:underline; }
.citations { display:flex; gap:5px; flex-direction:column; margin:4px 0; }
.citations button { color:#175ea9; width:100%; }
@media (max-width:700px) { button, summary { min-height:40px; } }
</style>
