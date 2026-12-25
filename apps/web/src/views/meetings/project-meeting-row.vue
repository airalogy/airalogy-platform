<script setup lang="ts">
import type { Meeting } from "@/service/api/meetings"
import CalendarIcon from "~icons/tabler/calendar-event"
import ChevronIcon from "~icons/tabler/chevron-right"
import ClockIcon from "~icons/tabler/clock"
import EyeIcon from "~icons/tabler/eye"
import LockIcon from "~icons/tabler/lock"
import UsersIcon from "~icons/tabler/users"
import { useI18n } from "vue-i18n"

const props = defineProps<{ meeting: Meeting, awaiting: boolean }>()
const route = useRoute()
const { t, locale } = useI18n()
const when = computed(() => {
  const m = props.meeting
  const value = m.occurred_at || m.scheduled_at
  if (!value)
    return null
  const date = new Date(value)
  if (!Number.isFinite(date.getTime()))
    return null
  // Keep calendar days and clock times consistent with the meeting reader.
  const formatter = (options: Intl.DateTimeFormatOptions) =>
    new Intl.DateTimeFormat(locale.value, { ...options, timeZone: m.time_zone })
  return {
    value,
    month: formatter({ year: "numeric", month: "short" }).format(date),
    day: formatter({ day: "2-digit" }).formatToParts(date).find(part => part.type === "day")?.value,
    time: m.time_precision === "datetime" ? formatter({ timeStyle: "short" }).format(date) : "",
  }
})
const people = computed(() => {
  const { status, participants } = props.meeting
  const names = participants.filter(p => status !== "held" || p.attendance === "attended").map(p => p.name)
  if (!names.length && participants.length)
    return t(participants.some(p => p.attendance !== "absent") ? "page.meetingPlan.awaitingAttendance" : "page.meetingPlan.noAttendees")
  return new Intl.ListFormat(locale.value, { style: "narrow" }).format(names)
})
</script>

<template>
  <li data-testid="meeting-list-item" :class="{ awaiting }">
    <router-link
      class="meeting-row"
      :to="{ name: 'project-meetings', params: route.params, query: { ...route.query, meeting: meeting.id } }"
    >
      <time v-if="when" :datetime="when.value" class="date-tile">
        <span>{{ when.month }}</span>
        <strong>{{ when.day }}</strong>
      </time>
      <span v-else class="date-tile undated">
        <calendar-icon aria-hidden="true" />
        {{ t("page.meetings.noDate") }}
      </span>
      <span class="row-content">
        <span class="row-heading">
          <span class="row-title">{{ meeting.title }}</span>
          <span class="meeting-status" :data-status="awaiting ? 'awaiting' : meeting.status">{{ awaiting ? t("page.meetingPlan.awaiting") : t(`page.meetings.${meeting.status}`) }}</span>
        </span>
        <span class="row-meta">
          <span v-if="when?.time"><clock-icon aria-hidden="true" />{{ when.time }}</span>
          <span><users-icon aria-hidden="true" />{{ people || t("page.meetings.noParticipants") }}</span>
          <span>
            <component :is="meeting.visibility === 'selected' ? LockIcon : EyeIcon" aria-hidden="true" />
            {{ t(`page.meetings.visibility.${meeting.visibility}`) }}
          </span>
        </span>
      </span>
      <chevron-icon v-if="!awaiting" class="row-chevron" aria-hidden="true" />
    </router-link>
    <router-link v-if="awaiting" class="record-link" :to="{ name: 'project-meetings', params: route.params, query: { meeting: meeting.id, tab: 'record' } }">
      <icon-tabler-notes />{{ t("page.meetingPlan.backfill") }}
    </router-link>
  </li>
</template>

<style scoped>
.meeting-row {
  display: grid;
  grid-template-columns: 4.75rem minmax(0, 1fr) auto;
  align-items: center;
  gap: clamp(.65rem, 2vw, 1.15rem);
  padding: 1rem clamp(.75rem, 2vw, 1.25rem);
  min-width: 0;
  color: var(--aira-text-primary);
  text-decoration: none;
}
.awaiting { display: flex; flex-wrap: wrap; align-items: center; }
.awaiting .meeting-row { flex: 1 1 20rem; grid-template-columns: 4.75rem minmax(0, 1fr); }
.meeting-status[data-status="awaiting"] { color: #8b4d04; background: #fff4dd; }
.record-link { display: inline-flex; gap: .35rem; align-items: center; color: #165bab; font-size: .875rem; margin: .25rem 1rem .25rem auto; min-height: 40px; }
.record-link:hover { text-decoration: underline; }
li + li { border-top: 1px solid #e4eaf1; }
.meeting-row:hover, .meeting-row:focus-visible { background: #f6f9fd; }
.meeting-row:focus-visible { outline: 2px solid #266aba; outline-offset: -2px; }
.meeting-row:is(:hover, :focus-visible) .row-title { color: #185bad; }
.date-tile { display: grid; justify-items: center; align-content: center; gap: .125rem; min-height: 3.5rem; padding: .25rem; border: 1px solid #dce5ef; border-radius: .5rem; background: #f5f8fc; color: #4a607a; font-size: .7rem; line-height: 1.25; text-align: center; }
.date-tile strong { color: #283e57; font-size: 1.35rem; line-height: 1.15; font-weight: 600; font-variant-numeric: tabular-nums; }
.date-tile span { white-space: nowrap; }
.undated svg { width: 1.2rem; height: 1.2rem; }
.row-content { display: grid; gap: .35rem; min-width: 0; }
.row-heading, .row-meta { display: flex; align-items: center; flex-wrap: wrap; gap: .25rem .65rem; }
.row-title { color: #23364c; font-size: 1rem; font-weight: 600; line-height: 1.45; overflow-wrap: anywhere; text-wrap: balance; }
.meeting-status { display: inline-block; white-space: nowrap; padding: .1rem .45rem; border-radius: .3rem; color: #53606d; background: #eef0f3; font-size: .75rem; line-height: 1.4; }
.meeting-status[data-status="held"] { color: #31674d; background: #edf5ef; }
.meeting-status[data-status="planned"] { color: #295d96; background: #edf4fc; }
.row-meta { color: var(--aira-text-secondary); font-size: .8125rem; gap: .25rem .85rem; }
.row-meta > span { display: inline-flex; align-items: flex-start; gap: .3rem; min-width: 0; overflow-wrap: anywhere; }
.row-meta svg { flex: none; width: .95rem; height: .95rem; align-self: flex-start; margin-top: .13rem; }
.row-chevron { width: 1rem; height: 1rem; color: #65768a; }
@media (max-width: 520px) {
  .meeting-row { grid-template-columns: 4.5rem minmax(0, 1fr); gap: .75rem; align-items: start; }
  .row-chevron { display: none; }
  .awaiting .meeting-row { flex-basis: 100%; padding-bottom: .125rem; }
  .record-link { margin: 0 .75rem .5rem 6.25rem; }
  .date-tile { min-height: 3.5rem; padding-inline: .125rem; }
  .row-meta { gap: .25rem .65rem; }
}
</style>
