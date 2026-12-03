<script setup lang="ts">
import { $t } from "@airalogy/shared/locales"

defineProps<{ direct: boolean, available: boolean, locked?: boolean }>()
const emit = defineEmits<{ change: [direct: boolean] }>()
</script>

<template>
  <fieldset class="my-3 min-w-0 border-0 p-0" data-testid="protocol-publish-mode">
    <legend class="mb-1 font-medium">
      {{ $t("externalResearch.publishMode") }}
    </legend>
    <n-radio-group :value="direct" :aria-label="$t('externalResearch.publishMode')" :disabled="locked" class="flex flex-wrap gap-x-4 gap-y-1" @update:value="v => emit('change', v === true)">
      <n-radio :value="false">
        {{ $t("externalResearch.reviewNew") }}
      </n-radio>
      <n-radio :value="true" :disabled="!available">
        {{ $t("externalResearch.directNew") }}
      </n-radio>
    </n-radio-group>
    <p class="mt-1 text-sm color-text-secondary">
      {{ $t(available ? "externalResearch.directHint" : "externalResearch.directUnavailable") }}
    </p>
  </fieldset>
</template>
