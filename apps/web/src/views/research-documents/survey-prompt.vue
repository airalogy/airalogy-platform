<script setup lang="ts">
import { useI18n } from "vue-i18n"

defineEmits<{ remove: [] }>()
const { t } = useI18n()
</script>

<template>
  <div class="mb-2 flex items-center gap-2 rounded-lg bg-blue-50 px-2 py-1 text-sm text-blue-800" data-testid="survey-prompt" role="status">
    <icon-tabler-search class="shrink-0" aria-hidden="true" />
    <span class="min-w-0 flex-1">{{ t("page.survey.prompt") }}</span>
    <n-button size="small" circle quaternary :aria-label="t('page.survey.removePrompt')" :title="t('page.survey.removePrompt')" @click="$emit('remove')">
      <template #icon>
        <icon-tabler-x />
      </template>
    </n-button>
  </div>
</template>
