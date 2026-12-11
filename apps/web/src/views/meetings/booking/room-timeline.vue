<script setup lang="ts">
import type { RoomAvailability } from "@/service/api/meeting-rooms"
import type { Calendar } from "@event-calendar/vue"
import type { RoomSlot } from "./room-times"
import { EventCalendar, Interaction, ResourceTimeline } from "@event-calendar/vue"
import { useI18n } from "vue-i18n"
import "@event-calendar/vue/index.css"

const props = defineProps<{ rooms: RoomAvailability[], day: string, full: boolean, duration: number, selected: RoomSlot | null, previewUnavailable: boolean }>()
const emit = defineEmits<{ pick: [room: string, start: number, end: number], preview: [slot: RoomSlot | null] }>()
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
// Use the calendar’s snapped interval and native preview lifecycle, including pointer cancellation.
function renderEvent({ event }: Calendar.EventContentInfo) {
  if (event.display !== "preview")
    return typeof event.title === "string" ? event.title : ""
  const room = props.rooms.find(r => r.id === event.resourceIds[0])
  if (!room)
    return ""
  const slot = { room, start: +event.start, end: +event.end }
  return (el: HTMLElement) => {
    el.textContent = `${clock.value.format(slot.start)}–${clock.value.format(slot.end)}`
    emit("preview", slot)
    return () => emit("preview", null)
  }
}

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
  eventContent: renderEvent,
  eventDidMount: ({ el, event }) => {
    if (event.display === "preview") {
      // The footer announces the changing range (even when the band is too narrow for text).
      el.setAttribute("aria-hidden", "true")
      return
    }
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
          classNames: ["room-selection"],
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
  <div class="room-timeline" :class="{ 'preview-unavailable': previewUnavailable }" data-testid="room-timeline">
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
/* The empty drag helper otherwise sizes to its padding, leaving only a thin line. */
.room-timeline :deep(.ec-event.ec-preview) {
  --preview-border: #2463b8;
  --preview-fill: rgb(213 231 255 / 92%);
  --preview-ink: #163e76;
  align-self: stretch;
  align-items: center;
  block-size: auto;
  margin-block: 2px;
  padding: 0;
  border: 2px solid var(--preview-border);
  border-radius: 4px;
  background: var(--preview-fill);
  color: var(--preview-ink);
  opacity: 1;
  pointer-events: none;
  container-type: inline-size;
}
.room-timeline.preview-unavailable :deep(.ec-event.ec-preview) {
  --preview-border: #9a4312;
  --preview-fill: repeating-linear-gradient(135deg, rgb(255 243 224 / 90%) 0 5px, rgb(250 213 162 / 85%) 5px 7px);
  --preview-ink: #743409;
  border-style: dashed;
}
.room-timeline :deep(.ec-preview .ec-event-body) {
  justify-content: center;
  white-space: nowrap;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
@container (max-width: 5rem) {
  .room-timeline :deep(.ec-preview .ec-event-body) { visibility: hidden; }
}
.room-timeline :deep(.ec-events:has(.ec-preview) .room-selection) { opacity: .35; }
</style>
