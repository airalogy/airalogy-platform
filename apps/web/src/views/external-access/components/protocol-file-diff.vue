<script setup lang="ts">
import { $t } from "@airalogy/shared/locales"
import { parsePatch } from "diff"

const props = defineProps<{ change: { path: string, status: string, diff: string }, initiallyOpen: boolean }>()
const open = ref(props.initiallyOpen)
const limit = ref(100)
const label = computed(() => props.change.status === "added"
  ? $t("externalResearch.fileAdded")
  : props.change.status === "removed" ? $t("externalResearch.fileRemoved") : $t("externalResearch.fileModified"))

const parsed = computed(() => {
  try {
    const patches = parsePatch(props.change.diff)
    const rows: Array<{ old?: number, next?: number, sign: string, text: string }> = []
    let added = 0
    let removed = 0
    for (const patch of patches) {
      for (const hunk of patch.hunks) {
        rows.push({ sign: "@", text: `@@ -${hunk.oldStart},${hunk.oldLines} +${hunk.newStart},${hunk.newLines} @@` })
        let old = hunk.oldStart
        let next = hunk.newStart
        for (const line of hunk.lines) {
          const sign = line.charAt(0)
          if (sign === "+")
            added++
          if (sign === "-")
            removed++
          rows.push({
            sign,
            old: sign === "-" || sign === " " ? old++ : undefined,
            next: sign === "+" || sign === " " ? next++ : undefined,
            text: line.slice(1),
          })
        }
      }
    }
    return { rows, added, removed }
  }
  catch {
    // Historical packages can contain malformed EOF markers. Keep their entire diff readable.
    return null
  }
})
</script>

<template>
  <details :open="initiallyOpen" class="file-diff" @toggle="open = ($event.currentTarget as HTMLDetailsElement).open">
    <summary>
      <span class="path">{{ change.path }}</span>
      <span class="status">{{ label }}</span>
      <span v-if="open && parsed" class="counts"><span class="plus">+{{ parsed.added }}</span> <span class="minus">−{{ parsed.removed }}</span></span>
    </summary>
    <div v-if="open && parsed?.rows.length" class="lines">
      <div v-for="(row, index) in parsed.rows.slice(0, limit)" :key="index" class="line" :class="{ added: row.sign === '+', removed: row.sign === '-', hunk: row.sign === '@' }">
        <span class="number" aria-hidden="true">{{ row.old }}</span><span class="number" aria-hidden="true">{{ row.next }}</span>
        <span class="sign">{{ row.sign === '@' ? '' : row.sign }}</span><code>{{ row.text }}</code>
      </div>
      <n-button v-if="limit < parsed.rows.length" size="small" class="m-2" @click="limit += 100">
        {{ $t("externalResearch.moreLines") }}
      </n-button>
    </div>
    <details v-if="open && change.diff" :open="!parsed?.rows.length" class="raw">
      <summary>{{ $t("externalResearch.rawDiff") }}</summary>
      <pre>{{ change.diff }}</pre>
    </details>
  </details>
</template>

<style scoped>
.file-diff { min-width: 0; border: 1px solid #8b98a74d; border-radius: 6px; overflow: hidden; }
summary { padding: .45rem .65rem; cursor: pointer; }
.path { font-family: ui-monospace, monospace; overflow-wrap: anywhere; }
.status, .counts { margin-inline-start: .55rem; font-size: .85em; }
.plus, .minus { font-variant-numeric: tabular-nums; font-weight: 600; }
.plus { color: #157442; }
.minus { color: #b43338; }
.lines, pre { margin: 0; font: .8rem/1.65 ui-monospace, monospace; }
.line { display: grid; grid-template-columns: 4ch 4ch 2ch minmax(0, 1fr); padding-inline-end: .45rem; }
.number, .sign { text-align: right; user-select: none; opacity: .72; }
.sign { text-align: center; }
code, pre { white-space: pre-wrap; overflow-wrap: anywhere; tab-size: 4; }
.added { background: #2da44e22; }
.removed { background: #e5534b24; }
.hunk { background: #6595c31a; }
.hunk code { grid-column: 1 / -1; padding-inline-start: .6rem; }
.hunk > span { display: none; }
.raw { border-top: 1px solid #8b98a733; font-size: .85em; }
.raw pre { max-height: 24rem; padding: .5rem; overflow: auto; }
:global(.dark) .plus { color: #7ee2a3; }
:global(.dark) .minus { color: #ff9c9c; }
</style>
