<script setup lang="ts">
import type { RoomAvailability } from "@/service/api/meeting-rooms"
import type { RoomSlot } from "./room-times"
import { getRoomAvailability } from "@/service/api/meeting-rooms"
import { useMediaQuery } from "@vueuse/core"
import { useI18n } from "vue-i18n"
import { dayAt, localDay, occupiedDuring, startOptions } from "./room-times"

const props = defineProps<{ lab: string, meeting?: string, start?: string | null, end: string, roomId?: string }>()
const emit = defineEmits<{ close: [], apply: [slot: RoomSlot] }>()
const RoomTimeline = defineAsyncComponent(() => import("./room-timeline.vue"))
const { t, locale } = useI18n()
const tr = (k: string) => t(`page.booking.${k}`)
const narrow = useMediaQuery("(max-width: 700px)")
const current = ref(Date.now())
const today = computed(() => localDay(new Date(current.value)))
const initial = Math.max(Date.parse(props.start || "") || Date.now(), Date.now())
const day = ref(localDay(new Date(initial)))
const full = ref(new Date(initial).getHours() < 8 || new Date(initial).getHours() >= 20)
const originalMinutes = Math.round((Date.parse(props.end) - Date.parse(props.start || "")) / 60000)
const duration = ref(originalMinutes > 0 && originalMinutes <= 1440 ? originalMinutes : 60)
const durations = [...new Set([30, 60, 90, duration.value])].sort((a, b) => a - b)
const showList = ref(false)
const list = computed(() => narrow.value || showList.value)
const filter = ref(props.roomId || "")
const selected = ref<RoomSlot | null>(null)
const preview = shallowRef<RoomSlot | null>(null)
const previewUnavailable = computed(() => !!preview.value && !!slotWarning(preview.value, current.value))
const rows = shallowRef<RoomAvailability[]>([])
const state = ref<"loading" | "ready" | "error">("loading")
const warning = ref("")
const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone
const first = computed(() => dayAt(day.value, full.value ? 0 : 8))
const last = computed(() => dayAt(day.value, full.value ? 24 : 20))
const filtered = computed(() => rows.value.filter(r => !filter.value || r.id === filter.value))
const activeRoom = computed(() => filtered.value[0])
const slots = computed(() => activeRoom.value ? startOptions(activeRoom.value, first.value, last.value, duration.value, current.value) : [])
const timeFmt = computed(() => new Intl.DateTimeFormat(locale.value, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" }))
const time = (value: number) => timeFmt.value.format(value)
const dateLabel = computed(() => new Intl.DateTimeFormat(locale.value, { weekday: "short", month: "short", day: "numeric" }).format(dayAt(day.value, 12)))
let sequence = 0
let timer: ReturnType<typeof setInterval>
onMounted(() => {
  timer = setInterval(() => {
    current.value = Date.now()
  }, 30000)
})
onBeforeUnmount(() => {
  sequence++
  clearInterval(timer)
})
function reset() {
  selected.value = null
  preview.value = null
  warning.value = ""
}
async function refresh() {
  const id = ++sequence
  reset()
  state.value = "loading"
  rows.value = []
  try {
    const result = await getRoomAvailability(props.lab, new Date(dayAt(day.value, 0)).toISOString(), new Date(dayAt(day.value, 24)).toISOString(), props.meeting)
    if (id !== sequence)
      return
    rows.value = result
    if (!result.some(r => r.id === filter.value))
      filter.value = ""
    state.value = "ready"
  }
  catch {
    if (id === sequence)
      state.value = "error"
  }
}
watch(() => [day.value, props.lab, props.meeting], refresh, { immediate: true })
watch([filter, full, duration, list], reset)
function go(offset: number) {
  const d = new Date(dayAt(day.value, 12))
  d.setDate(d.getDate() + offset)
  day.value = localDay(d)
}
function slotWarning({ room, start, end }: RoomSlot, now: number) {
  if (!(first.value <= start && start < end && end <= last.value))
    return tr("slotUnavailable")
  if (start < now)
    return tr("slotInPast")
  const conflict = occupiedDuring(room, start, end)
  if (!conflict)
    return ""
  const format = (stamp: string) => {
    const date = new Date(stamp)
    return localDay(date) === day.value ? time(+date) : date.toLocaleString(locale.value, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23" })
  }
  return t("page.booking.slotOccupied", { room: room.name, start: format(conflict.start), end: format(conflict.end) })
}
function pick(id: string, start: number, end: number) {
  const room = rows.value.find(r => r.id === id)
  const slot = room ? { room, start, end } : null
  warning.value = slot ? slotWarning(slot, Date.now()) : tr("slotUnavailable")
  selected.value = warning.value ? null : slot
}
function apply() {
  const s = selected.value
  if (!s || preview.value)
    return
  pick(s.room.id, s.start, s.end)
  if (selected.value)
    emit("apply", selected.value)
}
function setDay(value: string) {
  if (/^\d{4}-\d{2}-\d{2}$/u.test(value) && value >= today.value)
    day.value = value
}
</script>

<template>
  <n-modal :show="true" preset="card" :title="tr('availabilityTitle')" class="availability-modal" :mask-closable="true" @update:show="!$event && emit('close')">
    <div class="availability" data-testid="room-availability">
      <p class="intro">
        {{ tr("availabilityIntro") }}
      </p>
      <div class="controls">
        <div class="nav">
          <button type="button" :aria-label="tr('previousDay')" :disabled="day <= today" @click="go(-1)">
            ‹
          </button>
          <input type="date" :aria-label="tr('chooseDay')" :min="today" :value="day" @change="setDay(($event.target as HTMLInputElement).value)">
          <button type="button" :aria-label="tr('nextDay')" @click="go(1)">
            ›
          </button>
          <button type="button" @click="day = today">
            {{ tr("today") }}
          </button>
        </div>
        <label>{{ tr("slotDuration") }}
          <select v-model="duration" :aria-label="tr('slotDuration')"><option v-for="d in durations" :key="d" :value="d">{{ t("page.booking.minutesCount", { n: d }) }}</option></select>
        </label>
      </div>
      <div class="filters">
        <label>{{ tr("roomLabel") }}
          <select :aria-label="tr('roomLabel')" :value="list ? activeRoom?.id : filter" @change="filter = ($event.target as HTMLSelectElement).value">
            <option v-if="!list" value="">{{ tr("allRooms") }}</option>
            <option v-for="r in rows" :key="r.id" :value="r.id">{{ r.name }}{{ r.capacity ? ` · ${t('page.booking.seats', { n: r.capacity })}` : '' }}</option>
          </select>
        </label>
        <label class="check"><input v-model="full" type="checkbox">{{ tr("allDayHours") }}</label>
        <button v-if="!narrow" type="button" class="switch" @click="showList = !showList">
          {{ tr(list ? "viewTimeline" : "viewSlots") }}
        </button>
      </div>
      <div v-if="state === 'loading'" class="status" role="status">
        {{ tr("loadingSlots") }}
      </div>
      <div v-else-if="state === 'error'" class="status" role="alert">
        {{ tr("availabilityFailed") }} <button type="button" @click="refresh">
          {{ tr("refresh") }}
        </button>
      </div>
      <div v-else-if="!rows.length" class="status">
        {{ tr("noRegisteredRooms") }}
      </div>
      <template v-else>
        <div class="caption">
          <strong>{{ dateLabel }}</strong><span>{{ timezone }}</span>
        </div>
        <template v-if="list && activeRoom">
          <p class="hint">
            {{ tr("startHint") }}
          </p>
          <div v-if="slots.length" class="slots">
            <button v-for="s in slots" :key="s" type="button" :aria-pressed="selected?.start === s" @click="pick(activeRoom.id, s, s + duration * 60000)">
              {{ time(s) }}
            </button>
          </div>
          <div v-else class="status">
            {{ tr("noSlots") }}
          </div>
        </template>
        <template v-else>
          <p class="hint">
            {{ tr("timelineHint") }}
          </p>
          <room-timeline :rooms="filtered" :day="day" :full="full" :duration="duration" :selected="selected" :preview-unavailable="previewUnavailable" @preview="preview = $event" @pick="pick" />
        </template>
      </template>
      <footer>
        <div aria-live="polite">
          <div v-if="preview" class="drag-summary" :class="{ unavailable: previewUnavailable }">
            <span class="drag-status">{{ tr(previewUnavailable ? "previewUnavailable" : "previewSelecting") }}</span>
            <strong class="drag-room" :title="preview.room.name">{{ preview.room.name }}</strong>
            <strong class="interval">{{ time(preview.start) }}–{{ time(preview.end) }}</strong>
            <span>{{ t("page.booking.minutesCount", { n: (preview.end - preview.start) / 60000 }) }}</span>
          </div>
          <template v-else-if="selected">
            <strong>{{ selected.room.name }}</strong> <strong class="interval">{{ time(selected.start) }}–{{ time(selected.end) }}</strong>
          </template><span v-else :class="{ warning }">{{ warning || tr("chooseSlot") }}</span>
        </div>
        <button type="button" class="apply" :disabled="!!preview || !selected" @click="apply">
          {{ tr("useSlot") }}
        </button>
      </footer>
    </div>
  </n-modal>
</template>

<style>
.availability-modal.n-card{width:min(960px,calc(100vw - 32px));max-height:calc(100dvh - 32px);border-radius:14px}
.availability-modal>.n-card__content{overflow-y:auto;overscroll-behavior:contain}
@media(max-width:700px){.availability-modal.n-card{width:calc(100vw - 16px);max-height:calc(100dvh - 16px)}.availability-modal>.n-card-header{padding:16px}.availability-modal>.n-card__content{padding:0 16px 12px}}
</style>

<style scoped>
.availability{display:grid;grid-template-columns:minmax(0,1fr);gap:.85rem;min-width:0;color:#243952}.intro,.hint,.caption{margin:0}.intro,.hint,.caption span{color:#52657b;font-size:.87rem}.controls,.filters,.nav,.caption,footer{display:flex;align-items:center;flex-wrap:wrap;gap:.55rem}.controls,.filters{justify-content:space-between}.controls label,.filters label{display:flex;align-items:center;gap:.45rem}.filters{padding-bottom:.8rem;border-bottom:1px solid #dce4ed}.nav{flex-wrap:nowrap;gap:.25rem}.nav button{min-width:34px}.nav button:first-child,.nav button:nth-child(3){font-size:1.25rem}.availability button,.availability select,.availability input[type=date]{min-height:36px;padding:.3rem .6rem;background:white;border:1px solid #b8c8da;border-radius:7px;color:#28425e;font:inherit}.availability select{max-width:100%;min-width:0}.filters label:first-child{min-width:0;max-width:100%;white-space:nowrap}.filters select{width:clamp(10rem,28vw,18rem)}.availability button{cursor:pointer}.availability button:disabled{cursor:default;opacity:.5}.availability :is(button,select,input):focus-visible{outline:2px solid #245faa;outline-offset:2px}.availability button:hover:not(:disabled){border-color:#3073c6;background:#f1f7ff}.availability .switch{margin-left:auto}.check{font-size:.86rem}.caption{justify-content:space-between}.status{padding:1rem;background:#f4f7fb;border-radius:8px}.slots{display:grid;grid-template-columns:repeat(auto-fill,minmax(76px,1fr));gap:.4rem}.slots button[aria-pressed=true]{background:#e4efff;color:#174e98;border-color:#3172c6}.availability footer{position:sticky;bottom:0;background:white;border-top:1px solid #dce4ed;padding:.8rem 0 .15rem;justify-content:space-between;z-index:2}.availability footer>div{flex:1 1 12rem;min-width:0;overflow-wrap:anywhere}.availability footer span{color:#52657b}.availability footer .warning{color:#934215}.interval{white-space:nowrap}.availability footer strong+strong{margin-left:.25rem}.availability .apply,.availability .apply:hover:not(:disabled){background:#195eaf;color:white;border-color:#195eaf}.availability .apply:disabled{opacity:.55}
@media(max-width:700px){.controls,.filters{justify-content:flex-start}.nav{width:100%}.availability :is(button,select,input[type=date]){min-height:42px}.availability footer>div{flex:1;min-width:0;font-size:.85rem}.availability .apply{flex:none}}
.drag-summary { display: flex; align-items: center; gap: .5rem; white-space: nowrap; font-variant-numeric: tabular-nums; }
.drag-summary .drag-room { overflow: hidden; text-overflow: ellipsis; }
.availability .drag-status { padding: .1rem .45rem; border-radius: 4px; background: #e4efff; color: #194d8c; font-size: .8rem; }
.availability .unavailable .drag-status { background: #fff0da; color: #863a10; }
</style>
