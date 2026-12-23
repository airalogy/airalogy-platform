<script setup lang="ts">
import type { Meeting } from "@/service/api/meetings"
import DocumentMarkdown from "@/components/common/document-markdown.vue"
import { useOrganizationModules } from "@/store/modules/organizationModules"
import CodexHandoff from "@/views/external-access/components/codex-handoff.vue"
import WorkReferences from "@/views/project-work/work-references.vue"
import CalendarIcon from "~icons/tabler/calendar-event"
import DownloadIcon from "~icons/tabler/download"
import FileIcon from "~icons/tabler/file-text"
import HistoryIcon from "~icons/tabler/history"
import LockIcon from "~icons/tabler/lock"
import MicIcon from "~icons/tabler/microphone"
import UsersIcon from "~icons/tabler/users"
import { useI18n } from "vue-i18n"

const props = defineProps<{ meeting: Meeting }>()
defineEmits<{ download: [], history: [], citation: [event: MouseEvent] }>()
const sources = defineModel<boolean>("sources", { required: true })
const features = useOrganizationModules()
const { t, locale } = useI18n()
const when = computed(() => {
  const m = props.meeting
  const value = m.occurred_at || m.scheduled_at
  if (!value)
    return t("page.meetings.timeUnknown")
  const format: Intl.DateTimeFormatOptions = { dateStyle: "medium", timeZone: m.time_zone }
  if (m.time_precision === "datetime")
    format.timeStyle = "short"
  return new Intl.DateTimeFormat(locale.value, format).format(new Date(value))
})
const attendees = computed(() => {
  const groups = new Map<string, string[]>()
  for (const person of props.meeting.participants) {
    const names = groups.get(person.attendance) ?? []
    names.push(person.organization ? `${person.name} (${person.organization})` : person.name)
    groups.set(person.attendance, names)
  }
  return groups
})
// Keep the original heading and its anchor in the rendered document. Only
// collapse a plain opening title that repeats the title in the page header.
const repeatsTitle = computed(() => {
  if (props.meeting.body_format !== "md")
    return false
  const firstLine = props.meeting.body.trimStart().split("\n", 1)[0] ?? ""
  const heading = /^#[ \t]/u.test(firstLine) ? firstLine.slice(2).trim() : ""
  if (!heading)
    return false
  const normalize = (s: string) => s.replace(/\s+/gu, "").toLowerCase()
  const title = normalize(props.meeting.title)
  return [title, `${title}会议纪要`, `${title}meetingminutes`].includes(normalize(heading))
})
</script>

<template>
  <article class="reader" data-testid="meeting-reading">
    <header class="reader-head">
      <div class="heading-row">
        <h1>{{ meeting.title }}</h1>
        <div class="heading-actions">
          <codex-handoff kind="meeting" :project-id="meeting.project_id" :source-id="meeting.id" :title="meeting.title" />
          <slot name="edit" />
        </div>
      </div>
      <div class="metadata">
        <n-tag size="small" round :bordered="false" :type="meeting.status === 'held' ? 'success' : meeting.status === 'planned' ? 'info' : 'default'">
          {{ t(`page.meetings.${meeting.status}`) }}
        </n-tag>
        <span><calendar-icon /><time :datetime="meeting.occurred_at || meeting.scheduled_at || undefined">{{ when }}</time></span>
        <span><lock-icon v-if="meeting.visibility === 'selected'" /><users-icon v-else />{{ t(`page.meetings.visibility.${meeting.visibility}`) }}</span>
        <a v-if="features.enabled('work') || meeting.can_read_sources" class="work-jump" href="#meeting-actions">{{ t("page.meetings.linkedWorkShort") }}</a>
      </div>
      <dl v-if="attendees.size" class="attendees">
        <div v-for="[status, names] in attendees" :key="status">
          <dt>{{ t(`page.meetings.attendance.${status}`) }}</dt>
          <dd>{{ names.join(locale.startsWith('zh') ? '、' : ', ') }}</dd>
        </div>
      </dl>
    </header>
    <section class="reader-paper">
      <header class="paper-tools">
        <div class="views" role="group" :aria-label="t('page.meetings.title')">
          <button type="button" :aria-pressed="!sources" @click="sources = false">
            <file-icon />{{ t("page.meetings.minutes") }}
          </button>
          <button v-if="meeting.can_read_sources" type="button" :aria-pressed="sources" @click="sources = true">
            <mic-icon />{{ t("page.meetingSpace.sources") }}
          </button>
        </div>
        <n-button v-if="!sources" class="download-minutes" text size="small" :aria-label="t('page.meetings.downloadMinutes')" :title="t('page.meetings.downloadMinutes')" @click="$emit('download')">
          <template #icon>
            <download-icon />
          </template><span class="download-label">{{ t("page.meetings.downloadMinutes") }}</span>
        </n-button>
      </header>
      <div v-show="!sources" class="minutes" :class="{ 'repeats-title': repeatsTitle }" @click="$emit('citation', $event)">
        <document-markdown v-if="meeting.body.trim()" :body="meeting.body" :format="meeting.body_format || 'aimd'" />
        <p v-else class="aira-type-meta">
          {{ t("page.meetings.noMinutes") }}
        </p>
        <work-references :body="meeting.body" />
      </div>
      <div v-show="sources && meeting.can_read_sources" class="source-content">
        <slot name="sources" />
      </div>
      <footer class="paper-footer">
        <span>{{ t("page.meetings.updated") }} <time :datetime="meeting.updated_at">{{ new Date(meeting.updated_at).toLocaleDateString(locale) }}</time></span>
        <n-button text size="small" @click="$emit('history')">
          <template #icon>
            <history-icon />
          </template>{{ t("page.meetings.history") }}
        </n-button>
        <details class="document-info">
          <summary>{{ t("page.meetings.documentInfo") }}</summary>
          <div>
            <span>{{ t("page.meetings.created") }} {{ new Date(meeting.created_at).toLocaleString(locale) }}</span>
            <router-link :to="{ name: 'research-document-detail', params: { documentId: meeting.id } }">
              {{ t("page.meetings.document") }}
            </router-link>
          </div>
        </details>
      </footer>
    </section>
  </article>
</template>

<style scoped>
.reader { display: grid; gap: 1.25rem; min-width: 0; overflow-wrap: anywhere; }
.reader-head { display: grid; gap: .65rem; }
.heading-row, .paper-tools, .paper-footer, .views, .metadata, .attendees { display: flex; align-items: center; flex-wrap: wrap; gap: .5rem 1rem; }
.heading-row, .paper-tools { justify-content: space-between; }
.heading-actions { display: flex; align-items: center; flex-wrap: wrap; gap: .5rem; }
.heading-row h1 { flex: 1 1 8rem; min-width: 0; margin: 0; font-size: clamp(1.45rem, 2.7vw, 1.95rem); line-height: 1.3; font-weight: 650; color: var(--aira-text-primary); }
.metadata, .attendees, .paper-footer { color: var(--aira-text-secondary); font-size: .85rem; }
.metadata span, .attendees div { display: inline-flex; align-items: baseline; gap: .4rem; }
.metadata span { align-items: center; }
.work-jump { color: #2163af; }
.reader svg { flex: none; width: 1rem; height: 1rem; }
.attendees, .attendees dd { margin: 0; }
.attendees dt { flex: none; color: var(--aira-text-muted); }
.reader-paper { min-width: 0; border: 1px solid var(--n-border-color, #dce3ec); border-radius: .75rem; }
.paper-tools, .paper-footer { padding: .65rem clamp(.8rem, 2vw, 1.5rem); }
.paper-tools { border-bottom: 1px solid var(--n-border-color, #dce3ec); }
.views { gap: .25rem; }
.views button { display: inline-flex; align-items: center; justify-content: center; gap: .4rem; min-height: 2.25rem; padding: .25rem .6rem; border-radius: .4rem; color: var(--aira-text-secondary); font-weight: 550; }
.views button[aria-pressed=true] { background: #eaf2ff; color: #1558a7; }
.views button:hover { background: #f0f4f9; }
.views button:focus-visible, summary:focus-visible { outline: 2px solid #2563eb; outline-offset: 2px; }
.minutes, .source-content { padding: clamp(1rem, 2.8vw, 2rem); min-width: 0; }
.minutes :deep(.aimd-renderer) { max-width: 78ch; margin-inline: auto; overflow-wrap: anywhere; }
.minutes :deep(.aimd-renderer > :first-child) { margin-top: 0; }
.minutes :deep(.aimd-renderer > h1) { font-size: 1.4rem; }
.minutes :deep(.aimd-renderer > h2) { font-size: 1.18rem; }
.minutes.repeats-title :deep(.aimd-renderer > h1:first-child) { visibility: hidden; height: 0; overflow: hidden; margin: 0; padding: 0; border: 0; }
.minutes.repeats-title :deep(.aimd-renderer > h1:first-child + *) { margin-top: 0; }
.paper-footer { border-top: 1px solid var(--n-border-color, #dce3ec); gap: .35rem 1rem; }
.document-info summary { cursor: pointer; }
.document-info[open] { flex-basis: 100%; }
.document-info div { display: flex; flex-wrap: wrap; align-items: baseline; gap: .4rem 1rem; padding: .4rem 0; }
.document-info a { color: #2163af; }
@media (max-width: 480px) {
  .download-minutes { min-width: 2.75rem; min-height: 2.75rem; }
  .download-label { display: none; }
  .views { flex: 1; min-width: 0; }
  .views button { padding-inline: .4rem; }
  .heading-actions :deep(.n-button) { min-height: 40px; }
  .paper-tools { align-items: flex-start; }
}
@media (max-width: 600px) {
  .heading-row h1 { flex-basis: 100%; }
  .views button { min-height: 2.75rem; }
  .paper-tools { gap: .4rem .65rem; }
}
</style>
