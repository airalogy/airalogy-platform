<script setup lang="ts">
import type { DependencyItem } from "./dependency-graph"
import { useElementSize } from "@vueuse/core"
import ArrowIcon from "~icons/tabler/arrow-up-right"
import LeftIcon from "~icons/tabler/chevron-left"
import RightIcon from "~icons/tabler/chevron-right"
import BranchIcon from "~icons/tabler/git-branch"
import LockIcon from "~icons/tabler/lock"
import { useId } from "vue"
import { useI18n } from "vue-i18n"
import ActionStatus from "./action-status.vue"
import { branch, indexDependencies, orderedItems, reachable, waitingFor } from "./dependency-graph"
import { dependencyLayout } from "./dependency-layout"

const props = defineProps<{ items: DependencyItem[], matches: string[], meeting?: boolean }>()
defineEmits<{ open: [id: string], follow: [id: string] }>()
const { t } = useI18n()
const tr = (key: string, args: Record<string, string | number> = {}) => t(`page.projectWork.${key}`, args)
const marker = useId()
const viewport = ref<HTMLElement>()
const { width } = useElementSize(viewport)
const index = computed(() => indexDependencies(props.items))
const matches = computed(() => new Set(props.matches))
const scope = computed(() => branch(index.value, props.matches))
const selected = ref<string | null>(null)
const focus = ref(false)
const current = computed(() => selected.value && (focus.value || scope.value.has(selected.value)) ? index.value.byId.get(selected.value) : undefined)
watch(() => props.matches, (ids, previous) => {
  if (selected.value && !scope.value.has(selected.value) && (previous.length !== ids.length || ids.some((id, i) => previous[i] !== id)))
    choose(null)
})
watch(current, (item) => {
  if (!item) {
    selected.value = null
    focus.value = false
  }
})
const upstream = computed(() => reachable(index.value.before, current.value ? [current.value.id] : []))
const downstream = computed(() => reachable(index.value.after, current.value ? [current.value.id] : []))
const visible = computed(() => current.value && focus.value
  ? branch(index.value, [current.value.id])
  : scope.value)
const rows = computed(() => orderedItems(index.value, visible.value))
const linked = computed(() => rows.value.filter(item => item.parents.length || index.value.after.has(item.id)))
const standalone = computed(() => rows.value.filter(item => !item.parents.length && !index.value.after.has(item.id)))
const contextCount = computed(() => rows.value.filter(item => !matches.value.has(item.id)).length)
const layout = computed(() => dependencyLayout(linked.value, Math.max(1, Math.floor(width.value) - 16)))
function pan(direction: number) {
  const el = viewport.value?.querySelector(".pan")
  el?.scrollBy({ left: direction * Math.round(el.clientWidth * 0.65) })
}
const options = computed(() => props.items.filter(item => scope.value.has(item.id) || visible.value.has(item.id)).map(item => ({
  value: item.id,
  label: item.work_number ? `#${item.work_number} ${item.title}` : item.title,
})))
function place(id: string) {
  const rect = layout.value.positions.get(id)
  if (rect)
    return { width: `${rect.width}px`, height: `${rect.height}px`, left: `${rect.x}px`, top: `${rect.y}px` }
}
function edgeTone(from: string, to: string) {
  if (downstream.value.has(from))
    return "impact"
  if (upstream.value.has(to))
    return "prior"
  return index.value.byId.get(from)?.state === "done" ? "ready" : "normal"
}
function status(item: DependencyItem) {
  if (item.external)
    return tr("graphExternal")
  if (item.parents.length) {
    const pending = waitingFor(index.value, item)
    if (!pending.length)
      return tr("graphReady")
    const parent = pending[0] && index.value.byId.get(pending[0])
    if (!parent)
      return tr("dependsMissing")
    if (pending.length === 1 && parent.work_number)
      return tr("graphWaiting", { item: `#${parent.work_number}` })
    return tr("dependsWaiting", { count: pending.length })
  }
  const count = index.value.after.get(item.id)?.length
  return count ? tr("graphDirect", { count }) : ""
}
function choose(id: string | null, locate = false) {
  if (!id || (!index.value.before.has(id) && !index.value.after.has(id)))
    focus.value = false
  selected.value = id
  if (locate && id) {
    void nextTick(() => {
      const node = Array.from(viewport.value?.querySelectorAll<HTMLElement>("[data-node]") ?? []).find(el => el.dataset.node === id)
      node?.scrollIntoView({ block: "nearest", inline: "center" })
    })
  }
}
function toggleFocus() {
  focus.value = !focus.value
  choose(selected.value, true)
}
</script>

<template>
  <div class="relations" data-testid="dependency-graph">
    <div class="graph-tools">
      <div class="caption">
        <branch-icon aria-hidden="true" />
        {{ linked.length ? tr("graphSummary", { count: linked.length }) : tr("graphNoLinks") }}
        <span v-if="linked.length && standalone.length">· {{ tr("graphIsolated") }} {{ standalone.length }}</span>
      </div>
      <slot />
      <n-select
        v-if="!meeting || width > 520 || options.length > 6"
        :value="current?.id ?? null" class="locator" size="small" filterable clearable
        :options="options" :placeholder="tr('graphLocate')" :aria-label="tr('graphLocate')"
        @update:value="choose($event, true)"
      />
    </div>
    <div v-if="current" class="selection" aria-live="polite">
      <div class="selection-info">
        <strong><span v-if="current.work_number" class="mr-1.5">#{{ current.work_number }}</span>{{ current.title }}</strong>
        <div class="counts">
          <span>{{ tr("graphUpstream", { count: upstream.size - 1 }) }}</span>
          <span>{{ tr("graphImpact", { count: downstream.size - 1 }) }}</span>
          <span v-if="upstream.size - 1 > (index.before.get(current.id)?.length || 0) || downstream.size - 1 > (index.after.get(current.id)?.length || 0)">{{ tr("graphIndirect") }}</span>
        </div>
        <span v-if="waitingFor(index, current).length && !['done', 'cancelled'].includes(current.state)" class="hint">{{ tr("dependsHint") }}</span>
      </div>
      <div class="selection-actions">
        <n-button v-if="upstream.size + downstream.size > 2" data-testid="graph-focus" size="small" :aria-pressed="focus" @click="toggleFocus">
          {{ tr(focus ? "graphReset" : "graphBranch") }}
        </n-button>
        <n-button v-if="meeting && !current.external" size="small" @click="$emit('follow', current.id)">
          {{ t("page.actions.follow") }}
        </n-button>
        <n-button size="small" type="primary" secondary data-testid="graph-open" @click="$emit('open', current.id)">
          {{ tr("graphOpen") }} <arrow-icon class="ml-1" aria-hidden="true" />
        </n-button>
      </div>
    </div>
    <div v-else-if="linked.length" class="hint">{{ tr("graphDirection") }}</div>
    <div v-if="contextCount" class="hint">{{ tr("graphContext", { count: contextCount }) }}</div>
    <div v-if="layout.width > width - 15 && !layout.vertical" class="pan-tools">
      <n-button size="small" quaternary :aria-label="tr('graphLeft')" @click="pan(-1)"><left-icon /></n-button>
      <n-button size="small" quaternary :aria-label="tr('graphRight')" @click="pan(1)"><right-icon /></n-button>
    </div>
    <div ref="viewport" class="graph-body" :data-direction="layout.vertical ? 'vertical' : 'horizontal'">
      <div v-for="(group, i) in [linked, standalone]" :key="i">
        <h4 v-if="i && group.length && linked.length">{{ tr("graphIsolated") }}</h4>
        <div v-if="group.length" :class="i ? 'independent' : 'pan'">
          <div :class="i ? 'cards' : 'canvas'" :style="i ? undefined : { width: `${layout.width}px`, height: `${layout.height}px` }">
            <svg v-if="!i" aria-hidden="true" :width="layout.width" :height="layout.height" class="connections">
              <defs>
                <marker v-for="tone in ['impact', 'prior', 'normal', 'ready']" :id="marker + tone" :key="tone" :class="tone" markerWidth="7" markerHeight="8" refX="7" refY="4" markerUnits="userSpaceOnUse" orient="auto">
                  <path d="M0 0L7 4L0 8Z" />
                </marker>
              </defs>
              <path
                v-for="edge in layout.edges" :key="edge.from + edge.to" :d="edge.path"
                :class="edgeTone(edge.from, edge.to)" :marker-end="`url(#${marker}${edgeTone(edge.from, edge.to)})`"
              />
            </svg>
            <button
              v-for="item in group" :key="item.id" type="button" class="node" :data-node="item.id"
              :style="i ? undefined : place(item.id)" :aria-pressed="current?.id === item.id"
              :class="{ impact: downstream.has(item.id), prior: upstream.has(item.id), related: !matches.has(item.id) }"
              @click="choose(current?.id === item.id ? null : item.id)"
            >
              <span class="node-top">
                <lock-icon v-if="item.restricted" :aria-label="tr('graphRestricted')" />
                <span v-if="item.work_number" class="number">#{{ item.work_number }}</span>
                <span v-if="!matches.has(item.id) && !item.external" class="related-label">{{ tr("graphRelated") }}</span>
                <span v-if="!i && item.due" class="due">{{ item.due }}</span>
                <action-status :state="item.state" />
              </span>
              <strong :title="item.title">{{ item.title }}</strong>
              <span class="node-foot">
                <span :title="item.owner">{{ item.owner }}</span>
                <span v-if="!i" :class="{ waiting: waitingFor(index, item).length, fulfilled: item.parents.length && !waitingFor(index, item).length }">{{ status(item) }}</span>
                <span v-else-if="item.due">{{ item.due }}</span>
              </span>
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.relations { min-width:0; container-type:inline-size; --accent:#1767d5; color:var(--aira-text-primary); overflow-wrap:anywhere; }
.graph-tools, .caption, .selection, .counts, .selection-actions, .node-top, .node-foot { display:flex; align-items:center; flex-wrap:wrap; gap:8px; }
.graph-tools, .selection, .node-foot { justify-content:space-between; }
.caption { font-size:14px; font-weight:600; }
.caption svg, .counts span:nth-child(2) { color:var(--accent); }
.caption span, .hint, .number, .node-foot, .counts { color:var(--aira-text-secondary); font-size:13px; font-weight:400; }
.locator { width:min(100%, 240px); }
.hint { display:block; margin-top:5px; }
.selection { margin-top:10px; padding:12px; background:#f3f8ff; border-radius:10px; }
.selection-info { flex:1 1 200px; min-width:0; }
.counts { margin-top:4px; gap:4px 14px; }
.counts span:first-child { color:#75542a; }
.graph-body { margin-top:12px; }
.pan-tools { display:flex; justify-content:flex-end; gap:6px; margin-top:6px; }
.pan { overflow:auto; max-height:min(65vh, 720px); border-radius:12px; background:radial-gradient(#dce5f0 .8px, transparent 1px) 0 0 / 16px 16px #f6f9fd; box-shadow:inset 0 0 0 1px #dee7f3; padding:18px 8px; }
.canvas { position:relative; margin:auto; }
.connections { position:absolute; inset:0; max-width:none; pointer-events:none; }
.connections > path { fill:none; stroke:var(--edge); stroke-width:1.8; stroke-linejoin:round; }
.connections marker { fill:var(--edge); }
.normal { --edge:#8499b6; }
.ready { --edge:#178569; }
.prior { --edge:#bb7a1b; }
.impact { --edge:var(--accent); }
.connections > path:is(.prior,.impact) { stroke-width:2.5; }
.node { display:flex; flex-direction:column; gap:5px; min-width:0; text-align:left; background:white; border-radius:10px; border:1px solid #d3deec; box-shadow:0 2px 5px #223b5c09; padding:10px 12px; color:inherit; font-size:14px; line-height:1.4; }
.canvas .node { position:absolute; }
.node:hover { border-color:var(--accent); }
.node:focus-visible { outline:2px solid var(--accent); outline-offset:3px; }
.node-top, .node-foot { width:100%; min-width:0; flex-wrap:nowrap; }
.node-top .action-status { margin-left:auto; flex:none; }
.number { font-variant-numeric:tabular-nums; }
.due { font-size:12px; color:var(--aira-text-secondary); overflow:hidden; white-space:nowrap; text-overflow:ellipsis; }
.node strong { font-size:15px; font-weight:600; line-height:20px; overflow:hidden; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow-wrap:anywhere; }
.related { border-style:dashed; }
.related-label { font-size:12px; color:#566d8c; }
.node-foot { margin-top:auto; font-size:12px; }
.node-foot span:first-child { text-overflow:ellipsis; white-space:nowrap; overflow:hidden; }
.node-foot span + span { flex:none; }
.waiting { color:#935309; }
.fulfilled { color:#0c7457; }
.node.prior { border-color:#ce9640; background:#fffbf2; }
.node.impact { border-color:#77aaf2; background:#f1f7ff; }
.node[aria-pressed=true] { border-color:var(--accent); background:#fff; box-shadow:0 0 0 1px var(--accent), inset 3px 0 var(--accent); }
h4 { margin:18px 0 8px; font-size:14px; font-weight:600; }
.cards { display:grid; grid-template-columns:repeat(auto-fill, minmax(min(100%,220px),1fr)); gap:10px; }
.cards .node:only-child { grid-column:1/-1; flex-direction:row; align-items:center; gap:12px; flex-wrap:wrap; }
.cards .node:only-child :is(.node-top,.node-foot) { width:auto; margin:0; }
.cards .node:only-child strong { flex:1 1 150px; }
@container (max-width:520px) {
  .locator { width:100%; }
  .node { padding:9px; }
  .selection-actions { gap:6px; }
  .selection-actions :deep(.n-button) { min-height:34px; }
  .cards .node:only-child { flex-direction:column; gap:5px; align-items:stretch; }
  .cards .node:only-child strong { flex:auto; }
  .pan { padding-block:12px; }
}
</style>
