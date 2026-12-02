<script setup lang="ts">
import { $t } from "@airalogy/shared/locales"

defineProps<{ direct: boolean, available: boolean, locked?: boolean }>()
const emit = defineEmits<{ change: [direct: boolean] }>()
</script>

<template>
  <fieldset class="my-3 min-w-0 border-0 p-0" data-testid="meeting-upload-mode">
    <legend class="mb-1 font-medium">{{ $t("externalAccess.meetingSaveMode") }}</legend>
    <n-radio-group
      :value="direct" :aria-label="$t('externalAccess.meetingSaveMode')"
      class="flex flex-wrap gap-x-4 gap-y-1" :disabled="locked"
      @update:value="value => emit('change', value === true)"
    >
      <n-radio :value="false">{{ $t("externalAccess.reviewEachFile") }}</n-radio>
      <n-radio :value="true" :disabled="!available">{{ $t("externalAccess.saveDirectly") }}</n-radio>
    </n-radio-group>
    <p v-if="direct || !available" class="mt-1 text-sm color-text-secondary">
      {{ $t(direct ? "externalAccess.directSaveHint" : "externalAccess.directSaveUnavailable") }}
    </p>
  </fieldset>
</template>
