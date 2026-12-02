<script setup lang="ts">
import type { Cue, Source } from "@/service/api/meeting-workspace"
import type { InsertCitation } from "./meeting-citations"
import { spaceUrl, workspaceGet } from "@/service/api/meeting-workspace"
import QuoteIcon from "~icons/tabler/quote"
import { useI18n } from "vue-i18n"
import { transcriptClock } from "./meeting-citations"

const props = defineProps<{ id: string, capture: () => InsertCitation | undefined }>()
const { t } = useI18n()
const tr = (key: string) => t(`page.meetingSpace.${key}`)
const show = ref(false)
const loading = ref(false)
const failure = ref("")
const cues = shallowRef<Cue[]>([])
const query = ref("")
const page = ref(1)
const pageSize = 30
let insert: InsertCitation | undefined
let refocus: (() => void) | undefined
let request = 0
const filtered = computed(() => {
  const term = query.value.trim().toLowerCase()
  return cues.value.map((cue, index) => ({ cue, index })).filter(({ cue }) =>
    !term || [cue.account_name, cue.speaker, cue.text, cue.start === null ? "" : transcriptClock(cue.start)].some(s => s?.toLowerCase().includes(term)))
})
const visible = computed(() => filtered.value.slice((page.value - 1) * pageSize, page.value * pageSize))
watch(query, () => {
  page.value = 1
}, { flush: "sync" })
function position(cue: Cue, index: number) {
  return cue.start === null ? t("page.meetingSpace.segmentNumber", { n: index + 1 }) : transcriptClock(cue.start, cue.start % 1000 !== 0)
}
async function load() {
  const current = ++request
  failure.value = ""
  loading.value = true
  try {
    const response = await workspaceGet<Source>(`${spaceUrl(props.id)}/sources`)
    if (current === request)
      cues.value = response.transcript?.cues || []
  }
  catch {
    if (current === request)
      failure.value = tr("citationLoadFailed")
  }
  finally {
    if (current === request)
      loading.value = false
  }
}
function open() {
  insert = props.capture()
  refocus = undefined
  show.value = true
  cues.value = []
  query.value = ""
  page.value = 1
  if (insert)
    void load()
  else
    failure.value = tr("citationCursor")
}
function choose(cue: Cue, index: number) {
  const speaker = cue.account_name || cue.speaker
  refocus = insert?.({
    label: [position(cue, index), speaker].filter(Boolean).join(" · "),
    href: `#meeting-cue-${cue.segment_id}`,
  })
  show.value = false
}
function closed() {
  request++
  refocus?.()
  refocus = undefined
  insert = undefined
  cues.value = []
  loading.value = false
}
</script>

<template>
  <n-button size="small" attr-type="button" @mousedown.prevent @click="open">
    <template #icon><quote-icon aria-hidden="true" /></template>
    {{ tr("citeSpeech") }}
  </n-button>
  <n-modal v-model:show="show" preset="card" role="dialog" aria-modal="true" :aria-label="tr('citeSpeech')" :title="tr('citeSpeech')" style="width: min(38rem, calc(100vw - 1.5rem))" @after-leave="closed">
    <n-input v-model:value="query" clearable :placeholder="tr('searchSpeech')" :input-props="{ 'aria-label': tr('searchSpeech') }" />
    <p v-if="failure" role="alert">{{ failure }} <n-button v-if="insert" text @click="load">{{ t("common.retry") }}</n-button></p>
    <n-skeleton v-else-if="loading" class="mt-4" text :repeat="3" />
    <p v-else-if="!visible.length" role="status">{{ tr(cues.length ? "noMatchingSpeech" : "noSpeech") }}</p>
    <ul v-else class="speech-options">
      <li v-for="{ cue, index } in visible" :key="cue.segment_id">
        <button type="button" @click="choose(cue, index)">
          <span class="speech-position">{{ position(cue, index) }}</span>
          <strong>{{ cue.account_name || cue.speaker || tr("unknown") }}</strong>
          <span class="speech-excerpt">{{ cue.text }}</span>
        </button>
      </li>
    </ul>
    <n-pagination v-if="filtered.length > pageSize" v-model:page="page" :item-count="filtered.length" :page-size="pageSize" :page-slot="3" class="mt-3" />
  </n-modal>
</template>

<style scoped>
.speech-options { max-height: min(54dvh, 30rem); overflow: auto; margin: .7rem 0 0; padding: 0; list-style: none; }
.speech-options li + li { border-top: 1px solid #e4e9ef; }
.speech-options button { width: 100%; text-align: start; padding: .65rem .5rem; border-radius: .3rem; }
.speech-options button:hover, .speech-options button:focus-visible { background: #edf5ff; }
.speech-position { color: #4c6178; font-variant-numeric: tabular-nums; margin-inline-end: .65rem; }
.speech-excerpt { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; overflow-wrap: anywhere; margin-top: .25rem; }
</style>
