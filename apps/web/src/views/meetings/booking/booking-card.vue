<script setup lang="ts">
import type { Booking } from "./booking"
import CalendarIcon from "~icons/tabler/calendar-event"
import { useI18n } from "vue-i18n"

defineProps<{ booking: Booking, start?: string | null, status?: string | null }>()
const { t, locale } = useI18n()
function when(s: string) {
  return new Intl.DateTimeFormat(locale.value, { dateStyle: "medium", timeStyle: "short" }).format(new Date(s))
}
</script>

<template>
  <section class="booking-card" data-testid="booking-card">
    <calendar-icon class="booking-icon" aria-hidden="true" />
    <div>
      <strong>{{ t('page.booking.details') }}</strong> · {{ t(`page.meetings.${status || 'planned'}`) }}
      <p v-if="start">
        <time :datetime="start">{{ when(start) }}</time> – <time :datetime="booking.ends_at">{{ when(booking.ends_at) }}</time>
      </p>
      <p v-if="booking.mode === 'onsite'">
        {{ booking.location || t('page.booking.locationPending') }}
      </p>
    </div>
    <a v-if="status !== 'cancelled' && booking.mode === 'link' && booking.join_url" :href="booking.join_url" target="_blank" rel="noopener noreferrer">{{ t("page.booking.join") }} ↗</a>
  </section>
</template>

<style scoped>
.booking-card{display:flex;flex-wrap:wrap;gap:.65rem 1rem;align-items:center;border:1px solid #cedcef;background:#f4f8fe;border-radius:12px;padding:1rem;color:#253b57}
.booking-card p{margin:.2rem 0;font-size:.9rem;overflow-wrap:anywhere}.booking-icon{font-size:1.5rem;color:#2563ac}.booking-card div{flex:1 1 16rem}.booking-card a{border-radius:7px;background:#1957a0;color:white;padding:.55rem .9rem;font-weight:600}.booking-card a:focus-visible{outline:2px solid #184f90;outline-offset:3px}
</style>
