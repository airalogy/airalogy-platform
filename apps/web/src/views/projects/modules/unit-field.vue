<template>
  <n-form-item v-if="scope.units.length && scope.labId === labId" :label="$t('page.labs.access.unitOwner')">
    <div class="w-full min-w-0">
      <n-select
        v-model:value="value" filterable clearable :render-label="scope.renderLabel" :options="scope.choices"
        :disabled="!!original && !scope.directory.get(original)?.assignable"
        :placeholder="$t('page.labs.access.unitRoot')" data-testid="responsible-unit"
      />
      <p class="mt-1 text-sm text-slate-500">{{ $t("page.labs.access.unitHint") }}</p>
    </div>
  </n-form-item>
</template>

<script setup lang="ts">
import { useUnitWorkspace } from "@/composables/useUnitWorkspace"

defineProps<{ labId?: string | null, original?: number | null }>()
const value = defineModel<number | null>("value")
const scope = useUnitWorkspace()
</script>
