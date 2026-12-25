<script setup lang="ts">
import { useTemplateRef } from "vue"
import { useI18n } from "vue-i18n"
import SourcePanel from "../source-panel.vue"

defineProps<{ id: string }>()
const emit = defineEmits<{ draft: [body: string, actions: string[]] }>()
const { t } = useI18n()
const panel = useTemplateRef("panel")
const opened = ref(false)
defineExpose({ busy: computed(() => panel.value?.busy), editing: computed(() => panel.value?.editing) })
</script>

<template>
  <details data-testid="record-sources" @toggle="opened ||= ($event.target as HTMLDetailsElement).open">
    <summary><icon-tabler-microphone />{{ t("page.meetingSpace.sources") }}</summary>
    <p>{{ t("page.meetingPlan.uploadNote") }}</p>
    <source-panel v-if="opened" :id="id" ref="panel" manage @draft="(body, actions) => emit('draft', body, actions)" />
  </details>
</template>

<style scoped>
details { min-width: 0; border: 1px solid #dce3ec; border-radius: .65rem; padding: .8rem 1rem; }
summary { cursor: pointer; font-weight: 500; }
summary svg { display: inline; margin: 0 .45rem 0 .25rem; vertical-align: -.15em; color: #496889; }
p { margin-block: .5rem; color: var(--aira-text-secondary); font-size: .8125rem; }
</style>
