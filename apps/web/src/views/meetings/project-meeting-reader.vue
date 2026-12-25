<script setup lang="ts">
import type { Meeting, MeetingTab } from "@/service/api/meetings"
import DocumentMarkdown from "@/components/common/document-markdown.vue"
import { useOrganizationModules } from "@/store/modules/organizationModules"
import CodexHandoff from "@/views/external-access/components/codex-handoff.vue"
import WorkReferences from "@/views/project-work/work-references.vue"
import CalendarIcon from "~icons/tabler/calendar-event"
import DownloadIcon from "~icons/tabler/download"
import FileIcon from "~icons/tabler/file-text"
import HistoryIcon from "~icons/tabler/history"
import AgendaIcon from "~icons/tabler/list-details"
import LockIcon from "~icons/tabler/lock"
import MicIcon from "~icons/tabler/microphone"
import PaperclipIcon from "~icons/tabler/paperclip"
import UsersIcon from "~icons/tabler/users"
import { useI18n } from "vue-i18n"
import BookingCard from "./booking/booking-card.vue"
import "./meeting-reading.css"

const props = defineProps<{ meeting: Meeting, count: number, disabled: boolean, editing?: boolean, awaiting?: boolean, recording?: boolean }>()
defineEmits<{ write: [], download: [], history: [], citation: [event: MouseEvent] }>()
const tab = defineModel<MeetingTab>("tab", { required: true })
const features = useOrganizationModules()
const { t, locale } = useI18n()
const tr = (key: string) => t(`page.meetingPlan.${key}`)
const tabs = computed(() => {
  const m = props.meeting
  return [
    { id: "agenda", title: tr("agenda"), icon: AgendaIcon, show: m.can_edit || m.status === "planned" || m.agenda?.body || m.agenda?.goal || m.agenda?.topics.length },
    { id: "minutes", title: t("page.meetings.minutes"), icon: FileIcon, show: m.can_edit || m.status !== "planned" || m.body.trim() },
    { id: "materials", title: tr("assetTitle"), icon: PaperclipIcon, show: m.can_edit || props.count },
    { id: "sources", title: t("page.meetingSpace.sources"), icon: MicIcon, show: m.can_read_sources && (m.can_manage || m.has_sources) },
  ] as const
})
const when = computed(() => {
  const m = props.meeting
  const value = m.occurred_at || m.scheduled_at
  if (!value)
    return t("page.meetings.timeUnknown")
  const format: Intl.DateTimeFormatOptions = { dateStyle: "medium", timeZone: m.time_zone }
  if (m.time_precision === "datetime" || (!m.occurred_at && m.scheduled_at))
    format.timeStyle = "short"
  const start = new Date(value)
  if (m.status === "planned" && m.booking) {
    const interval = new Intl.DateTimeFormat(locale.value, format).formatRange(start, new Date(m.booking.ends_at))
    return m.time_zone !== Intl.DateTimeFormat().resolvedOptions().timeZone ? `${interval} · ${m.time_zone}` : interval
  }
  return new Intl.DateTimeFormat(locale.value, format).format(start)
})
const editLabel = computed(() => {
  if (!props.meeting.can_edit)
    return ""
  if (tab.value === "minutes" && props.meeting.body.trim())
    return tr("editMinutes")
  const agenda = props.meeting.agenda
  return tab.value === "agenda" && (agenda?.body?.trim() || agenda?.goal || agenda?.topics.length) ? tr("editAgenda") : ""
})
const expanded = ref(false)
const attendees = computed(() => {
  const groups = new Map<string, string[]>()
  for (const person of props.meeting.participants) {
    const status = props.meeting.status === "held" && person.attendance === "invited" ? "unknown" : person.attendance
    const names = groups.get(status) ?? []
    names.push(person.organization ? `${person.name} (${person.organization})` : person.name)
    groups.set(status, names)
  }
  if (props.meeting.status !== "held")
    return groups
  const sorted = new Map<string, string[]>()
  for (const status of ["attended", "absent", "unknown"]) {
    const names = groups.get(status)
    if (names)
      sorted.set(status, names)
  }
  return sorted
})
// Keep the original heading and its anchor in the rendered document. Only
// collapse a plain opening title that repeats the title in the page header.
const repeatsTitle = computed(() => {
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
        <div v-if="!recording" class="heading-actions">
          <codex-handoff kind="meeting" :project-id="meeting.project_id" :source-id="meeting.id" :title="meeting.title" />
          <slot name="edit" />
        </div>
      </div>
      <div class="metadata">
        <n-tag size="small" round :bordered="false" :type="meeting.status === 'held' ? 'success' : awaiting ? 'warning' : meeting.status === 'planned' ? 'info' : 'default'">
          {{ awaiting ? tr("awaiting") : t(`page.meetings.${meeting.status}`) }}
        </n-tag>
        <span><calendar-icon /><time :datetime="meeting.occurred_at || meeting.scheduled_at || undefined">{{ when }}</time></span>
        <span><lock-icon v-if="meeting.visibility === 'selected'" /><users-icon v-else />{{ t(`page.meetings.visibility.${meeting.visibility}`) }}</span>
        <booking-card v-if="meeting.booking" :id="meeting.id" :manage="meeting.can_manage" :booking="meeting.booking" :start="meeting.scheduled_at" :status="meeting.status" compact />
        <button v-if="!recording && meeting.participants.length > 5" class="people-toggle" type="button" :aria-expanded="expanded" @click="expanded = !expanded">
          <users-icon />{{ meeting.status === 'held' ? t("page.meetingPlan.attendedCount", { count: attendees.get('attended')?.length || 0, total: meeting.participants.length }) : t("page.meetingPlan.roster", { count: meeting.participants.length }) }}<icon-tabler-chevron-down :class="{ 'rotate-180': expanded }" />
        </button>
      </div>
      <dl v-if="!recording && attendees.size && (meeting.participants.length <= 5 || expanded)" class="attendees">
        <div v-for="[status, names] in attendees" :key="status" :class="{ present: status === 'attended' }">
          <dt>{{ t(`page.meetings.attendance.${status}`) }}</dt>
          <dd>{{ names.join(locale.startsWith('zh') ? '、' : ', ') }}</dd>
        </div>
      </dl>
      <nav v-if="!recording" class="jumps">
        <a v-if="features.enabled('work') || meeting.can_read_sources" href="#meeting-actions">
          <icon-tabler-list-check />{{ t("page.meetings.linkedWorkShort") }}
        </a>
        <a href="#meeting-discussion"><icon-tabler-message-circle />{{ tr("discussion") }}</a>
      </nav>
      <slot v-if="!editing" name="record" />
    </header>
    <section v-if="!editing" class="reader-paper">
      <header class="paper-tools" :lang="locale">
        <div class="meeting-view-nav views" role="group" :aria-label="t('page.meetings.title')">
          <template v-for="item in tabs" :key="item.id">
            <button v-if="item.show" type="button" :aria-pressed="tab === item.id" :aria-label="item.title" :data-testid="`meeting-tab-${item.id}`" @click="tab = item.id">
              <component :is="item.icon" aria-hidden="true" />
              <span class="full">{{ item.title }}</span><span class="short">{{ tr(`${item.id}Short`) }}</span>
              <span v-if="item.id === 'materials' && count" class="count">{{ count }}</span>
            </button>
          </template>
        </div>
        <div v-if="editLabel || (tab === 'minutes' && meeting.body.trim())" class="paper-actions">
          <n-button v-if="editLabel" size="small" text type="primary" :disabled="disabled" :data-testid="`meeting-edit-${tab}`" :aria-label="editLabel" :title="editLabel" @click="$emit('write')">
            <template #icon><icon-tabler-edit /></template>
            <span class="edit-label">{{ editLabel }}</span>
          </n-button>
          <n-button v-if="tab === 'minutes' && meeting.body.trim()" class="download-minutes" text size="small" :aria-label="t('page.meetings.downloadMinutes')" :title="t('page.meetings.downloadMinutes')" @click="$emit('download')">
            <template #icon><download-icon /></template><span class="download-label">{{ t("page.meetings.downloadMinutes") }}</span>
          </n-button>
        </div>
      </header>
      <div v-if="tab === 'agenda'" class="minutes agenda-page">
        <slot name="agenda" />
      </div>
      <div v-show="tab === 'materials'" class="source-content">
        <slot name="materials" />
      </div>
      <div v-if="tab === 'minutes'" class="minutes" :class="{ 'repeats-title': repeatsTitle }" @click="$emit('citation', $event)">
        <document-markdown v-if="meeting.body.trim()" :body="meeting.body" :format="meeting.body_format || 'aimd'" />
        <p v-else class="aira-type-meta">
          {{ t("page.meetings.noMinutes") }}
          <n-button v-if="meeting.can_edit" text type="primary" :disabled="disabled" @click="$emit('write')">{{ tr("writeMinutes") }}</n-button>
        </p>
        <work-references :body="meeting.body" />
      </div>
      <div v-show="tab === 'sources' && meeting.can_read_sources" class="source-content">
        <slot name="sources" />
      </div>
      <footer v-if="tab === 'minutes' || tab === 'agenda'" class="paper-footer">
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
.heading-row, .paper-footer, .metadata, .attendees { display: flex; align-items: center; flex-wrap: wrap; gap: .5rem 1rem; }
.heading-row { justify-content: space-between; }
.heading-actions { display: flex; align-items: center; flex-wrap: wrap; gap: .5rem; }
.heading-row h1 { flex: 1 1 8rem; min-width: 0; margin: 0; font-size: clamp(1.45rem, 2.7vw, 1.95rem); line-height: 1.3; font-weight: 650; color: var(--aira-text-primary); }
.metadata, .attendees, .paper-footer { color: var(--aira-text-secondary); font-size: .85rem; }
.metadata span, .attendees div { display: inline-flex; align-items: baseline; gap: .4rem; }
.metadata span { align-items: center; }
.jumps,.jumps a,.people-toggle { display:inline-flex; gap:6px; align-items:center; flex-wrap:wrap; color:#32557f; font-size:13px; }
.jumps a { border-radius:7px; background:#f4f7fb; padding:6px 10px; }
.jumps a:hover,.people-toggle:hover { color:#1258ba; background:#eaf3ff; }
@container meeting-page (min-width:1100px) { .jumps { display:none; } }
.reader svg { flex: none; width: 1rem; height: 1rem; }
.attendees, .attendees dd { margin: 0; }
.attendees dt { flex: none; color: var(--aira-text-muted); }
.attendees div { min-width:0; }
.attendees dd { min-width:0; overflow-wrap:anywhere; }
.attendees .present dd { color:var(--aira-text-primary); font-weight:500; }
.reader-paper { container-type: inline-size; min-width: 0; border: 1px solid var(--n-border-color, #dce3ec); border-radius: .75rem; }
.paper-footer { padding: .65rem clamp(.8rem, 2vw, 1.5rem); }
.paper-tools { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding-inline: clamp(.75rem, 3cqi, 1.5rem); border-bottom: 1px solid var(--n-border-color, #dce3ec); }
.paper-actions { display:flex; align-items:center; flex:none; gap:14px; }
.paper-actions :deep(.n-button) { min-height:36px; }
.views { gap: 0 clamp(12px, 3cqi, 26px); border: 0; }
.views button { justify-content: center; min-height: 48px; margin-bottom: -1px; }
.views button[aria-pressed=true] .count { color: inherit; background: #e6f0ff; }
summary:focus-visible { outline: 2px solid #2563eb; outline-offset: 2px; }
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
.reader-head .metadata > * { max-width:100%; }
.metadata time { overflow-wrap:anywhere; }
@container meeting-page (min-width:1100px) {
  .reader-head { padding-top:2px; }
}
.count { display:inline-grid; place-items:center; min-width:1.3rem; padding:0 4px; border-radius:6px; background:#edf2f9; font-size:12px; line-height:1.3rem; }
.short { display:none; }
.agenda-page { padding:clamp(1rem, 2vw, 1.5rem); }
.agenda-page :deep(.aimd-renderer) { margin:0; max-width:84ch; }
.agenda-page :deep(.reading) { border-top:1px solid #e8eef5; padding-top:12px; }
@container (max-width:900px) {
  .views:lang(en) .full { display:none; }
  .views:lang(en) .short { display:inline; }
}
@container (max-width:850px) {
  .download-label { display:none; }
  .download-minutes { min-width:2.25rem; min-height:2.75rem; }
}
@container (max-width:730px) {
  .full { display:none; }
  .short { display:inline; }
}
@container (max-width:515px) {
  .paper-tools { gap:4px; padding-inline:6px; }
  .paper-actions { gap:0; }
  .paper-actions :deep(.n-button) { min-width:36px; min-height:44px; }
  .edit-label { display:none; }
  .views { flex:1; gap:0; justify-content:space-around; }
  .views button { min-width:44px; min-height:44px; font-size:13px; gap:4px; padding:.6rem .15rem; }
  .views button svg { display:none; }
}
@container (max-width:335px) {
  .paper-actions :deep(.n-button) { min-width:30px; }
  .views button { font-size:12px; padding-inline:0; }
  .download-minutes { min-width:1.8rem; }
  .count { font-size:11px; padding:0 2px; min-width:1rem; }
}
@media (max-width:600px) {
  .heading-actions :deep(.n-button) { min-height:38px; }
  .heading-row { gap:.5rem; }
}
</style>
