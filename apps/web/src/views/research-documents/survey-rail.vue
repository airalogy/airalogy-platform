<script setup lang="ts">
import AiraSidePanel from "@/components/common/aira-side-panel.vue"
import { useWorkspaceAira } from "@/composables/useWorkspaceAira"
import { useI18n } from "vue-i18n"

const props = withDefaults(defineProps<{ title?: string, version?: string, open?: boolean, locked?: boolean }>(), { open: true })
const emit = defineEmits<{ close: [] }>()
const aira = useWorkspaceAira()!
const { t, locale } = useI18n()
const owner = Symbol("research")
let opener: Element | null
const removeLabel = computed(() => locale.value.startsWith("zh") ? "移除当前文档并返回对话" : "Remove current document and return to chat")
const active = computed(() => aira.surveyOwner.value === owner)
watch(() => props.open, (open) => {
  if (open) {
    opener = document.activeElement
    aira.startSurvey(owner)
  }
  else if (active.value) {
    aira.surveyOwner.value = undefined
  }
}, { immediate: true })
watch(active, show => !show && emit("close"))
onScopeDispose(() => {
  if (active.value)
    aira.surveyOwner.value = undefined
})
function close(back = false) {
  aira.surveyOwner.value = undefined
  if (back) {
    aira.open(opener instanceof HTMLElement ? opener : undefined, "", true)
  }
  else {
    const trigger = opener
    if (trigger instanceof HTMLElement)
      nextTick(() => trigger.focus({ preventScroll: true }))
  }
}
</script>

<template>
  <Teleport :to="aira.host.value || 'body'">
    <aira-side-panel :open="active" label="Aira" @close="close()">
      <section class="h-full min-h-0 flex flex-col bg-white" data-testid="research-rail">
        <header class="flex shrink-0 items-center gap-2 border-b border-gray-200 px-3 py-3">
          <n-icon class="shrink-0" :size="24" aria-hidden="true">
            <icon-shared-airalogy-chat />
          </n-icon>
          <strong class="shrink-0">Aira</strong>
          <div class="document-chip min-w-0 flex items-center gap-1 text-sm text-gray-600" :title="title">
            <icon-tabler-file-description class="shrink-0" aria-hidden="true" />
            <span class="min-w-0 truncate">{{ title || t("page.survey.research") }}</span>
            <small v-if="version" class="shrink-0">{{ version }}</small>
            <n-button :disabled="locked" data-testid="detach-document" size="small" quaternary circle :title="removeLabel" :aria-label="removeLabel" @click="close(true)">
              <template #icon>
                <icon-tabler-x :width="14" :height="14" />
              </template>
            </n-button>
          </div>
          <n-button class="ml-auto" size="small" quaternary circle :aria-label="t('common.close')" @click="close()">
            <template #icon>
              <icon-tabler-x />
            </template>
          </n-button>
        </header>
        <slot />
      </section>
    </aira-side-panel>
  </Teleport>
</template>

<style scoped>
.document-chip {
  background: #f3f5f8;
  border-radius: 8px;
  padding-inline-start: 8px;
  line-height: 1.4;
}
@media (pointer: coarse) {
  .document-chip :deep(button) { min-height: 38px; min-width: 38px }
}
</style>
