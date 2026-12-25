<script setup lang="ts">
import { useI18n } from "vue-i18n"

defineProps<{ compact?: boolean }>()
const { t } = useI18n()
</script>

<template>
  <details class="aimd-help">
    <summary>
      <icon-tabler-help-circle aria-hidden="true" />
      <span v-if="!compact">{{ t("common.aimdName") }} · </span>{{ t("common.aimdHelp") }}
    </summary>
    <div>
      <strong v-if="compact">{{ t("common.aimdName") }}</strong>
      <p>{{ t("common.aimdHint") }}</p>
      <pre>{{ t("common.aimdExamples") }}</pre>
      <p v-if="!compact">{{ t("common.aimdImport") }}</p>
    </div>
  </details>
</template>

<style scoped>
.aimd-help { display:block; color:#566d86; font-size:12px; line-height:1.55; margin-top:6px; }
summary { display:flex; flex-wrap:wrap; align-items:center; gap:4px; cursor:pointer; width:fit-content; padding:2px 0; }
summary::-webkit-details-marker { display:none; }
summary:hover, details[open] summary { color:#1660bb; }
summary svg { font-size:15px; }
div { margin-top:6px; padding:10px 14px; background:#f5f8fc; border-radius:8px; font-size:13px; }
pre { white-space:pre-wrap; margin:6px 0; color:#1b476b; }
p { margin:0; }
</style>
