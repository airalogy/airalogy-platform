<script setup lang="ts">
import type { recordingPhase } from "./recording"
import { useI18n } from "vue-i18n"

defineProps<{ phase: NonNullable<ReturnType<typeof recordingPhase>>, disabled?: boolean }>()
defineEmits<{ record: [], reschedule: [], cancelBooking: [] }>()
const { t } = useI18n()
</script>

<template>
  <div class="record-prompt" data-testid="record-prompt">
    <span>{{ t(phase === "backfill" ? "page.meetingPlan.confirmHint" : "page.meetingPlan.recordHint") }}</span>
    <div class="actions">
      <n-button type="primary" size="small" :disabled="disabled" data-testid="record-meeting" @click="$emit('record')">
        <template #icon><icon-tabler-notes /></template>
        {{ t(`page.meetingPlan.${phase}`) }}
      </n-button>
      <template v-if="phase === 'backfill'">
        <n-button text size="small" :disabled="disabled" @click="$emit('reschedule')">{{ t("page.meetingPlan.reschedule") }}</n-button>
        <n-button text size="small" :disabled="disabled" @click="$emit('cancelBooking')">{{ t("page.meetingPlan.cancelBooking") }}</n-button>
      </template>
    </div>
  </div>
</template>

<style scoped>
.record-prompt {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: .5rem 1rem;
  margin-top: .25rem;
  padding: .75rem 1rem;
  border: 1px solid #dce7f6;
  border-radius: .65rem;
  background: #f6f9fe;
  color: #435875;
  font-size: .875rem;
}
.record-prompt span { flex: 1 1 15rem; }
.actions { display: flex; align-items: center; flex-wrap: wrap; gap: .35rem 1rem; }
@media (max-width: 600px) {
  .record-prompt { padding: .625rem .75rem; }
  .actions :deep(.n-button) { min-height: 40px; }
}
</style>
