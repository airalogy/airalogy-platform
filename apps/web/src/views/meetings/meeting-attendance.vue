<script setup lang="ts">
import type { MeetingMember, MeetingParticipant } from "@/service/api/meetings"
import PersonAvatar from "@/components/common/person-avatar.vue"
import PeoplePicker from "@/components/project/people-picker.vue"
import { useI18n } from "vue-i18n"

const props = defineProps<{
  members: MeetingMember[]
  projectId: string
  exclude: (string | null)[]
  disabled: boolean
  allowAdd: boolean
}>()
const emit = defineEmits<{ add: [key: string] }>()
const participants = defineModel<MeetingParticipant[]>({ required: true })
const { t } = useI18n()
const tr = (key: string) => t(`page.meetingPlan.${key}`)
const adding = ref(false)
const selected = ref<string | string[] | null>(null)
const meetingOnly = ref(false)
const name = ref("")
const organization = ref("")
const pendingGuest = computed(() => adding.value && (meetingOnly.value ? !!(name.value.trim() || organization.value.trim()) : !!selected.value))
defineExpose({ pendingGuest })
const lastRemoval = ref<{ person: MeetingParticipant, index: number }>()
const accounts = computed(() => new Map(props.members.map(m => [m.id, m])))
const pending = (p: MeetingParticipant) => p.attendance === "invited" || p.attendance === "unknown"
const remaining = computed(() => participants.value.filter(pending).length)
const hasAbsences = computed(() => participants.value.some(p => p.attendance === "absent"))

function markRemaining() {
  for (const p of participants.value) {
    if (pending(p))
      p.attendance = "attended"
  }
}
function options(person: MeetingParticipant) {
  return [
    ...(pending(person) ? [{ key: "absent", label: tr("markAbsent") }] : []),
    { key: "remove", label: tr("removeFromRoster") },
  ]
}
function change(key: string, index: number) {
  if (props.disabled)
    return
  if (key === "remove") {
    const [person] = participants.value.splice(index, 1)
    lastRemoval.value = { index, person }
  }
  else if (key === "absent") {
    participants.value[index].attendance = "absent"
  }
}
function undoRemoval() {
  if (!lastRemoval.value)
    return
  const { index, person } = lastRemoval.value
  participants.value.splice(index, 0, person)
  lastRemoval.value = undefined
}
function closePicker() {
  adding.value = meetingOnly.value = false
  selected.value = null
  name.value = organization.value = ""
}
function add() {
  if (props.disabled)
    return
  if (meetingOnly.value && name.value.trim()) {
    participants.value.push({ name: name.value.trim(), organization: organization.value.trim(), user_id: null, attendance: "attended" })
  }
  else if (!meetingOnly.value && typeof selected.value === "string") {
    emit("add", selected.value)
  }
  else {
    return
  }
  lastRemoval.value = undefined
  closePicker()
}
</script>

<template>
  <section class="attendance" data-testid="attendance">
    <div v-if="participants.length" class="tools">
      <p>{{ tr("checkHint") }}</p>
      <button v-if="remaining" type="button" class="action" data-testid="confirm-invitees" :disabled="disabled" @click="markRemaining">
        <icon-tabler-checks aria-hidden="true" />{{ tr(hasAbsences ? "markRemaining" : "markInvited") }}
      </button>
    </div>
    <ul v-if="participants.length">
      <li v-for="(person, index) in participants" :key="person.user_id || person.person_id || index" data-testid="attendance-row">
        <label>
          <input
            type="checkbox" :checked="person.attendance === 'attended'" :disabled="disabled"
            :aria-label="person.name" :aria-describedby="`attendance-state-${index}`"
            @change="person.attendance = ($event.target as HTMLInputElement).checked ? 'attended' : 'absent'"
          >
          <person-avatar :name="person.name" :src="person.user_id ? accounts.get(person.user_id)?.avatar_url : null" />
          <span class="identity">
            <span>{{ person.name }}</span>
            <small v-if="person.organization">{{ person.organization }}</small>
          </span>
          <span :id="`attendance-state-${index}`" class="state" :class="person.attendance">
            {{ t(`page.meetings.attendance.${pending(person) ? 'unknown' : person.attendance}`) }}
          </span>
        </label>
        <n-dropdown trigger="click" placement="bottom-end" :options="options(person)" @select="change($event, index)">
          <button type="button" :disabled="disabled" class="more" :aria-label="t('page.meetingPlan.personMenu', { name: person.name })">
            <icon-tabler-dots aria-hidden="true" />
          </button>
        </n-dropdown>
      </li>
    </ul>
    <div v-if="lastRemoval" class="undo" role="status">
      <span>{{ t("page.meetingPlan.removedPerson", { name: lastRemoval.person.name }) }}</span>
      <button class="action" type="button" :disabled="disabled" @click="undoRemoval">{{ tr("undoRemove") }}</button>
    </div>
    <button v-if="allowAdd && !adding" class="action add" type="button" :disabled="disabled" data-testid="add-walk-in" @click="adding = true">
      <icon-tabler-user-plus aria-hidden="true" />{{ tr("addWalkIn") }}
    </button>
    <div v-else-if="allowAdd" class="picker" data-testid="walk-in-picker">
      <div class="picker-head">
        <strong>{{ tr("addWalkIn") }}</strong>
        <button class="action" type="button" @click="meetingOnly = !meetingOnly" :disabled="pendingGuest">
          {{ tr(meetingOnly ? "findPerson" : "oneMeeting") }}
        </button>
      </div>
      <div v-if="meetingOnly" class="names">
        <n-input v-model:value="name" :aria-label="t('page.meetings.externalName')" :maxlength="255" :placeholder="t('page.meetings.externalName')" :disabled="disabled" />
        <n-input v-model:value="organization" :aria-label="t('page.meetings.organization')" :maxlength="255" :placeholder="t('page.meetings.organization')" :disabled="disabled" />
      </div>
      <people-picker v-else v-model="selected" prefer-account :exclude="exclude" :project-id="projectId" :members="members" :disabled="disabled" />
      <div class="picker-foot">
        <p>{{ tr("attendanceAccess") }}</p>
        <div class="actions">
          <n-button size="small" :disabled="disabled" @click="closePicker">{{ tr("cancelAdd") }}</n-button>
          <n-button type="primary" size="small" :disabled="disabled || (meetingOnly ? !name.trim() : !selected)" @click="add">
            {{ t("page.meetings.addParticipant") }}
          </n-button>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.attendance { min-width: 0; container-type: inline-size; color: var(--aira-text-primary); font-size: .9rem; }
.tools,.picker-head,.picker-foot,.undo,.actions { display:flex; align-items:center; flex-wrap:wrap; gap:4px 12px; justify-content:space-between; }
.tools { margin: .45rem 0 .3rem; min-height: 34px; }
p,.undo,.identity small,.state { margin:0; color:var(--aira-text-secondary); font-size:.8125rem; line-height:1.5; }
p { flex:1 1 12rem; }
button { display:inline-flex; align-items:center; justify-content:center; gap:6px; border-radius:6px; min-height:34px; font-weight:500; font-size:.85rem; }
button:focus-visible,label:focus-within { outline:2px solid #2169db; outline-offset:1px; }
button:disabled { opacity:.55; cursor:default; }
.action { color:#155eca; }
.action:hover { color:#094aa8; text-decoration:underline; }
.action svg { font-size:1rem; }
ul { list-style:none; margin:0; padding:0; border-block:1px solid #e4eaf3; }
li { display:flex; align-items:center; gap:6px; min-width:0; }
li + li { border-top:1px solid #edf1f6; }
li:hover { background:#f8faff; }
label { flex:1; display:flex; align-items:center; gap:.65rem; min-height:50px; min-width:0; cursor:pointer; padding:6px 2px; border-radius:5px; }
input[type=checkbox] { width:17px; height:17px; flex:none; accent-color:#1865d8; cursor:pointer; margin:0; }
.identity { min-width:0; display:grid; overflow-wrap:anywhere; line-height:1.45; }
.state { margin-inline-start:auto; flex:none; }
.state.attended { color:#11715b; }
.state.absent { color:#865124; }
.more { color:#5b6b83; width:34px; font-size:18px; }
.more:hover { background:#edf2f9; }
.add { margin-top:.5rem; }
.picker { margin-top:.75rem; display:grid; grid-template-columns:minmax(0,1fr); gap:.6rem; padding:.75rem; border-radius:.6rem; background:#f6f9fe; }
.picker strong { font-weight:500; }
.actions { margin-left:auto; gap:8px; }
.names { display:grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 12rem),1fr)); gap:8px; }
.undo { overflow-wrap:anywhere; }
@container (max-width: 32rem) {
  .tools p { flex-basis:100%; }
  .tools { gap:0; }
  .tools .action { margin-left:auto; }
  button,.actions :deep(.n-button) { min-height:40px; }
  .more { width:38px; }
  label { gap:8px; }
  .picker { padding:.625rem; }
  .picker-foot { gap:10px; }
  .actions { justify-content:flex-end; }
}
@container (max-width: 19rem) {
  label { display:grid; grid-template-columns:auto auto minmax(0,1fr); row-gap:2px; }
  label input,.person-avatar { grid-row:span 2; }
  .state { grid-column:3; margin:0; }
}
</style>
