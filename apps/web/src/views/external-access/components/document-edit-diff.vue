<script setup lang="ts">
import { diffLines } from "diff"

const props = defineProps<{ before: string, after: string }>()
// Bound edit distance for completely rewritten long documents.
const lines = computed(() => diffLines(props.before, props.after, { maxEditLength: 600, newlineIsToken: true }))
</script>

<template>
  <section class="changes" data-testid="document-edit-diff">
    <div class="legend">
      <span class="removed">− {{ $t("writing.before") }}</span>
      <span class="added">+ {{ $t("writing.after") }}</span>
    </div>
    <div v-if="lines" class="comparison">
      <div v-for="(line, index) in lines" :key="index" :class="{ removed: line.removed, added: line.added }">
        <span>{{ line.added ? '+' : line.removed ? '−' : '' }}</span><pre>{{ line.value }}</pre>
      </div>
    </div>
    <div v-else class="comparison">
      <pre class="removed">{{ before }}</pre>
      <pre class="added">{{ after }}</pre>
    </div>
  </section>
</template>

<style scoped>
.legend { display: flex; gap: 12px; margin-bottom: 8px; }
.legend span { padding: 3px 10px; border-radius: 5px; }
.comparison { max-height: 44dvh; overflow: auto; border: 1px solid #dce3ec; border-radius: 8px; }
.comparison > div { display: grid; grid-template-columns: 18px minmax(0, 1fr); padding: 6px 10px; }
pre { font: inherit; white-space: pre-wrap; overflow-wrap: anywhere; margin: 0; }
.removed { background: #fff0f0; color: #962d35; }
.added { background: #e7f8ee; color: #156342; }
@media (max-width: 480px) {
  .comparison { max-height: 30dvh; }
}
</style>
