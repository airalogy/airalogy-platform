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
const calendar = shallowRef<Calendar>()
const resources = computed(() => props.rooms.map(room => ({ id: room.id, title: room.name })))
// These bands describe availability. Pointer gestures belong to the time grid underneath.
const busy = computed<Calendar.EventInput[]>(() => props.rooms.flatMap(room => room.occupied.map(interval => ({
  id: JSON.stringify([room.id, interval.start, interval.end]),
  resourceId: room.id,
  start: interval.start,
  end: interval.end,
  display: "background",
  title: t("page.booking.roomBusy"),
  backgroundColor: "#dbe2eb",
  textColor: "#384a60",
}))))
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
  eventStartEditable: false,
  eventDurationEditable: false,
  nowIndicator: true,
  resources: resources.value,
  resourceLabelDidMount: ({ el, resource }) => {
    if (typeof resource.title === "string")
      el.title = resource.title
  },
  eventContent: ({ event }) => typeof event.title === "string" ? event.title : "",
  eventDidMount: ({ el, event }) => {
    const label = `${event.title} · ${clock.value.format(event.start)}–${clock.value.format(event.end)}`
    el.title = label
    el.setAttribute("aria-label", label)
  },
  events: [
    ...busy.value,
    ...(props.selected
      ? [{
          id: JSON.stringify(["selection", props.selected.room.id, props.selected.start, props.selected.end]),
          resourceId: props.selected.room.id,
          start: new Date(props.selected.start),
          end: new Date(props.selected.end),
          display: "background" as const,
          title: t("page.booking.slotSelected"),
          backgroundColor: "#2463b8",
          textColor: "#fff",
        }]
      : []),
  ],
  dateClick: i => i.resource && emit("pick", i.resource.id, +i.date, +i.date + props.duration * 60000),
  select: (i) => {
    calendar.value?.unselect()
    if (i.resource)
      emit("pick", i.resource.id, +i.start, +i.end)
  },
}))
</script>

<template>
  <div class="room-timeline" data-testid="room-timeline">
    <event-calendar ref="calendar" :plugins="plugins" :options="options" />
  </div>
</template>

<style scoped>
.room-timeline{min-width:0;overflow:hidden;color:#283d55}
.room-timeline :deep(.ec){--ec-border-color:#dce4ee;--ec-today-bg-color:#f4f8ff;--ec-event-border-radius:4px;font-size:.82rem}
.room-timeline :deep(.ec-row-head){font-weight:600}.room-timeline :deep(.ec-title){overflow:hidden;text-overflow:ellipsis}
.room-timeline :deep(.ec-row-head > span) { max-inline-size: clamp(7rem, 18vw, 12rem); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.room-timeline :deep(.ec-bg-event) {
  display: flex;
  align-items: center;
  align-self: stretch;
  margin-block: 2px;
  border-radius: 4px;
  opacity: 1;
  overflow: hidden;
  white-space: nowrap;
  font-size: .85em;
}
.room-timeline :deep(.ec-bg-event .ec-event-body) { padding-inline: 3px; }
.room-timeline :deep(.ec-day) { cursor: crosshair; }
</style>
