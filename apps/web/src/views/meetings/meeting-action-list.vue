<script setup lang="ts">
import type { Task } from "@/service/api/meeting-workspace"
import type { Meeting, MeetingMember } from "@/service/api/meetings"
import type { ProjectPerson } from "@/service/api/project-people"
import type { ProjectWork } from "@/service/api/project-work"
import { localDocumentDate } from "@/utils/documentBrowse"
import ActionPanel from "@/views/project-work/action-panel.vue"
import { closed, period } from "@/views/project-work/action-plan"
import ActionStatus from "@/views/project-work/action-status.vue"
import CalendarIcon from "~icons/tabler/calendar-event"
import ListIcon from "~icons/tabler/list-check"
import MessageIcon from "~icons/tabler/message-circle"
import UserIcon from "~icons/tabler/user"
import { useI18n } from "vue-i18n"

const props = defineProps<{ meeting: Meeting, members: MeetingMember[], people: ProjectPerson[] }>()
const emit = defineEmits<{ saved: [item: ProjectWork] }>()
const route = useRoute()
const { t } = useI18n()
const tr = (key: string) => t(`page.actions.${key}`)
const filter = ref("all")
const owner = ref<string | null>(null)
const active = ref("")
const rows = computed(() => (props.meeting.work || []).map(({ item }) => {
  const person = props.people.find(p => p.id === item.assignee_person_id)
  const account = item.assignee_user_id || person?.user_id
  const member = props.members.find(m => m.id === account)
  const name = item.assignee_name || person?.display_name || person?.name || item.people_snapshot?.find(p => p.id === item.assignee_person_id)?.name
    || member?.name || member?.username || t(account ? "page.projectWork.formerMember" : "page.projectWork.unassigned")
  return {
    item,
    name,
    key: account || item.assignee_person_id || "none",
    group: closed(item.state) ? "closed" : period(item),
  }
}))
const owners = computed(() => Array.from(new Map(rows.value.map(r => [r.key, { label: r.name, value: r.key }])).values()))
const selected = computed(() => rows.value.filter(r => !owner.value || r.key === owner.value))
const done = computed(() => selected.value.filter(r => r.item.state === "done").length)
const cancelled = computed(() => selected.value.filter(r => r.item.state === "cancelled").length)
const counts = computed(() => {
  const all = selected.value.length
  const complete = done.value + cancelled.value
  return { all, open: all - complete, closed: complete }
})
const groups = computed(() => ["earlier", "this", "next", "later", "long", "unscheduled", "closed"]
  .filter(key => filter.value === "all" || (filter.value === "closed") === (key === "closed"))
  .map(key => ({ key, entries: selected.value.filter(r => r.group === key) }))
  .filter(group => group.entries.length))
function saved(item: ProjectWork | Task) {
  if ("project_id" in item)
    emit("saved", item)
}
</script>

<template>
  <div class="actions">
    <header>
      <h2 class="aira-type-section-title"><list-icon />{{ t("page.meetings.actions") }}</h2>
      <div v-if="rows.length" class="progress">
        <span class="track" aria-hidden="true"><span :style="{ width: `${done / Math.max(1, counts.all - cancelled) * 100}%` }" /></span>
        {{ t("page.actions.progress", { done, total: counts.all - cancelled }) }}
        <span v-if="cancelled"> · {{ t("page.actions.dropped", { n: cancelled }) }}</span>
      </div>
    </header>
    <p v-if="!rows.length" class="aira-type-meta">{{ t("page.meetings.noLinkedWork") }}</p>
    <template v-else>
      <div class="toolbar">
        <div class="switch" role="group" :aria-label="tr('statusFilter')">
          <button v-for="(count, key) in counts" :key="key" type="button" :aria-pressed="filter === key" @click="filter = key">
            {{ tr(key) }} <span>{{ count }}</span>
          </button>
        </div>
        <n-select v-model:value="owner" clearable filterable :placeholder="tr('owners')" :aria-label="tr('owners')" size="small" :options="owners" class="owner-filter" />
      </div>
      <p v-if="!groups.length" class="aira-type-meta">{{ tr("nothing") }}</p>
      <section v-for="group in groups" :key="group.key" :data-testid="`group-${group.key}`">
        <h3>{{ tr(group.key) }} <span>{{ group.entries.length }}</span></h3>
        <ul>
          <li v-for="{ item, name } in group.entries" :key="item.id">
            <div class="info">
              <div class="title">
                <action-status class="badge" :state="item.state" />
                <span v-if="item.work_number" class="mr-1 font-mono text-sm text-gray-500">#{{ item.work_number }}</span><router-link :to="{ name: 'project-work', params: route.params, query: { item: item.id } }">{{ item.title }}</router-link>
              </div>
              <div class="metadata">
                <span><user-icon />{{ name }}</span>
                <span v-if="item.plan_week && !['this', 'next'].includes(group.key)"><calendar-icon />{{ t("page.actions.weekOf", { date: item.plan_week }) }}</span>
                <span v-if="item.planned_end" :class="{ late: !closed(item.state) && item.planned_end < localDocumentDate() }">
                  <calendar-icon />{{ t("page.myWork.due", { day: item.planned_end }) }}
                  <template v-if="!closed(item.state) && item.planned_end < localDocumentDate()">{{ tr("overdue") }}</template>
                </span>
                <span v-if="item.deadline_note">{{ item.deadline_note }}</span>
              </div>
            </div>
            <button type="button" class="follow" :aria-label="`${tr('follow')} · ${item.title}`" @click="active = item.id">
              <message-icon />{{ tr("follow") }}
            </button>
            <p v-if="item.blocker && item.state === 'blocked'" class="late">{{ t("page.projectWork.blocker") }} · {{ item.blocker }}</p>
            <p v-if="item.next_step && !closed(item.state)">{{ t("page.projectWork.nextStep") }} · {{ item.next_step }}</p>
          </li>
        </ul>
      </section>
    </template>
    <action-panel v-if="active" :id="active" :key="active" @saved="saved" @close="active = ''" />
  </div>
</template>

<style scoped>
.actions { min-width:0; color:var(--aira-text-primary); overflow-wrap:anywhere; }
header, h2, .progress, .toolbar, .switch, h3, li, .title, .metadata, .metadata span, .follow { display:flex; align-items:center; gap:.5rem; }
header, .toolbar { justify-content:space-between; flex-wrap:wrap; }
h2, h3, p, ul { margin:0; }
h2 svg { color:#236ccc; width:21px; height:21px; }
.progress, .metadata, p { color:var(--aira-text-secondary); font-size:.84rem; }
.progress { flex-wrap:wrap; font-variant-numeric:tabular-nums; }
.track { width:80px; height:6px; background:#e7edf5; border-radius:6px; overflow:hidden; }
.track span { display:block; background:#159578; height:100%; }
.toolbar { margin:1rem 0; }
.owner-filter { width:min(100%, 12rem); }
.switch { gap:2px; flex-wrap:wrap; padding:3px; background:#f1f5fa; border-radius:9px; }
button { font-size:.85rem; color:#52647b; border-radius:7px; min-height:32px; padding:0 .7rem; }
button[aria-pressed=true] { background:white; color:#125dbb; font-weight:600; box-shadow:0 1px 4px #13294d17; }
button:focus-visible { outline:2px solid #2177d1; }
h3 { font-weight:600; font-size:.93rem; margin:1rem 0 .5rem; }
h3 span { color:#62748d; font-size:.8rem; font-weight:500; }
ul { padding:0; border:1px solid #dee6f0; border-radius:10px; overflow:hidden; list-style:none; }
li { display:grid; grid-template-columns:minmax(0,1fr) auto; padding:.85rem 1rem; gap:.4rem .65rem; }
li p { margin:0; grid-column:1/-1; }
li + li { border-top:1px solid #e7edf5; }
li:hover, li:focus-within { background:#f9fbfe; }
.info { min-width:0; }
.title { align-items:baseline; font-weight:600; font-size:.97rem; }
.title a:hover { color:#1666c7; text-decoration:underline; }
.badge { flex:none; max-width:45%; }
.metadata, p { margin-top:.4rem; }
.metadata { flex-wrap:wrap; gap:.35rem 1rem; }
.metadata span { gap:4px; }
.metadata svg, .follow svg { flex:none; width:16px; height:16px; }
.late { color:#b7432d; }
.follow { flex:none; border:1px solid #cddff6; color:#145fb9; gap:.35rem; }
.follow:hover { background:#edf5ff; }
@media(max-width:600px) {
  .switch, .owner-filter { width:100%; }
  button { padding:0 .3rem; min-height:40px; flex:auto; }
  li { padding:.75rem; align-items:flex-start; }
  .title { display:block; }
  .badge { display:inline-block; margin-right:.4rem; }
  .metadata { margin-top:.6rem; }
  .follow { padding:0 .5rem; }
}
</style>
