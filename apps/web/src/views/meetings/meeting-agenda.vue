<script setup lang="ts">
import type { Meeting, MeetingAgenda } from "@/service/api/meetings"
import AimdWriting from "@/components/common/aimd-writing.vue"
import AiraActionButton from "@/components/common/aira-action-button.vue"
import DocumentMarkdown from "@/components/common/document-markdown.vue"
import { prepareMeeting } from "@/service/api/meetings"
import EvidenceLinks from "@/views/project-work/evidence-links.vue"
import { useI18n } from "vue-i18n"
import { agendaText, setAgendaText } from "./continuity"

const props = defineProps<{ projectId: string, editing?: boolean, previous?: Meeting }>()
const agenda = defineModel<MeetingAgenda>({ required: true })
const { t, locale } = useI18n()
const tr = (key: string) => t(`page.meetingPlan.${key}`)
const busy = ref(false)
const failed = ref(false)
const draft = ref<Awaited<ReturnType<typeof prepareMeeting>>>()
const text = computed({
  get: () => agendaText(agenda.value, tr("minutes")),
  set: value => setAgendaText(agenda.value, value),
})
const writer = ref<InstanceType<typeof AimdWriting>>()
defineExpose({ flush: () => writer.value?.flush() })
const focus = ref("")
const visible = computed(() => agenda.value.materials.filter(m => m.available !== false))
async function generate() {
  if (!props.previous || busy.value)
    return
  failed.value = false
  busy.value = true
  try {
    draft.value = await prepareMeeting(props.previous, locale.value, "agenda", focus.value)
  }
  catch {
    failed.value = true
  }
  finally {
    busy.value = false
  }
}
function apply() {
  if (!draft.value)
    return
  text.value = [text.value, agendaText(draft.value, tr("minutes"))].filter(Boolean).join("\n\n")
  draft.value = undefined
}
</script>

<template>
  <section v-if="editing" class="agenda" data-testid="meeting-agenda">
    <div class="flex flex-wrap items-center gap-2">
      <icon-tabler-list-details class="text-primary" /><strong>{{ tr('agenda') }}</strong>
      <small>{{ tr('optional') }}</small>
      <n-button v-if="!text.trim()" class="ml-auto" type="primary" text size="small" @click="text = tr('templateBody')">{{ tr('template') }}</n-button>
    </div>
    <aimd-writing ref="writer" purpose="agenda" v-model="text" :placeholder="tr('agendaHint')" :label="tr('agenda')" data-testid="agenda-body" />
    <p v-if="text.length > 200000" role="alert">{{ tr('agendaFull') }}</p>
    <div v-if="previous?.can_prepare" class="assist">
      <n-input v-model:value="focus" :placeholder="tr('focus')" :maxlength="1000" class="min-w-0 flex-1" :aria-label="tr('focus')" />
      <aira-action-button :loading="busy" data-testid="draft-agenda" @click="generate">{{ tr("generate") }}</aira-action-button>
      <small class="w-full">{{ tr('aiHint') }}</small>
    </div>
    <p v-if="failed" role="alert">{{ tr("aiFailed") }}</p>
    <section v-if="draft" class="draft">
      <strong>{{ tr('briefing') }}</strong>
      <p class="whitespace-pre-line">{{ draft.briefing }}</p>
      <p v-if="draft.goal">{{ draft.goal }}</p>
      <ol><li v-for="(row, i) in draft.topics" :key="i">{{ row.title }} {{ row.speaker }} <small v-if="row.minutes">{{ row.minutes }} {{ tr("minutes") }}</small> <span v-if="row.decision">· {{ row.decision }}</span></li></ol>
      <div class="flex gap-2">
        <n-button size="small" type="primary" @click="apply">{{ tr("use") }}</n-button>
        <n-button size="small" @click="draft = undefined">{{ t('common.cancel') }}</n-button>
      </div>
    </section>

    <slot />
  </section>
  <section v-else class="agenda" data-testid="meeting-agenda">
    <document-markdown v-if="text.trim()" :body="text" format="aimd" />
    <slot v-else name="empty"><span>{{ tr("noAgenda") }}</span></slot>
    <div v-if="visible.length || $slots.assets" class="reading">
      <evidence-links v-if="visible.length" :project-id="projectId" :model-value="visible" />
      <slot name="assets" />
    </div>
  </section>
</template>

<style scoped>
.agenda { display:grid; gap:12px; min-width:0; grid-template-columns:minmax(0,1fr); overflow-wrap:anywhere; }
.agenda :deep(.aimd-renderer > :first-child) { margin-top:0; }
.agenda :deep(.aimd-renderer h2) { font-size:1.15rem; }
.agenda strong { color:var(--aira-text-primary); font-size:1rem; }
small { color:#5c7189; }
.assist { display:flex; align-items:center; flex-wrap:wrap; gap:8px; }
.assist :deep(.n-input) { flex-basis:14rem; }
.draft { padding:16px; display:grid; gap:8px; background:#f1f6ff; border-radius:10px; }
.draft p { margin:0; }
.reading { display:grid; gap:6px; }
.reading:empty { display:none; }
</style>
