<script setup lang="ts">
import type { Booking } from "./booking"
import CalendarIcon from "~icons/tabler/calendar-event"
import { useI18n } from "vue-i18n"
import FeishuStatus from "./feishu-status.vue"

defineProps<{ booking: Booking, compact?: boolean, awaiting?: boolean, start?: string | null, status?: string | null, id?: string, manage?: boolean }>()
const { t, locale } = useI18n()
function when(s: string, start?: string | null) {
  const d = new Date(s)
  const sameDay = start && new Date(start).toDateString() === d.toDateString()
  return new Intl.DateTimeFormat(locale.value, { dateStyle: sameDay ? undefined : "medium", timeStyle: "short" }).format(d)
}
</script>

<template>
  <section class="booking-card" :class="{ compact }" data-testid="booking-card">
    <calendar-icon v-if="!compact" class="booking-icon" aria-hidden="true" />
    <div class="booking-summary">
      <template v-if="!compact"><strong>{{ t('page.booking.details') }}</strong> · {{ awaiting ? t("page.meetingPlan.awaiting") : t(`page.meetings.${status || 'planned'}`) }}</template>
      <p v-if="start && !compact">
        <time :datetime="start">{{ when(start) }}</time> – <time :datetime="booking.ends_at">{{ when(booking.ends_at, start) }}</time>
      </p>
      <p v-if="booking.location || booking.mode === 'onsite'">
        <icon-tabler-map-pin v-if="compact" />{{ booking.location || t('page.booking.locationPending') }}
      </p>
    </div>
    <a v-if="status !== 'cancelled' && booking.mode === 'link' && booking.join_url" :href="booking.join_url" target="_blank" rel="noopener noreferrer">{{ t("page.booking.join") }} ↗</a>
    <feishu-status v-if="booking.mode === 'feishu' && id" :id="id" :manage="manage" :status="status" />
  </section>
</template>

<style scoped>
.booking-card{display:flex;flex-wrap:wrap;gap:.65rem 1rem;align-items:center;border:1px solid #cedcef;background:#f4f8fe;border-radius:12px;padding:1rem;color:#253b57}
.booking-card p{margin:.2rem 0;font-size:.9rem;overflow-wrap:anywhere}.booking-icon{font-size:1.5rem;color:#2563ac}.booking-summary{flex:1 1 12rem;min-width:0}.booking-card a{border-radius:7px;background:#1957a0;color:white;padding:.55rem .9rem;font-weight:600}.booking-card a:focus-visible{outline:2px solid #184f90;outline-offset:3px}
.booking-card.compact { border:0; background:transparent; padding:0; color:var(--aira-text-secondary); gap:.35rem; }
.compact .booking-summary { flex:none; max-width:100%; }
.compact p { display:flex; gap:.4rem; align-items:center; margin:0; font-size:.85rem; }
.compact a { font-size:.85rem; padding:.3rem .6rem; }
</style>
