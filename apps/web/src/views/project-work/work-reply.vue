<script setup lang="ts">
import type { WorkEvent } from "@/service/api/project-work"
import { useI18n } from "vue-i18n"

defineProps<{
  preview?: WorkEvent["payload"]["reply_preview"]
  editing?: boolean
  disabled?: boolean
}>()
defineEmits<{ cancel: [] }>()
const { t } = useI18n()
</script>

<template>
  <blockquote class="work-reply" :data-testid="editing ? 'reply-target' : 'reply-preview'">
    <div>
      <strong>{{ t('page.projectWork.reply') }} {{ preview?.actor }}</strong>
      <p>{{ preview?.body || t("page.projectWork.earlierComment") }}</p>
    </div>
    <n-button v-if="editing" type="primary" text size="small" :disabled="disabled" @click="$emit('cancel')">
      {{ t("common.cancel") }}
    </n-button>
  </blockquote>
</template>

<style scoped>
.work-reply {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: .75rem;
  border-left: 3px solid #8eb8ee;
  background: #f2f6fc;
  border-radius: 0 6px 6px 0;
  padding: .5rem .75rem;
  margin: .35rem 0;
  color: var(--aira-text-secondary);
  font-size: .85rem;
  overflow-wrap: anywhere;
}
.work-reply strong { font-weight: 550; color: var(--aira-text-primary); }
.work-reply p { margin: .15rem 0 0; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.work-reply button { flex-shrink: 0; }
</style>
