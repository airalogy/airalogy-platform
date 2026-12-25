<script setup lang="ts">
import AiraActionButton from "@/components/common/aira-action-button.vue"
import {
  type Cue,
  draftTranscriptMinutes,
  type Person,
  type Source,
  sourceFile,
  spaceUrl,
  workspaceGet,
  workspaceSave,
} from "@/service/api/meeting-workspace"
import { downloadBlob } from "@/utils/downloadBlob"
import ChevronIcon from "~icons/tabler/chevron-right"
import DownloadIcon from "~icons/tabler/download"
import PencilIcon from "~icons/tabler/pencil"
import PlayIcon from "~icons/tabler/player-play"
import SparklesIcon from "~icons/tabler/sparkles"
import UploadIcon from "~icons/tabler/upload"
import { isAxiosError } from "axios"
import { useId } from "vue"
import { useI18n } from "vue-i18n"
import LinkedSpeaker from "./linked-speaker.vue"
import { type CitationTarget, transcriptClock as clock } from "./meeting-citations"
import TranscriptReview from "./transcript-review.vue"

const props = defineProps<{ id: string, manage: boolean }>()
const emit = defineEmits<{
  draft: [body: string, actions: string[]]
}>()
const { t, locale } = useI18n()
const tr = (key: string) => t(`page.meetingSpace.${key}`)
const source = ref<Source>()
const originalInfoOpen = ref(false)
const originalInfoId = useId()
const player = ref<HTMLAudioElement>()
const url = ref("")
const active = ref<number>()
const activeAction = shallowRef<() => Promise<void>>()
const busy = computed(() => !!activeAction.value)
const problem = ref("")
const editing = ref(false)
const imported = ref(false)
const page = ref(1)
const pageSize = 40
const transcriptList = ref<HTMLOListElement>()
const highlighted = ref<string>()
const offset = computed(() => (page.value - 1) * pageSize)
const working = ref<Cue[]>([])
let editingRevision: number
const speakers = ref<Person[]>([])
const matches = ref<Record<string, string[]>>(Object.create(null))
let disposed = false
onUnmounted(() => {
  disposed = true
  if (url.value)
    URL.revokeObjectURL(url.value)
})
async function run(action: () => Promise<void>) {
  if (busy.value)
    return
  problem.value = ""
  activeAction.value = action
  try {
    await action()
  }
  catch (e) {
    const detail = isAxiosError(e) ? e.response?.data?.detail : undefined
    const reversed = typeof detail === "string" && /^Invalid transcript: Cue (\d+): end time precedes start time$/.exec(detail)
    const malformed = typeof detail === "string" && /^Invalid transcript: Invalid subtitle near line (\d+)$/.exec(detail)
    if (reversed)
      problem.value = t("page.meetingSpace.reversedCue", { index: reversed[1] })
    else if (malformed)
      problem.value = t("page.meetingSpace.invalidSubtitleLine", { line: malformed[1] })
    else if (detail === "Transcript changed; review before saving")
      problem.value = tr("transcriptConflict")
    else if (action === draft && isAxiosError(e) && e.response?.status === 409)
      problem.value = tr("transcriptDraftConflict")
    else
      problem.value = typeof detail === "string" ? detail : (e as Error).message || tr("failed")
  }
  finally {
    activeAction.value = undefined
  }
}
async function refresh() {
  source.value = await workspaceGet<Source>(`${spaceUrl(props.id)}/sources`)
}
let ready: Promise<void> | undefined
onMounted(() => {
  ready = run(refresh)
})
async function edit(fresh = false) {
  page.value = 1
  imported.value = fresh
  const transcript = source.value?.transcript
  if (!transcript)
    return
  const result = await workspaceGet<{ people: Person[], matches: Record<string, string[]> }>(
    `${spaceUrl(props.id)}/speakers`,
  )
  speakers.value = result.people
  matches.value = Object.assign(Object.create(null), result.matches)
  working.value = transcript.cues.map(c => ({ ...c }))
  editingRevision = transcript.revision
  editing.value = true
}
async function save() {
  await workspaceSave(`${spaceUrl(props.id)}/transcript`, "PUT", {
    expected_revision: editingRevision,
    cues: working.value.map(({ segment_id, start, end, speaker, text, account_id }) => ({
      segment_id,
      start,
      end,
      speaker,
      text,
      account_id,
    })),
  })
  await refresh()
  editing.value = false
}
function cancelEdit() {
  editing.value = false
  return run(refresh)
}
async function upload(event: Event, kind: "audio" | "transcript") {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file)
    return
  input.value = ""
  const data = new FormData()
  data.set("file", file)
  await run(async () => {
    await workspaceSave(`${spaceUrl(props.id)}/${kind}`, "POST", data)
    await refresh()
    if (kind === "transcript")
      await edit(true)
  })
}
async function play(ms = 0) {
  if (!url.value) {
    const blob = await sourceFile(props.id, "audio")
    if (disposed)
      return
    url.value = URL.createObjectURL(blob)
    await nextTick()
  }
  if (player.value) {
    const audio = player.value
    if (audio.readyState < HTMLMediaElement.HAVE_METADATA) {
      await new Promise<void>((resolve, reject) => {
        function cleanup() {
          audio.removeEventListener("loadedmetadata", loaded)
          audio.removeEventListener("error", failed)
        }
        function loaded() {
          cleanup()
          resolve()
        }
        function failed() {
          cleanup()
          reject(new Error(tr("failed")))
        }
        audio.addEventListener("loadedmetadata", loaded)
        audio.addEventListener("error", failed)
      })
    }
    if (disposed)
      return
    audio.currentTime = ms / 1000
    await audio.play()
  }
}
const downloadOptions = computed(() => {
  const untimed = source.value?.transcript?.cues.some(c => c.start === null)
  return [
    { key: "original", label: tr("original") },
    {
      key: "current",
      type: "group" as const,
      label: tr("exportCurrent"),
      children: ["vtt", "srt", "txt"].map(format => ({
        key: format,
        label: format.toUpperCase(),
        disabled: format !== "txt" && untimed,
      })),
    },
  ]
})
function selectDownload(format: string) {
  return run(() => download(format))
}
async function download(fmt: string) {
  downloadBlob(
    await sourceFile(props.id, `transcript/${fmt}`),
    fmt === "original" ? source.value!.transcript!.filename : `transcript.${fmt}`,
  )
}
async function draft() {
  const result = await draftTranscriptMinutes(props.id, locale.value)
  if (disposed)
    return
  emit("draft", result.body, result.actions)
}
async function locate(target: CitationTarget) {
  await ready
  if (disposed || !source.value)
    return
  const cues = source.value.transcript?.cues || []
  let index = "segment" in target
    ? cues.findIndex(cue => cue.segment_id === target.segment)
    : cues.findIndex(cue => cue.start === target.milliseconds)
  if (index < 0 && "milliseconds" in target)
    index = cues.findIndex(cue => cue.start !== null && cue.end !== null && cue.start <= target.milliseconds && target.milliseconds < cue.end)
  const cue = cues[index]
  if (cue) {
    page.value = Math.floor(index / pageSize) + 1
    highlighted.value = cue.segment_id
    await nextTick()
    const row = transcriptList.value?.children[index % pageSize] as HTMLElement | undefined
    row?.focus({ preventScroll: true })
    row?.scrollIntoView({ block: "center" })
  }
  else {
    problem.value = tr("citationMissing")
  }
  const ms = "milliseconds" in target ? target.milliseconds : cue?.start
  if (ms != null && source.value.audio)
    await run(() => play(ms))
}
defineExpose({ locate, busy, editing })
</script>

<template>
  <section class="source-panel meeting-surface" :aria-label="tr('sources')">
    <p v-if="problem" role="alert">
      {{ problem }} <button v-if="!editing" type="button" @click="run(refresh)">
        {{ t("common.retry") }}
      </button>
    </p>
    <n-skeleton v-if="!source && !problem" text :repeat="3" />
    <template v-if="source">
      <header class="meeting-section-head">
        <div class="meeting-tools source-heading">
          <h2 class="aira-type-section-title m-0">{{ tr(source.transcript ? "transcriptTitle" : "sources") }}</h2>
          <span v-if="source.transcript" class="segment-count">
            {{ t("page.meetingSpace.segmentCount", { count: source.transcript.cues.length }) }}
          </span>
        </div>
        <div v-if="source.transcript && manage && !editing" class="meeting-tools source-actions">
          <n-button size="small" :disabled="busy" @click="run(() => edit())">
            <template #icon><n-icon aria-hidden="true"><pencil-icon /></n-icon></template>
            {{ tr("correct") }}
          </n-button>
          <aira-action-button :disabled="busy" :loading="activeAction === draft" @click="run(draft)">
            <template #icon><sparkles-icon /></template>
            {{ tr("draft") }}
          </aira-action-button>
        </div>
      </header>
      <div v-if="manage || source.audio || source.transcript" class="source-tools">
        <label v-if="manage && !source.audio" class="source-tool">
          <upload-icon aria-hidden="true" /><span>{{ tr("addAudio") }}</span>
          <input class="sr-only" type="file" accept=".mp3,.m4a,.mp4,.wav,.ogg,.webm,.flac,.aac" :disabled="busy" @change="upload($event, 'audio')">
        </label>
        <label v-if="manage && !source.transcript" class="source-tool">
          <upload-icon aria-hidden="true" /><span>{{ tr("importTranscript") }}</span>
          <input class="sr-only" type="file" accept=".srt,.vtt,.txt" :disabled="busy" @change="upload($event, 'transcript')">
        </label>
        <button v-if="source.audio && !url" type="button" class="source-tool" :disabled="busy" @click="run(() => play())">
          <play-icon aria-hidden="true" /><span>{{ tr("play") }}</span>
        </button>
        <n-dropdown v-if="source.transcript" trigger="click" :options="downloadOptions" @select="selectDownload">
          <button type="button" class="source-tool" aria-haspopup="menu" :disabled="busy">
            <download-icon aria-hidden="true" /><span>{{ tr("export") }}</span>
          </button>
        </n-dropdown>
        <button v-if="source.transcript" type="button" class="source-tool" :aria-controls="originalInfoId" :aria-expanded="originalInfoOpen" @click="originalInfoOpen = !originalInfoOpen">
          <chevron-icon class="source-chevron" aria-hidden="true" /><span>{{ tr("originalInfo") }}</span>
        </button>
        <div v-if="source.transcript" v-show="originalInfoOpen" :id="originalInfoId" class="source-original">
          <div>{{ tr("originalFilename") }} · <bdi>{{ source.transcript.filename }}</bdi></div>
          <p v-if="source.transcript.cues.some(c => c.start !== null && c.start === c.end)">{{ tr("timePointExport") }}</p>
        </div>
      </div>
      <audio v-if="url" ref="player" :src="url" controls class="my-2 w-full" @timeupdate="active = player?.currentTime" />
      <p v-if="!source.audio && !source.transcript" class="aira-text-muted my-3">{{ tr("emptySources") }}</p>
      <template v-if="source.transcript">
        <transcript-review
          v-if="editing"
          v-model="working"
          :inert="busy"
          :people="speakers"
          :matches="matches"
          :offset="offset"
          :page-size="pageSize"
        />
        <ol v-else ref="transcriptList" class="transcript-list m-0 list-none p-0">
          <li
            v-for="(cue, i) in source.transcript.cues.slice(offset, offset + pageSize)"
            :key="offset + i"
            class="transcript-cue"
            tabindex="-1"
            :aria-current="highlighted === cue.segment_id ? 'location' : undefined"
            :class="{
              untimed: cue.start === null,
              playing:
                active !== undefined
                && cue.start !== null
                && active * 1000 >= cue.start
                && active * 1000 < cue.end!,
            }"
          >
            <component
              :is="source.audio ? 'button' : 'span'"
              v-if="cue.start !== null"
              class="cue-time"
              :disabled="source.audio && busy || undefined"
              @click="source.audio && run(() => play(cue.start!))"
            >
              {{ clock(cue.start, cue.start === cue.end) }}<template v-if="cue.start === cue.end"> · {{ tr("timePoint") }}</template>
            </component>
            <div class="cue-speaker">
              <linked-speaker
                v-if="cue.account_id"
                :name="cue.account_name || cue.speaker || tr('unknown')"
                :username="source.transcript.linked_usernames?.[cue.account_id]"
                :original="cue.speaker"
              />
              <strong v-else>{{ cue.speaker || tr("unknown") }}</strong>
            </div>
            <p class="cue-words">{{ cue.text }}</p>
          </li>
        </ol>
        <n-pagination class="mt-4"
                      v-if="source.transcript.cues.length > pageSize"
                      v-model:page="page"
                      :page-size="pageSize"
                      :item-count="source.transcript.cues.length"
                      :page-slot="3"
        />
        <div v-if="editing" class="review-actions">
          <n-button type="primary" :disabled="busy" @click="run(save)">{{ t("common.save") }}</n-button>
          <n-button :disabled="busy" @click="cancelEdit">{{ imported ? tr("skipLinks") : t("common.cancel") }}</n-button>
        </div>
      </template>
    </template>
  </section>
</template>

<style scoped>
.transcript-cue.playing {
  background: #edf5ff;
  border-color: #2671b9;
}
.transcript-cue[aria-current="location"] {
  background: #eaf3ff;
  box-shadow: inset 3px 0 #2568ae;
  border-radius: .35rem;
}
.transcript-cue[aria-current="location"]:focus { outline: 1px solid #7ba5d3; outline-offset: -1px; }
.source-tools {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: .15rem 1.1rem;
  padding-block: .6rem;
  margin-top: .65rem;
  border-top: 1px solid #e6ebf1;
  color: var(--aira-text-secondary);
  font-size: .8125rem;
}
.source-tool {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: .375rem;
  min-height: 2rem;
  max-width: 100%;
  padding: 0;
  border-radius: .25rem;
  font: inherit;
  line-height: 1.4;
  text-align: start;
  color: inherit;
  cursor: pointer;
}
.source-tool > svg { display: block; flex: none; width: 1rem; height: 1rem; }
.source-tool:hover { color: var(--aira-text-primary); }
.source-tool:focus-visible, .source-tool:has(input:focus-visible) { outline: 2px solid #2371c4; outline-offset: 2px; }
.source-tool:disabled, .source-tool:has(input:disabled) { opacity: .5; cursor: default; }
.source-tool[aria-expanded="true"] .source-chevron { transform: rotate(90deg); }
.source-original { flex-basis: 100%; min-width: 0; overflow-wrap: anywhere; }
@media (pointer: coarse) {
  .source-tool, .source-actions .n-button { min-height: 44px; }
}
.source-heading { align-items: baseline; column-gap: .5rem; }
.segment-count { color: var(--aira-text-secondary); font-size: .8125rem; white-space: nowrap; }
.source-actions { gap: .5rem; }
@media (max-width: 520px) {
  .source-actions { width: 100%; }
  .source-actions .n-button { flex: 1 0 auto; }
}
.transcript-cue {
  display: grid;
  grid-template-columns: minmax(5rem, max-content) minmax(0, 1fr);
  grid-template-areas: "time speaker" ". words";
  align-items: baseline;
  gap: .25rem 1rem;
  padding: .85rem .35rem;
  border-top: 1px solid #e4e9ef;
}
.transcript-cue.untimed { grid-template-columns: 1fr; grid-template-areas: "speaker" "words"; }
.cue-time { grid-area: time; font: .8rem/1.5 var(--aira-font-mono); color: #51677e; text-align: start; }
button.cue-time { text-decoration: underline; text-underline-offset: 3px; }
.cue-speaker { grid-area: speaker; min-width: 0; }
.cue-words { grid-area: words; margin: 0; white-space: pre-wrap; color: #273849; line-height: 1.75; }
@media (max-width: 600px) {
  .transcript-cue {
    grid-template-columns: auto minmax(0, 1fr);
    grid-template-areas: "time speaker" "words words";
    column-gap: .55rem;
  }
}
.review-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: .6rem;
  padding-top: 1rem;
  border-top: 1px solid #e4e9ef;
  margin-top: 1rem;
}
@media (pointer: coarse) {
  .review-actions .n-button { min-height: 44px; }
}
</style>
