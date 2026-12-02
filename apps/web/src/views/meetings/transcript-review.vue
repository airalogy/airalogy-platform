<script setup lang="ts">
import type { Cue, Person } from "@/service/api/meeting-workspace"
import PencilIcon from "~icons/tabler/pencil"
import { useId } from "vue"
import { useI18n } from "vue-i18n"
import { transcriptClock } from "./meeting-citations"

const props = defineProps<{
  people: Person[]
  matches: Record<string, string[]>
  offset: number
  pageSize: number
}>()
// The parent supplies a draft copied from the saved transcript when review begins.
const draft = defineModel<Cue[]>({ required: true })
const { t } = useI18n()
const tr = (key: string) => t(`page.meetingSpace.${key}`)
const id = useId()
const expanded = ref(new Set<string>())
const unlinkedByUser = reactive(new Set<string>())
const accounts = computed(() => new Map(props.people.map(person => [person.id, person])))
const groups = computed(() => {
  const byName = new Map<string, Cue[]>()
  for (const cue of draft.value) {
    if (!cue.speaker)
      continue
    const group = byName.get(cue.speaker)
    if (group)
      group.push(cue)
    else
      byName.set(cue.speaker, [cue])
  }
  return Array.from(byName, ([name, cues]) => {
    const account = cues[0]!.account_id || ""
    const mixed = cues.some(c => (c.account_id || "") !== account)
    const selected = mixed ? "mixed" : account || (cues.some(c => unlinkedByUser.has(c.segment_id)) ? "" : "choose")
    const suggestions = props.matches[name] || []
    return { name, cues, selected, suggestions }
  })
})
const availableMatches = computed(() => groups.value.filter(g => g.selected === "choose" && g.suggestions.length === 1))
function setAccount(cue: Cue, value: string) {
  if (value)
    unlinkedByUser.delete(cue.segment_id)
  else
    unlinkedByUser.add(cue.segment_id)
  cue.account_id = value || null
}
function applyGroup(cues: Cue[], account: string) {
  for (const cue of cues)
    setAccount(cue, account)
}
function selectUnique() {
  for (const group of availableMatches.value)
    applyGroup(group.cues, group.suggestions[0]!)
}
function toggleCue(segment: string) {
  if (expanded.value.has(segment))
    expanded.value.delete(segment)
  else
    expanded.value.add(segment)
}
</script>

<template>
  <div class="transcript-review">
    <section v-if="groups.length" role="group" class="speaker-mapping" :aria-labelledby="`${id}-mapping`">
      <header class="mapping-head">
        <h3 :id="`${id}-mapping`">{{ tr("speakers") }}</h3>
        <n-button v-if="groups.some(g => g.suggestions.length === 1)" size="small" :disabled="!availableMatches.length" @click="selectUnique">
          {{ tr("unique") }}
        </n-button>
      </header>
      <p class="mapping-hint">{{ tr("matchHint") }}</p>
      <div class="mapping-list">
        <label v-for="group in groups" :key="group.name" class="mapping-row">
          <bdi>{{ group.name }}</bdi>
          <select :value="group.selected" @change="applyGroup(group.cues, ($event.target as HTMLSelectElement).value)">
            <option disabled value="choose">{{ tr("choose") }}</option>
            <option v-if="group.selected === 'mixed'" disabled value="mixed">{{ tr("mixedAccounts") }}</option>
            <option value="">{{ tr("unlink") }}</option>
            <option v-if="group.cues[0]?.account_id === group.selected && !accounts.has(group.selected)" :value="group.selected" disabled>
              {{ group.cues[0]?.account_name || group.selected }}
            </option>
            <option v-for="p in people.filter(p => group.suggestions.includes(p.id))" :key="p.id" :value="p.id">
              {{ p.name }} @{{ p.username }} · {{ tr("suggested") }}
            </option>
            <option v-for="p in people.filter(p => !group.suggestions.includes(p.id))" :key="p.id" :value="p.id">
              {{ p.name }} @{{ p.username }}
            </option>
          </select>
        </label>
      </div>
    </section>

    <section :aria-labelledby="`${id}-cues`">
      <h3 :id="`${id}-cues`">{{ tr("reviewCues") }}</h3>
      <ol :start="offset + 1" class="review-list">
        <li v-for="(cue, i) in draft.slice(offset, offset + pageSize)" :key="cue.segment_id" class="review-cue">
          <header class="cue-head">
            <span class="cue-position">{{ cue.start === null ? t("page.meetingSpace.segmentNumber", { n: offset + i + 1 }) : transcriptClock(cue.start, cue.start === cue.end || cue.start % 1000 !== 0) }}</span>
            <div class="cue-byline">
              <strong><bdi>{{ cue.speaker || tr("unknown") }}</bdi></strong>
              <bdi v-if="cue.account_id" class="cue-account">{{ accounts.has(cue.account_id) ? `@${accounts.get(cue.account_id)!.username}` : cue.account_name }}</bdi>
            </div>
            <button type="button" class="cue-adjust" :aria-label="tr('adjustSpeaker')" :title="tr('adjustSpeaker')" :aria-expanded="expanded.has(cue.segment_id)" :aria-controls="`${id}-${cue.segment_id}`" @click="toggleCue(cue.segment_id)">
              <pencil-icon aria-hidden="true" /><span>{{ tr("adjustSpeaker") }}</span>
            </button>
          </header>
          <div v-show="expanded.has(cue.segment_id)" :id="`${id}-${cue.segment_id}`" class="cue-overrides">
            <template v-if="expanded.has(cue.segment_id)">
              <label>{{ tr("speaker") }}<input v-model="cue.speaker" type="text"></label>
              <label>{{ tr("account") }}
                <select :value="cue.account_id || ''" @change="setAccount(cue, ($event.target as HTMLSelectElement).value)">
                  <option value="">{{ tr("unlink") }}</option>
                  <option v-if="cue.account_id && !accounts.has(cue.account_id)" :value="cue.account_id" disabled>{{ cue.account_name || cue.account_id }}</option>
                  <option v-for="p in people" :key="p.id" :value="p.id">{{ p.name }} @{{ p.username }}</option>
                </select>
              </label>
            </template>
          </div>
          <textarea v-model="cue.text" rows="2" :aria-label="tr('words')" />
        </li>
      </ol>
    </section>
  </div>
</template>

<style scoped>
.transcript-review { display: grid; min-width: 0; gap: 1.4rem; }
.transcript-review h3 { margin: 0; color: var(--aira-text-primary); font-size: 1rem; font-weight: 650; line-height: 1.5; }
.speaker-mapping { padding: .875rem 1rem 1rem; border: 1px solid #dce5ee; border-radius: .6rem; background: #f7f9fc; }
.mapping-head, .cue-head, .cue-byline { display: flex; align-items: center; flex-wrap: wrap; gap: .25rem .65rem; }
.mapping-head { justify-content: space-between; }
.mapping-hint { margin: .25rem 0 .8rem; color: var(--aira-text-secondary); font-size: .8125rem; line-height: 1.6; }
.mapping-list { display: grid; gap: .45rem; }
.mapping-row { display: grid; grid-template-columns: minmax(5rem, 9rem) minmax(0, 24rem); align-items: center; gap: .35rem 1rem; font-size: .875rem; }
.mapping-row bdi, .cue-byline { min-width: 0; overflow-wrap: anywhere; }
.review-list { list-style: none; margin: .4rem 0 0; padding: 0; }
.review-cue { padding-block: .75rem; }
.review-cue + .review-cue { border-top: 1px solid #e2e8ef; }
.review-cue:last-child { padding-bottom: 0; }
.cue-head { margin-bottom: .4rem; }
.cue-position { color: #49627c; font: .8125rem/1.5 var(--aira-font-mono); }
.cue-byline { flex: 1 1 auto; gap: .15rem .45rem; font-size: .9375rem; }
.cue-account { color: var(--aira-text-secondary); font-size: .8125rem; }
.cue-adjust { display: inline-flex; align-items: center; gap: .3rem; min-height: 2rem; color: #345d87; font-size: .8125rem; border-radius: .25rem; }
.cue-adjust svg { width: .9rem; height: .9rem; flex: none; }
.cue-adjust:hover, .cue-adjust[aria-expanded="true"] { color: #125bb1; text-decoration: underline; text-underline-offset: .2em; }
.cue-overrides { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.5fr); gap: .65rem 1rem; padding: .8rem; margin-bottom: .5rem; border-radius: .45rem; background: #f3f6f9; }
.cue-overrides label { display: grid; gap: .3rem; color: var(--aira-text-secondary); font-size: .8125rem; }
.transcript-review :is(input, select, textarea) { box-sizing: border-box; width: 100%; min-width: 0; padding: .4rem .6rem; border: 1px solid #afbdce; border-radius: .4rem; color: var(--aira-text-primary); background-color: #fff; font: inherit; line-height: 1.5; }
.transcript-review :is(input, select) { min-height: 2.25rem; }
.review-cue textarea { display: block; resize: vertical; field-sizing: content; min-height: 3.25rem; font-size: .9375rem; line-height: 1.65; }
.transcript-review :is(input, select, textarea, button):focus-visible { outline: 2px solid #2371c4; outline-offset: 2px; }
@media (max-width: 540px) {
  .mapping-row { grid-template-columns: minmax(0, 1fr); gap: .2rem; }
  .mapping-list { gap: .65rem; }
  .cue-overrides { grid-template-columns: minmax(0, 1fr); }
  .cue-byline { flex: 1 1 5rem; }
}
@media (max-width: 380px) {
  .cue-adjust { width: 44px; justify-content: center; }
  .cue-adjust span { display: none; }
}
@media (pointer: coarse) {
  .cue-adjust, .mapping-head .n-button, .transcript-review :is(input, select) { min-height: 44px; }
}
</style>
