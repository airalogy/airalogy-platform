<script setup lang="ts">
import type { RoomSlot } from "./room-times"
import CalendarIcon from "~icons/tabler/calendar-event"
import { useI18n } from "vue-i18n"
import { type Booking, bookingError, localInput } from "./booking"
import FeishuAccount from "./feishu-account.vue"
import RoomPicker from "./room-picker.vue"

const props = defineProps<{ booking: Booking, start?: string | null, disabled?: boolean, lab?: string, meeting?: string, fixedProvider?: boolean }>()
const emit = defineEmits<{ change: [booking: Booking], start: [value: string], ready: [value: boolean] }>()
const { t } = useI18n()
const tr = (key: string) => t(`page.booking.${key}`)
const available = ref(false)
const modes = computed<Booking["mode"][]>(() => available.value || props.booking.mode === "feishu" ? ["onsite", "link", "feishu"] : ["onsite", "link"])
const zone = Intl.DateTimeFormat().resolvedOptions().timeZone
const message = computed(() => bookingError(props.booking, props.start))
function change(patch: Partial<Booking>) {
  emit("change", { ...props.booking, ...patch })
}
function useSlot(slot: RoomSlot) {
  emit("start", new Date(slot.start).toISOString())
  change({ ends_at: new Date(slot.end).toISOString(), room_id: slot.room.id, location: [slot.room.name, slot.room.address].filter(Boolean).join(" · ") })
}
function time(event: Event, first: boolean) {
  const value = (event.target as HTMLInputElement).value
  const iso = value ? new Date(value).toISOString() : ""
  if (first) {
    const duration = Date.parse(props.booking.ends_at) - Date.parse(props.start || "")
    emit("start", iso)
    if (iso && duration > 0)
      change({ ends_at: new Date(Date.parse(iso) + duration).toISOString() })
  }
  else {
    change({ ends_at: iso })
  }
}
</script>

<template>
  <fieldset class="booking-box" :disabled="disabled" data-testid="booking-fields">
    <legend><calendar-icon aria-hidden="true" /> {{ tr("details") }}</legend>
    <div class="booking-times">
      <label>{{ tr("start") }}<input type="datetime-local" required :value="localInput(start)" @change="time($event, true)"></label>
      <label>{{ tr("end") }}<input type="datetime-local" required :value="localInput(booking.ends_at)" @change="time($event, false)"></label>
    </div>
    <small>{{ tr("timezone") }} · {{ zone }}</small>
    <fieldset class="booking-modes">
      <legend>{{ tr("method") }}</legend>
      <label v-for="mode in modes" :key="mode" :class="{ active: booking.mode === mode }">
        <input type="radio" :disabled="fixedProvider && mode !== booking.mode" :checked="booking.mode === mode" @change="change({ mode, join_url: '' })"> {{ tr(mode) }}
      </label>
    </fieldset>
    <room-picker :booking="booking" :start="start" :lab="lab" :meeting="meeting" :disabled="disabled" @change="change" @slot="useSlot" />
    <label v-if="booking.mode === 'link'">{{ tr("url") }}
      <input type="url" required :value="booking.join_url" placeholder="https://…" maxlength="2048" @input="change({ join_url: ($event.target as HTMLInputElement).value.trim() })">
      <small>{{ tr("linkHint") }}</small>
    </label>
    <feishu-account v-if="lab" v-show="booking.mode === 'feishu'" :lab="lab" :locked="disabled" @available="available = $event" @ready="emit('ready', $event)" />
    <p v-if="message && (message !== 'invalidLink' || booking.join_url)" role="alert">
      {{ tr(message) }}
    </p>
  </fieldset>
</template>

<style scoped>
.booking-box{min-width:0;margin:0;padding:1rem 1.15rem 1.15rem;border:1px solid #ccd9ea;border-radius:12px;background:#f7faff;display:grid;gap:1rem}
.booking-box legend{padding:0 .3rem;color:#263b57;font-weight:650}.booking-box legend svg{display:inline;vertical-align:-.15em;color:#2563ac}
.booking-times{display:grid;gap:.85rem;grid-template-columns:repeat(auto-fit,minmax(min(100%,13rem),1fr))}
.booking-box label{display:grid;gap:.3rem;color:#283d55;font-size:.9rem}
.booking-box input:not([type=radio]){box-sizing:border-box;width:100%;min-width:0;min-height:42px;padding:.5rem .65rem;color:#1b2f45;background:#fff;border:1px solid #aebed0;border-radius:7px;font:inherit}
.booking-box input:focus-visible,.booking-modes label:focus-within{outline:2px solid #2465b0;outline-offset:2px}
.booking-modes{border:0;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:.4rem}.booking-modes legend{padding:0 0 .4rem;font-size:.9rem}.booking-modes label{display:inline-flex;align-items:center;gap:.4rem;border:1px solid #bdcbdc;padding:.45rem .75rem;border-radius:7px;background:white;cursor:pointer}.booking-modes .active{color:#164c92;border-color:#4485ca;background:#eaf3ff}.booking-box small{color:#52657c}.booking-box p{margin:0;color:#a2341e}
</style>
