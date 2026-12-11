<script setup lang="ts">
import type { RoomAvailability } from "@/service/api/meeting-rooms"
import type { Calendar } from "@event-calendar/vue"
import type { RoomSlot } from "./room-times"
import { EventCalendar, Interaction, ResourceTimeline } from "@event-calendar/vue"
import { useI18n } from "vue-i18n"
import "@event-calendar/vue/index.css"

const props = defineProps<{ rooms: RoomAvailability[], day: string, full: boolean, duration: number, selected: RoomSlot | null }>()
const emit = defineEmits<{ pick: [room: string, start: number, end: number] }>()
const { t, locale } = useI18n()
const plugins = [ResourceTimeline, Interaction]
const clock = computed(() => new Intl.DateTimeFormat(locale.value, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" }))
const options = computed<Calendar.Options>(() => ({
  view: "resourceTimelineDay",
  date: `${props.day}T12:00:00`,
  locale: locale.value,
  headerToolbar: { start: "", center: "", end: "" },
  height: "auto",
  slotMinTime: props.full ? "00:00" : "08:00",
  slotMaxTime: props.full ? "24:00" : "20:00",
  slotDuration: "00:30",
  slotWidth: 30,
  slotLabelInterval: "01:00",
  slotLabelFormat: { hour: "2-digit", minute: "2-digit", hour12: false },
  selectable: true,
  editable: false,
  nowIndicator: true,
  resources: props.rooms.map(r => ({ id: r.id, title: r.name })),
  eventContent: ({ event }) => typeof event.title === "string" ? event.title : "",
  eventDidMount: ({ el, event }) => {
    const label = `${event.title} · ${clock.value.format(event.start)}–${clock.value.format(event.end)}`
    el.title = label
    el.setAttribute("aria-label", label)
  },
  events: [
    ...props.rooms.flatMap(r => r.occupied.map(b => ({ resourceId: r.id, start: b.start, end: b.end, title: t("page.booking.roomBusy"), backgroundColor: "#dbe2eb", textColor: "#384a60" }))),
    ...(props.selected ? [{ resourceId: props.selected.room.id, start: new Date(props.selected.start), end: new Date(props.selected.end), title: t("page.booking.slotSelected"), backgroundColor: "#2463b8", textColor: "#fff" }] : []),
  ],
  dateClick: i => i.resource && emit("pick", i.resource.id, +i.date, +i.date + props.duration * 60000),
  select: i => i.resource && emit("pick", i.resource.id, +i.start, +i.end),
}))
</script>

<template>
  <div class="room-timeline" data-testid="room-timeline">
    <event-calendar :plugins="plugins" :options="options" />
  </div>
</template>

<style scoped>
.room-timeline{min-width:0;overflow:hidden;color:#283d55}
.room-timeline :deep(.ec){--ec-border-color:#dce4ee;--ec-sidebar-width:152px;--ec-today-bg-color:#f4f8ff;--ec-event-border-radius:4px;font-size:.82rem}
.room-timeline :deep(.ec-row-head){font-weight:600}.room-timeline :deep(.ec-title){overflow:hidden;text-overflow:ellipsis}
</style>
