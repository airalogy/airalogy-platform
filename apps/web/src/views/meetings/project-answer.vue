<script setup lang="ts">
import type { ProjectTurn } from "@/service/api/meetings"
import { useAiraNarrowScreen } from "@/composables/useWorkspaceAira"
import AiraReply from "@airalogy/components/chat/modules/aira-reply.vue"
import { useI18n } from "vue-i18n"

const props = defineProps<{ turn: ProjectTurn }>()
const emit = defineEmits<{ navigate: [] }>()
const { t } = useI18n()
const narrow = useAiraNarrowScreen()
function followDocument(event: MouseEvent) {
  if (narrow.value && event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey)
    emit("navigate")
}
const work = computed(() => props.turn.retrieval?.work)
const sources = computed(() => props.turn.sources || [])
const sections = computed(() => props.turn.sections?.map((part) => {
  // Older turns only have a host-generated, numbered suffix. Never turn an
  // arbitrary number in the middle of a response into a link.
  const suffix = part.text.match(/(?:\s+\[\d+\])+$/)?.[0] || ""
  const numbers = part.citations ?? Array.from(suffix.matchAll(/\[(\d+)\]/g), m => Number(m[1]))
  const valid = numbers.length && numbers.every(n => n > 0 && n <= sources.value.length)
  return { kind: part.kind, body: valid ? part.text.slice(0, part.text.length - suffix.length) : part.text, numbers: valid ? numbers : [] }
}))
const selected = shallowRef<number[]>([])
const documents = computed(() => props.turn.retrieval?.documents)
const expanded = ref(!props.turn.sections?.length && props.turn.sources?.length === 1)
const list = ref<HTMLElement>()
const filtered = computed(() => sources.value.map((source, i) => ({ ...source, id: i + 1 }))
  .filter(source => !selected.value.length || selected.value.includes(source.id)))
function show(numbers: number[] = []) {
  const same = expanded.value && selected.value === numbers
  expanded.value = !same
  selected.value = numbers
  if (!same && numbers.length)
    nextTick(() => list.value?.scrollIntoView({ block: "nearest" }))
}
function toggleAll() {
  selected.value = []
  expanded.value = !expanded.value
}
</script>

<template>
  <section v-if="documents" data-testid="recent-project-documents" class="documents">
    <template v-if="sources.length">
      <header>
        <strong>{{ t(turn.partial ? "page.projectAira.latestDocuments" : "page.projectAira.recentDocuments", { n: sources.length }) }}</strong>
        <router-link v-if="turn.partial" :to="documents.href" @click="followDocument">{{ t("page.projectAira.allDocuments") }} →</router-link>
      </header>
      <ol>
        <li v-for="source in sources" :key="source.href">
          <router-link :to="source.href" @click="followDocument">
            <icon-tabler-file-text aria-hidden="true" />
            <span>
              {{ source.title }}
              <time v-if="source.updated_at" :datetime="source.updated_at">{{ source.updated_at.slice(0, 16).replace("T", " ") }}</time>
            </span>
            <icon-tabler-chevron-right aria-hidden="true" />
          </router-link>
        </li>
      </ol>
    </template>
    <p v-else class="m-0">{{ t("page.projectAira.noDocuments") }}</p>
  </section>
  <div v-else class="answer">
    <template v-if="sources.length || work || Object.keys(turn.retrieval?.counts || {}).length || Object.keys(turn.retrieval?.libraries || {}).length">
      <button class="summary" type="button" :aria-expanded="expanded" data-testid="answer-summary" @click="toggleAll">
        <icon-tabler-circle-check v-if="sources.length" class="text-emerald-600" />
        <icon-tabler-search v-else />
        {{ t(sources.length ? "page.projectAira.checked" : "page.projectAira.searched") }}
        <span v-if="sources.length">{{ t("page.projectAira.citations", { n: sources.length }) }}</span>
        <icon-tabler-chevron-down :class="{ 'rotate-180': expanded }" />
      </button>
      <div v-if="expanded" ref="list" class="evidence" data-testid="answer-evidence">
        <div v-if="!selected.length && turn.retrieval" class="counts">
          <span v-for="(count, kind) in turn.retrieval.counts" :key="kind">
            {{ t(`page.projectAira.kind.${kind}`) }} {{ count }}
          </span>
          <template v-for="(n, k) in turn.retrieval.libraries" :key="k">
            <span v-if="!n && !turn.retrieval.counts[k]">{{ t(`page.projectAira.kind.${k}`) }} 0</span>
          </template>
          <span v-if="!Object.keys(turn.retrieval.counts).length">{{ t("page.projectAira.empty") }}</span>
        </div>
        <button v-if="selected.length" type="button" class="text-xs text-primary" @click="selected = []">
          {{ t("page.projectAira.allSources") }}
        </button>
        <ol :aria-label="t('page.projectAira.sources')">
          <li v-for="source in filtered" :key="source.id">
            <a :href="source.href" target="_blank" rel="noopener" :aria-label="source.title">
              <span class="id">{{ source.id }}</span>
              <span class="min-w-0">
                <small v-if="source.kind">{{ t(`page.projectAira.kind.${source.kind}`) }} <template v-if="source.number">#{{ source.number }}</template></small>
                {{ source.title }}
                <small v-if="source.basis" class="block">{{ t(`page.projectAira.basis.${source.basis}`) }}<template v-if="source.doi"> · {{ source.doi }}</template></small>
                <small v-if="source.project || source.scope || source.version || source.revision" class="block">
                  {{ [source.project || (source.scope === "lab" ? (t("page.projectAira.organization")) : source.scope === "personal" ? t("page.projectAira.personal") : ""), source.version || source.revision ? `v${source.version || source.revision}` : ""].filter(Boolean).join(" · ") }}
                </small>
                <small v-if="source.kind === 'work' && source.state" class="block">{{ [t(`page.projectWork.states.${source.state}`), source.assignee, source.due].filter(Boolean).join(" · ") }}</small>
              </span>
              <icon-tabler-arrow-up-right class="ml-auto" />
            </a>
          </li>
        </ol>
      </div>
      <a v-if="work && work.total" class="work" :href="work.href" target="_blank" rel="noopener" data-testid="answer-work">
        <strong><icon-tabler-list-check />{{ t("page.projectAira.workCount", { n: work.total }) }}<icon-tabler-arrow-up-right class="ml-auto" /></strong>
        <div class="bar"><div :style="{ width: `${100 * work.done / work.total}%` }" /></div>
        <small>{{ t("page.projectAira.workProgress", { done: work.done, open: work.total - work.done - work.cancelled }) }}
          <template v-if="work.cancelled"> · {{ t("page.projectWork.states.cancelled") }} {{ work.cancelled }}</template>
        </small>
      </a>
    </template>
    <template v-if="sections?.length">
      <section v-for="(section, part) in sections" :key="part">
        <strong v-if="section.kind === 'suggestion'">{{ t("page.projectAira.suggestion") }}</strong>
        <aira-reply :source="section.body" />
        <button v-if="section.numbers.length" type="button" class="cite" data-testid="answer-citation" :aria-expanded="expanded && selected === section.numbers" @click="show(section.numbers)">
          <icon-tabler-link />{{ t("page.projectAira.citations", { n: section.numbers.length }) }}
        </button>
      </section>
    </template>
    <aira-reply v-else :source="turn.reply" />
    <p v-if="turn.partial" class="text-xs color-text-secondary">
      {{ t("page.projectAira.partial") }}
    </p>
  </div>
</template>

<style scoped>
.documents { min-width: 0; overflow-wrap: anywhere; }
.documents header { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 4px 12px; margin-bottom: 8px; }
.documents header a { color: #175db8; font-size: 13px; }
.documents ol { margin: 0; padding: 0; list-style: none; border: 1px solid #dce5f1; border-radius: 10px; overflow: hidden; }
.documents li + li { border-top: 1px solid #edf1f6; }
.documents li a { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; gap: 9px; align-items: center; padding: 9px 11px; line-height: 1.45; color: #1e4f91; }
.documents li a:hover, .documents li a:focus-visible { background: #f1f6fd; outline-offset: -2px; }
.documents time { display: block; color: #586d86; font-size: 12px; margin-top: 2px; font-variant-numeric: tabular-nums; }
.documents svg:last-child { font-size: 14px; color: #637790; }
.answer { display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; overflow-wrap: anywhere; }
.summary, .cite, .work strong, .evidence a, .counts { display: flex; gap: 6px; align-items: center; }
.summary, .cite { justify-self: start; color: #506783; font-size: 13px; min-height: 28px; }
.summary span, .cite, .id { background: #eff4fb; color: #215999; border-radius: 6px; font-size: 12px; padding: 2px 7px; }
.cite { margin-top: 4px; }
.summary:hover, .cite:hover, a:hover { color: #105bce; }
.evidence, .work { border-radius: 10px; border: 1px solid #dae4f2; padding: 10px 12px; }
.counts { flex-wrap: wrap; gap: 6px 12px; font-size: 13px; color: #435c7d; }
.evidence ol { list-style: none; margin: 0; padding: 0; }
.evidence a { padding: 8px 0; gap: 8px; }
.evidence li + li { border-top: 1px solid #eef1f6; }
svg, .id { flex-shrink: 0; }
.work { background: #f8faff; }
.bar { height: 5px; background: #e2eaf6; border-radius: 4px; overflow: hidden; margin: 9px 0 4px; }
.bar div { height: 100%; background: #168875; }
small { font-size: 12px; color: #526783; }
@media (pointer: coarse) { .summary, .cite, .evidence a { min-height: 36px; } }
</style>
