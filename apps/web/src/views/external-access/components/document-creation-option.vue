<script setup lang="ts">
import { $t } from "@airalogy/shared/locales"
import { directDocumentScope } from "./project-coverage"

const props = defineProps<{ available: boolean, locked?: boolean }>()
const scopes = defineModel<string[]>({ required: true })

function select(enabled: boolean) {
  if (props.locked || !props.available)
    return
  const other = scopes.value.filter(scope => scope !== directDocumentScope)
  scopes.value = enabled ? [...other, directDocumentScope] : other
}
</script>

<template>
  <div class="my-3 min-w-0" data-testid="project-document-option">
    <n-checkbox :checked="scopes.includes(directDocumentScope)" :disabled="!available || locked" @update:checked="select">
      {{ $t("externalAccess.createProjectDocument") }}
    </n-checkbox>
    <p class="mt-1 text-sm color-text-secondary">
      {{ $t(available ? "externalAccess.projectDocumentHint" : "externalAccess.projectDocumentUnavailable") }}
    </p>
  </div>
</template>
