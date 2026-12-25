<script setup lang="ts">
import type { MeetingLink } from "@/service/api/my-work"
import { useI18n } from "vue-i18n"

defineProps<{ meetings: MeetingLink[] }>()
const { t } = useI18n()
</script>

<template>
  <ul v-if="meetings.length" class="meeting-links" :aria-label="t('page.myWork.source')" data-testid="work-meetings">
    <li v-for="meeting in meetings" :key="meeting.id" :class="{ origin: meeting.relation === 'created' }">
      <router-link :to="meeting.href || { name: 'project-meetings', params: $route.params, query: { meeting: meeting.id } }" class="meeting-link">
        <span class="symbol" aria-hidden="true">
          <icon-tabler-file-plus v-if="meeting.relation === 'created'" />
          <icon-tabler-message-circle v-else />
        </span>
        <span class="relation">{{ t(meeting.relation === 'created' ? 'page.myWork.created' : 'page.myWork.discussed') }}</span>
        <span class="meeting-title">{{ meeting.title }}</span>
      </router-link>
    </li>
  </ul>
</template>

<style scoped>
.meeting-links {
  container-type: inline-size;
  display: grid;
  grid-template-columns: 26px max-content minmax(0, 1fr);
  column-gap: 10px;
  margin: 0 0 14px;
  padding: 6px 12px;
  list-style: none;
  background: #f6f9fd;
  border-radius: 10px;
  font-size: 14px;
  line-height: 1.5;
}
li, .meeting-link {
  display: grid;
  grid-column: 1 / -1;
  grid-template-columns: subgrid;
}
.meeting-link {
  align-items: center;
  padding-block: 6px;
  min-height: 40px;
}
.symbol {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: #e9eef6;
  color: #4e6584;
  font-size: 16px;
}
.origin .symbol { background: #e0ecff; color: #155dc1; }
.relation { color: #435675; font-size: 13px; font-weight: 500; }
.meeting-title { overflow-wrap: anywhere; color: #145dbb; }
.meeting-link:hover .meeting-title { text-decoration: underline; }
.meeting-link:focus-visible {
  outline: 2px solid #1677ff;
  outline-offset: 2px;
}
@container (max-width: 32rem) {
  .meeting-link { grid-template-columns: 26px minmax(0, 1fr); column-gap: 8px; padding-block: 8px; }
  li + li { border-top: 1px solid #e3eaf3; }
  .meeting-title { grid-column: 2 / -1; grid-row: 2; padding: 3px 0; }
}
</style>
