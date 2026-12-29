<script setup lang="ts">
import AiraShortcut from "@/components/common/aira-shortcut.vue"
import { useInstanceStore } from "@/store/modules/instance"
import { useI18n } from "vue-i18n"

defineProps<{ hasTurns: boolean, disabled?: boolean }>()
defineEmits<{ start: [], draft: [], adjust: [] }>()
const instance = useInstanceStore()
const { t } = useI18n()
</script>

<template>
  <div v-if="instance.aiEnabled" class="inline-flex items-center gap-1">
    <aira-shortcut v-if="!hasTurns" action="survey" :disabled="disabled" data-testid="survey-from-chat" @click="$emit('start')">
      {{ t("page.survey.start") }}
    </aira-shortcut>
    <template v-else>
      <button type="button" class="draft" :disabled="disabled" data-testid="survey-from-chat" @click="$emit('draft')">
        <icon-tabler-file-text aria-hidden="true" />{{ t("page.survey.create") }}
      </button>
      <button type="button" :disabled="disabled" :title="t('page.survey.materials')" :aria-label="t('page.survey.materials')" data-testid="draft-materials" @click="$emit('adjust')">
        <icon-tabler-adjustments-horizontal aria-hidden="true" />
      </button>
    </template>
  </div>
</template>

<style scoped>
button { display:inline-flex; align-items:center; justify-content:center; gap:6px; min-height:34px; min-width:34px; border-radius:8px; color:#4e6784; font-size:14px; }
.draft { padding:5px 11px; color:#185dbd; background:#f1f6ff; }
button:enabled:hover, button:focus-visible { color:#104fa7; background:#e2eeff; }
button:disabled { opacity:.5; }
svg { width:17px; height:17px; }
@media (pointer:coarse) { button { min-height:44px; min-width:44px; } }
</style>
