<script setup lang="ts">
import type { ProjectPerson } from "@/service/api/project-people"
import type { ScheduleChange, ScheduleRow } from "@/utils/workSchedule"
import PersonAvatar from "@/components/common/person-avatar.vue"
import { templateError } from "@/service/api/document-templates"
import { documentRequest } from "@/service/api/research-documents"
import { useAuthStore } from "@/store/modules/auth"
import { localDay, scheduleImpact, shiftDay } from "@/utils/workSchedule"
import DependencyStatus from "@/views/project-work/dependency-status.vue"
import Gantt from "frappe-gantt"
import { defineAsyncComponent } from "vue"
import { useI18n } from "vue-i18n"
import ActionStatus from "./action-status.vue"
import { type DateFilter, filterSchedule } from "./work-filters"

const props = defineProps<{
  projectId: string
  team: boolean
  graph: boolean
  canWrite: boolean
  members: { id: string, name: string, avatar_url?: string | null }[]
  people: ProjectPerson[]
  q: string
  mine: boolean
  person: string | null
  state: string
  dates: DateFilter
  refreshKey: number
}>()
const emit = defineEmits<{ open: [id: string], saved: [] }>()
const DependencyGraph = defineAsyncComponent(() => import("./dependency-graph.vue"))
const route = useRoute()
function rowTitle(row: ScheduleRow) {
  return row.work_number ? `#${row.work_number} ${row.title}` : row.title
}

const { t, locale } = useI18n()
const auth = useAuthStore()
const rows = ref<ScheduleRow[]>([])
const error = ref("")
const busy = ref(false)
const chart = ref<HTMLElement>()
const calendarWindow = ref<[Date, Date]>()
// Frappe's native mouse handler installs a document-wide listener without a disposer.
// This view owns pointer, keyboard and confirmation handling on the chart element.
class ProjectGantt extends Gantt {
  override bind_bar_events() {}
  override setup_gantt_dates(refresh: boolean) {
    super.setup_gantt_dates(refresh)
    if (!calendarWindow.value)
      return
    const [first, last] = calendarWindow.value
    if (this.gantt_start > first)
      this.gantt_start = first
    if (this.gantt_end < last)
      this.gantt_end = last
  }
}
let gantt: Gantt | undefined
const mode = ref("Week")
const anchor = ref(localDay(new Date()))
const edit = ref<ScheduleChange>()
const preview = ref<ScheduleChange[]>()
const cascade = ref(false)
const selected = ref<string | null>(null)
const selectedRow = computed(() => rows.value.find(i => i.id === selected.value))
const byId = computed(() => new Map(rows.value.map(r => [r.id, r])))
const router = useRouter()
function reference(id: string) {
  const row = byId.value.get(id)
  return row && { ...row, href: router.resolve({ name: "project-work", params: route.params, query: { ...route.query, item: id } }).fullPath }
}
const parents = computed(() => edit.value?.dependencies.map(id => reference(id) ?? null))
const children = computed(() => rows.value.filter(r => selected.value && r.dependency_ids.includes(selected.value)).map(r => reference(r.id)!))
const endpoint = computed(() => `/project-work/projects/${props.projectId}/schedule`)
const loading = ref(true)
let epoch = 0
async function load() {
  const ticket = ++epoch
  loading.value = true
  try {
    const result = await documentRequest<{ items: ScheduleRow[] }>({ url: endpoint.value })
    if (ticket === epoch) {
      rows.value = result.items
      error.value = ""
    }
  }
  catch (e) {
    if (ticket === epoch)
      error.value = templateError(e, t("page.projectWork.failed"))
  }
  finally {
    if (ticket === epoch)
      loading.value = false
  }
}
watch(() => [props.projectId, props.refreshKey], load, { immediate: true })
const visible = computed(() =>
  filterSchedule(rows.value, props.dates).filter((r) => {
    const person = props.person?.split(":")
    const uid = String(auth.userInfo.id)
    return (
      (!props.q || (/^[\w-]*#\d+$/.test(props.q) ? [`#${r.work_number}`, `${route.params.projectUid}#${r.work_number}`].includes(props.q) : r.title.toLowerCase().includes(props.q.toLowerCase())))
      && (!props.mine || r.assignee_user_id === uid || props.people.some(p => p.user_id === uid && p.id === r.assignee_person_id))
      && (!person || (person[0] === "user"
        ? r.assignee_user_id === person[1] || props.people.some(p => p.user_id === person[1] && p.id === r.assignee_person_id)
        : r.assignee_person_id === person[1]))
        && (props.state === "all"
          || (props.state === "active" ? !["done", "cancelled"].includes(r.state) : props.state === r.state))
    )
  }),
)
const unplanned = computed(() => visible.value.filter(r => !r.planned_start || !r.planned_end))
const graphItems = computed(() => {
  const names = new Map(props.members.map(m => [m.id, m.name]))
  for (const person of props.people) {
    const name = person.display_name || person.name
    names.set(person.id, name)
    if (person.user_id)
      names.set(person.user_id, name)
  }
  return rows.value.map((row) => {
    const owner = row.assignee_person_id || row.assignee_user_id
    return {
      id: row.id,
      title: row.title,
      work_number: row.work_number,
      state: row.state,
      due: row.planned_end,
      owner: owner ? names.get(owner) || t("page.projectWork.formerMember") : t("page.projectWork.unassigned"),
      parents: row.dependency_ids,
    }
  })
})
const tasks = computed(() => {
  const dated = visible.value.filter(r => r.planned_start && r.planned_end)
  const ids = new Set(dated.map(r => r.id))
  return dated.map(r => ({
    id: r.id,
    name: rowTitle(r)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll("\"", "&quot;")
      .replaceAll("'", "&#39;"),
    start: r.planned_start!,
    end: r.planned_end!,
    progress: 0,
    dependencies: r.dependency_ids.filter(p => ids.has(p)),
  }))
})
function selectItem(id: string | null) {
  const row = id && byId.value.get(id)
  selected.value = id
  preview.value = undefined
  edit.value = row
    ? {
        id: row.id,
        start: row.planned_start,
        end: row.planned_end,
        dependencies: [...row.dependency_ids],
        revision: row.revision,
      }
    : undefined
}
function render() {
  if (!chart.value || !tasks.value.length || props.team) {
    gantt = undefined
    return
  }
  const copy = tasks.value.map(r => ({ ...r, dependencies: [...r.dependencies] }))
  if (gantt) {
    gantt.refresh(copy)
    markLinks()
    return
  }
  gantt = new ProjectGantt(chart.value, copy, {
    view_mode: mode.value,
    view_modes: ["Day", "Week", "Month"],
    language: locale.value.startsWith("zh") ? "zh" : "en",
    readonly_dates: true,
    readonly_progress: true,
    move_dependencies: false,
    infinite_padding: false,
    today_button: false,
    view_mode_select: false,
    popup: () => false,
    on_click: () => {},
    on_date_change: () => {},
  })
  markLinks()
}
function markLinks() {
  if (!props.canWrite || !chart.value)
    return
  for (const group of chart.value.querySelectorAll<SVGGElement>(".bar-wrapper")) {
    const bar = group.querySelector<SVGRectElement>(".bar")
    if (!bar || group.querySelector(".work-link-dot"))
      continue
    const dot = document.createElementNS("http://www.w3.org/2000/svg", "circle")
    dot.setAttribute("cx", String(bar.x.baseVal.value + bar.width.baseVal.value + 6))
    dot.setAttribute("cy", String(bar.y.baseVal.value + bar.height.baseVal.value / 2))
    dot.setAttribute("r", "4")
    dot.setAttribute("fill", "#2563eb")
    dot.classList.add("work-link-dot")
    const title = document.createElementNS("http://www.w3.org/2000/svg", "title")
    title.textContent = t("page.workPlanning.linkSuccessor")
    dot.append(title)
    group.append(dot)
  }
}
let gesture:
  | {
    id: string
    x: number
    pixelsPerDay: number
    side: "move" | "left" | "right"
    element: SVGGraphicsElement
    offset: number
  }
  | undefined
const linkFrom = ref<string | null>(null)
function cancelGesture() {
  if (gesture)
    gesture.element.style.transform = ""
  gesture = undefined
}
function pointerDown(event: PointerEvent) {
  if (event.button !== 0 || !(event.target instanceof Element))
    return
  // SVG grid layers can receive the hit while a visible bar is under the pointer.
  const underPointer = (node: Element) => {
    const r = node.getBoundingClientRect()
    return (
      event.clientX >= r.left
      && event.clientX <= r.right
      && event.clientY >= r.top
      && event.clientY <= r.bottom
    )
  }
  const dot
    = event.target.closest(".work-link-dot")
    || Array.from(chart.value?.querySelectorAll(".work-link-dot") || []).find(underPointer)
  const target = dot || event.target
  const element
    = target.closest<SVGGraphicsElement>(".bar-wrapper")
    || Array.from(chart.value?.querySelectorAll<SVGGraphicsElement>(".bar-wrapper") || []).find((group) => {
      const bar = group.querySelector("rect.bar")
      return bar && underPointer(bar)
    })
  const id = element?.dataset.id
  if (!id || !element)
    return
  event.preventDefault()
  event.stopPropagation()
  if (dot && !linkFrom.value && props.canWrite) {
    selectItem(id)
    linkFrom.value = id
    return
  }
  if (linkFrom.value) {
    const source = linkFrom.value
    linkFrom.value = null
    selectItem(id)
    if (edit.value && id !== source && !edit.value.dependencies.includes(source)) {
      edit.value.dependencies.push(source)
      showPreview()
    }
    return
  }
  selectItem(id)
  const row = byId.value.get(id)
  const rect = element.querySelector("rect.bar")?.getBoundingClientRect()
  if (!props.canWrite || !row?.planned_start || !row.planned_end || !rect?.width)
    return
  const days = (Date.parse(row.planned_end) - Date.parse(row.planned_start)) / 86400000 + 1
  const edge = Math.min(9, rect.width / 4)
  const side
    = event.clientX - rect.left < edge ? "left" : rect.right - event.clientX < edge ? "right" : "move"
  gesture = { id, x: event.clientX, pixelsPerDay: rect.width / days, side, element, offset: 0 }
  chart.value?.setPointerCapture(event.pointerId)
}
function pointerMove(event: PointerEvent) {
  if (!gesture)
    return
  gesture.offset = Math.round((event.clientX - gesture.x) / gesture.pixelsPerDay)
  if (gesture.side === "move")
    gesture.element.style.transform = `translateX(${gesture.offset * gesture.pixelsPerDay}px)`
}
function pointerEnd(event: PointerEvent) {
  if (!gesture)
    return
  pointerMove(event)
  const { id, offset, side } = gesture
  cancelGesture()
  if (!offset || !edit.value || selected.value !== id)
    return
  if (side !== "right" && edit.value.start)
    edit.value.start = shiftDay(edit.value.start, offset)
  if (side !== "left" && edit.value.end)
    edit.value.end = shiftDay(edit.value.end, offset)
  showPreview()
}
function escape(event: KeyboardEvent) {
  if (event.key !== "Escape" || busy.value)
    return
  cancelGesture()
  linkFrom.value = null
  if (preview.value)
    selectItem(selected.value)
}
onMounted(() => window.addEventListener("keydown", escape))
onBeforeUnmount(() => window.removeEventListener("keydown", escape))

watch([chart, tasks, () => props.team], render, { flush: "post" })
watch(mode, (m) => {
  gantt?.change_view_mode(m)
  markLinks()
})
watch(
  () => props.canWrite,
  () => render(),
)
function navigate(offset: number) {
  anchor.value = offset ? shiftDay(anchor.value, offset) : localDay(new Date())
  calendarWindow.value = [
    new Date(`${shiftDay(anchor.value, -7)}T00:00:00`),
    new Date(`${shiftDay(anchor.value, 28)}T00:00:00`),
  ]
  gantt?.change_view_mode(mode.value)
  markLinks()
  gantt?.set_scroll_position(anchor.value)
}
function showPreview() {
  if (!edit.value)
    return
  try {
    preview.value = scheduleImpact(rows.value, {
      ...edit.value,
      start: edit.value.start || null,
      end: edit.value.end || null,
      dependencies: [...edit.value.dependencies],
    })
    error.value = ""
    cascade.value = false
  }
  catch {
    error.value = t("page.workPlanning.invalid")
    preview.value = undefined
  }
}
let lastRequest: { body: string, id: string } | undefined
async function apply() {
  if (!preview.value || busy.value)
    return
  const changes = cascade.value ? preview.value : preview.value.slice(0, 1)
  const body = JSON.stringify(changes)
  if (lastRequest?.body !== body)
    lastRequest = { body, id: crypto.randomUUID() }
  busy.value = true
  try {
    await documentRequest({
      url: endpoint.value,
      method: "PATCH",
      data: { request_id: lastRequest.id, changes },
    })
    selectItem(null)
    await load()
    emit("saved")
  }
  catch (e) {
    const msg = templateError(e, t("page.projectWork.failed"))
    await load()
    selectItem(selected.value)
    error.value = msg
  }
  finally {
    busy.value = false
  }
}
const personSearch = ref("")
const groups = computed(() => {
  const buckets = new Map<
    string,
    { key: string, name: string, search: string, owned: ScheduleRow[], participating: ScheduleRow[] }
  >()
  function bucket(key: string) {
    const person = props.people.find(p => p.id === key || p.user_id === key)
    const member = props.members.find(m => m.id === key)
    const canonical = person?.user_id || key
    if (!buckets.has(canonical)) {
      const name
        = person?.display_name
        || person?.name
        || member?.name
        || t(key ? "page.projectWork.formerMember" : "page.workPlanning.noOwner")
      buckets.set(canonical, {
        key: canonical,
        name,
        search: [name, person?.organization, member?.name].join(" ").toLowerCase(),
        owned: [],
        participating: [],
      })
    }
    return buckets.get(canonical)!
  }
  for (const row of visible.value) {
    const owner = bucket(row.assignee_person_id || row.assignee_user_id || "")
    owner.owned.push(row)
    for (const key of [...row.collaborator_ids, ...row.collaborator_person_ids]) {
      const group = bucket(key)
      if (group !== owner && !group.participating.includes(row))
        group.participating.push(row)
    }
  }
  return [...buckets.values()].filter(g => g.search.includes(personSearch.value.trim().toLowerCase()))
})
</script>

<template>
  <section class="min-w-0 border border-gray-200 rounded-xl p-3 space-y-3 sm:p-4" data-testid="work-plan">
    <n-alert v-if="error" type="error">
      {{ error }} <n-button text @click="load">
        {{ t("page.projectWork.reload") }}
      </n-button>
    </n-alert>
    <n-skeleton v-else-if="loading && !rows.length" text :repeat="3" />
    <n-empty v-else-if="!visible.length" class="py-8" :description="t(rows.length ? 'page.projectWork.noMatches' : 'page.projectWork.empty')" />
    <dependency-graph v-else-if="graph" :items="graphItems" :matches="visible.map(row => row.id)" @open="emit('open', $event)" />
    <template v-else-if="team">
      <p class="m-0 text-sm text-gray-500">{{ t("page.workPlanning.teamHelp") }}</p>
      <n-input
        v-model:value="personSearch"
        clearable
        :placeholder="t('page.projectWork.findPerson')"
        :aria-label="t('page.projectWork.findPerson')"
      />
      <n-empty v-if="!groups.length" class="py-6" :description="t('page.projectWork.noMatches')" />
      <div v-else class="grid gap-3 sm:grid-cols-2">
        <section v-for="group in groups" :key="group.key" class="min-w-0 border border-gray-200 rounded-lg p-3">
          <h3 class="mb-3 mt-0 flex items-center justify-between gap-2 text-base font-semibold">
            <person-avatar :name="group.name" :src="members.find(m => m.id === group.key)?.avatar_url" :unassigned="!group.key" />
            <span class="flex-1 break-words">{{ group.name }}</span><span class="text-sm text-gray-500">{{ group.owned.length + group.participating.length }}</span>
          </h3>
          <div v-for="kind in ['owned', 'participating'] as const" :key="kind">
            <details v-if="group[kind].length" open>
              <summary class="my-2 cursor-pointer text-sm text-gray-500" :class="{ hidden: !group.key }">
                {{
                  t(kind === "owned" ? "page.workPlanning.responsible" : "page.workPlanning.participating")
                }}
                ({{ group[kind].length }})
              </summary>
              <button
                v-for="row in group[kind]"
                :key="row.id"
                class="schedule-row"
                @click="emit('open', row.id)"
              >
                <span>{{ rowTitle(row) }}</span>
                <action-status :state="row.state" />
              </button>
            </details>
          </div>
        </section>
      </div>
    </template>
    <template v-else>
      <p class="m-0 text-sm text-gray-500">{{ t(tasks.length ? "page.workPlanning.planHelp" : "page.projectWork.noPlan") }}</p>
      <div v-if="tasks.length" class="flex flex-wrap items-center justify-between gap-2">
        <n-button-group>
          <n-button
            v-for="m in ['Day', 'Week', 'Month']"
            :key="m"
            :type="m === mode ? 'primary' : 'default'"
            @click="mode = m"
          >
            {{ t(`page.workPlanning.${m.toLowerCase()}`) }}
          </n-button>
        </n-button-group>
        <div class="flex flex-wrap gap-2">
          <n-button @click="navigate(-28)">
            ← {{ t("page.workPlanning.previous") }}
          </n-button><n-button @click="navigate(0)">
            {{ t("page.workPlanning.today") }}
          </n-button><n-button @click="navigate(28)">
            {{ t("page.workPlanning.following") }} →
          </n-button>
        </div>
      </div>
      <p v-if="linkFrom" role="status">
        {{ t("page.workPlanning.chooseSuccessor") }}
        <n-button text @click="linkFrom = null">
          {{ t("common.cancel") }}
        </n-button>
      </p>
      <details v-if="tasks.length" open>
        <summary class="mb-2 cursor-pointer">
          {{ t('page.workPlanning.schedule') }} · {{ t('page.projectWork.count', { count: tasks.length }) }}
        </summary>
        <div
          ref="chart"
          class="min-w-0 overflow-auto"
          @pointerdown.capture="pointerDown"
          @pointermove="pointerMove"
          @pointerup="pointerEnd"
          @pointercancel="cancelGesture"
        />
      </details>
      <details v-if="unplanned.length" open>
        <summary class="mb-1 cursor-pointer font-medium">
          {{ t("page.projectWork.unplanned", { count: unplanned.length }) }}
        </summary>
        <div class="max-h-60 overflow-auto">
          <button v-for="row in unplanned" :key="row.id" class="schedule-row" :aria-pressed="selected === row.id" @click="selectItem(row.id)">
            <span>{{ rowTitle(row) }}</span>
            <action-status :state="row.state" />
          </button>
        </div>
      </details>
      <label class="block">
        <span class="mb-2 block">{{ t("page.workPlanning.details") }}</span>
        <n-select
          :value="selected"
          clearable
          filterable
          :options="visible.map(r => ({ label: rowTitle(r), value: r.id }))"
          @update:value="selectItem"
        /></label>
      <div v-if="edit && selectedRow" class="border border-blue-200 rounded p-3 space-y-3">
        <strong>{{ rowTitle(selectedRow) }}</strong>
        <n-button text type="primary" @click="emit('open', selectedRow.id)">
          {{ t("page.workPlanning.open") }} →
        </n-button>
        <n-button v-if="canWrite && !preview" size="small" @click="linkFrom = selectedRow.id">
          {{
            t("page.workPlanning.linkSuccessor")
          }}
        </n-button>
        <dependency-status detail :items="parents" />
        <dependency-status detail reverse :items="children" />
        <fieldset :disabled="!canWrite || busy || !!preview" class="flex flex-wrap gap-4">
          <label>{{ t("page.projectWork.start") }} <input v-model="edit.start" type="date"></label><label>{{ t("page.projectWork.end") }} <input v-model="edit.end" type="date"></label>
          <label class="w-full">{{ t("page.projectWork.dependencies")
          }}<n-select
            v-model:value="edit.dependencies"
            multiple
            filterable
            :disabled="!canWrite || busy || !!preview"
            :options="
              rows.filter(r => r.id !== selected).map(r => ({ label: rowTitle(r), value: r.id }))
            "
          /></label>
        </fieldset>
        <n-button v-if="canWrite && !preview" @click="showPreview">
          {{
            t("page.workPlanning.preview")
          }}
        </n-button>
        <div v-if="preview" role="status">
          <ul>
            <li v-for="p in preview" :key="p.id">
              {{ byId.get(p.id)?.title }} · {{ byId.get(p.id)?.planned_start || "—" }} /
              {{ byId.get(p.id)?.planned_end || "—" }} →
              <strong>{{ p.start || "—" }} / {{ p.end || "—" }}</strong>
            </li>
          </ul>
          <label v-if="preview.length > 1"><input v-model="cascade" type="checkbox"> {{ t("page.workPlanning.cascade") }}</label>
          <div class="mt-2 flex gap-2">
            <n-button type="primary" :loading="busy" @click="apply">
              {{
                t("page.workPlanning.applyPlan")
              }}
            </n-button><n-button :disabled="busy" @click="selectItem(selected)">
              {{ t("common.cancel") }}
            </n-button>
          </div>
        </div>
      </div>
    </template>
  </section>
</template>

<style scoped>
.schedule-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
  padding: 10px 6px;
  border-top: 1px solid #eef2f7;
  overflow-wrap: anywhere;
  text-align: left;
}
.schedule-row .action-status { flex: none; }
.schedule-row:hover, .schedule-row[aria-pressed="true"] { background: #f3f8ff; color: #125ace; }
</style>

<style>
@import "../../../node_modules/frappe-gantt/dist/frappe-gantt.css";
[data-testid="work-plan"] .gantt-container {
  --g-bar-color: #cfe3ff;
  --g-bar-border: #397bd3;
  --g-arrow-color: #527697;
}
.gantt-container .work-link-dot {
  cursor: crosshair;
}
.gantt-container .bar-wrapper {
  touch-action: none;
  cursor: grab;
}
</style>
