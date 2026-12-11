<script setup lang="ts">
import type { MeetingRoom } from "@/service/api/meeting-rooms"
import type { SelectOption } from "naive-ui"
import type { Booking } from "./booking"
import { listMeetingRooms } from "@/service/api/meeting-rooms"
import { h } from "vue"
import { useI18n } from "vue-i18n"

const props = defineProps<{ lab?: string, meeting?: string, start?: string | null, booking: Booking, disabled?: boolean }>()
const emit = defineEmits<{ change: [patch: Partial<Booking>] }>()
const { t } = useI18n()
const tr = (key: string) => t(`page.booking.${key}`)
const rooms = ref<MeetingRoom[]>([])
const failed = ref(false)
const validInterval = computed(() => Date.parse(props.booking.ends_at) > Date.parse(props.start || ""))
let version = 0
async function load(clear = false) {
  const current = ++version
  if (clear)
    rooms.value = []
  failed.value = false
  if (!props.lab)
    return
  try {
    const interval = validInterval.value ? { start: new Date(props.start!).toISOString(), end: props.booking.ends_at } : {}
    const result = await listMeetingRooms(props.lab, { ...interval, meeting: props.meeting || undefined })
    if (current === version)
      rooms.value = result
  }
  catch {
    if (current === version)
      failed.value = true
  }
}
watch(() => [props.lab, props.start, props.booking.ends_at, props.meeting], () => load(true), { immediate: true })
onBeforeUnmount(() => {
  version += 1
})
const choices = computed(() => {
  const filter = props.booking.room_id ? "" : props.booking.location.trim().toLocaleLowerCase()
  return rooms.value.filter(r => `${r.name} ${r.address}`.toLocaleLowerCase().includes(filter)).map(r => ({
    value: r.id,
    label: [r.name, r.address, r.capacity ? t("page.booking.seats", { n: r.capacity }) : "", validInterval.value ? tr(r.busy ? "roomBusy" : "roomFree") : ""].filter(Boolean).join(" · "),
    disabled: r.busy,
  }))
})
function renderRoom(option: SelectOption) {
  const room = rooms.value.find(r => r.id === option.value)
  if (!room)
    return String(option.label || "")
  const title = [room.name, room.address, room.capacity ? t("page.booking.seats", { n: room.capacity }) : ""].filter(Boolean).join(" · ")
  return h("span", { "class": "meeting-room-option", "data-testid": "meeting-room-option", "title": String(option.label) }, [
    h("span", { class: "meeting-room-option__name" }, title),
    validInterval.value ? h("small", { class: room.busy ? "occupied" : "available" }, tr(room.busy ? "roomBusy" : "roomFree")) : null,
  ])
}
// Naive UI emits the displayed label immediately after selection. Store the room identity separately.
let chosenLabel: string | undefined
function select(id: string | number) {
  const room = rooms.value.find(r => r.id === id)
  if (!room || room.busy)
    return
  chosenLabel = choices.value.find(r => r.value === id)?.label
  emit("change", { room_id: room.id, location: [room.name, room.address].filter(Boolean).join(" · ") })
}
function input(text: string | null) {
  const selected = text === chosenLabel
  chosenLabel = undefined
  if (!selected)
    emit("change", { room_id: undefined, location: text || "" })
}
</script>

<template>
  <div class="grid gap-1" data-testid="meeting-location">
    <label :for="`venue-${meeting || 'new'}`">{{ tr("location") }}</label>
    <n-auto-complete
      :value="booking.location" :options="choices" :render-label="renderRoom" :get-show="() => true" :disabled="disabled" clearable
      :input-props="{ id: `venue-${meeting || 'new'}`, maxlength: 300 }" :placeholder="tr('roomPlaceholder')" @focus="load()" @select="select" @update:value="input"
    />
    <small aria-live="polite">{{ tr(booking.room_id ? 'registeredLocation' : booking.location ? 'customLocation' : 'roomHint') }}</small>
    <small v-if="failed">{{ tr("directoryUnavailable") }} <button type="button" class="text-primary" @click="load()">{{ tr("refresh") }}</button></small>
  </div>
</template>

<style>
.meeting-room-option{display:flex;align-items:center;gap:.6rem;max-width:100%;min-width:0}
.meeting-room-option__name{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.meeting-room-option small{flex:none;border-radius:4px;padding:.1rem .35rem;font-size:.75rem}
.meeting-room-option .available{background:#e3f4ef;color:#185a48}.meeting-room-option .occupied{background:#f1f1f1;color:#62666a}
</style>
