<script setup lang="ts">
import { $t } from "@airalogy/shared/locales"
import { directDocumentScopes, directDocumentUpdateScope, scopeLabel } from "./project-coverage"

const props = defineProps<{ available: boolean, requested?: string[], locked?: string[] }>()
const scopes = defineModel<string[]>({ required: true })
const options = computed(() => directDocumentScopes.filter(scope => !props.requested || props.requested.includes(scope)))

function select(scope: string, enabled: boolean) {
  if (props.locked?.includes(scope) || !props.available || !options.value.includes(scope))
    return
  const other = scopes.value.filter(s => s !== scope)
  scopes.value = enabled ? [...other, scope] : other
}
</script>

<template>
  <div v-if="options.length" class="my-3 min-w-0 border rounded-lg p-3 space-y-2" data-testid="project-document-option">
    <p class="text-sm color-text-secondary">
      {{ $t(available ? "externalAccess.projectDocumentHint" : "externalAccess.projectDocumentUnavailable") }}
    </p>
    <div v-for="scope in options" :key="scope">
      <n-checkbox
        :data-testid="scope === directDocumentUpdateScope ? 'allow-document-update' : 'allow-document-create'"
        :aria-disabled="!available || !!locked?.includes(scope)"
        :checked="scopes.includes(scope)" :disabled="!available || locked?.includes(scope)"
        @update:checked="enabled => select(scope, enabled)"
      >
        {{ scopeLabel(scope) }}
      </n-checkbox>
    </div>
    <p v-if="available && scopes.includes(directDocumentUpdateScope)" class="text-sm color-text-secondary">
      {{ $t("externalAccess.documentUpdateHint") }}
    </p>
  </div>
</template>
