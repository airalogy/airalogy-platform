<script setup lang="ts">
import type { Meeting, MeetingActionDraft, MeetingMember } from "@/service/api/meetings"
import { assigneeKey, collaboratorKeys, setAssignee, setCollaborators } from "@/components/project/people"
import PeoplePicker from "@/components/project/people-picker.vue"
import { useConfirmDocumentChange } from "@/composables/useConfirmDocumentChange"
import { saveMeetingActions } from "@/service/api/meetings"
import { blankWork } from "@/service/api/project-work"
import PlanPicker from "@/views/project-work/plan-picker.vue"
import { useI18n } from "vue-i18n"
import ActionDependencies from "./action-dependencies.vue"

const props = withDefaults(defineProps<{ meeting: Meeting, members: MeetingMember[], disabled: boolean, draft?: boolean, showHeading?: boolean, initialTitles?: string[] }>(), { showHeading: true })
const emit = defineEmits<{ saved: [meeting: Meeting], dirty: [value: boolean], rows: [value: MeetingActionDraft[]], cancel: [] }>()
const { t } = useI18n()
const eligibleMembers = computed(() => props.members.filter(member => member.can_write))
const rows = ref<MeetingActionDraft[]>((props.initialTitles ?? []).map(title => ({ ...blankWork(), id: crypto.randomUUID(), title })))
const titles = ref("")
const busy = ref(false)
const error = ref("")
let requestId = crypto.randomUUID()
const empty = (row: MeetingActionDraft) => JSON.stringify(row) === JSON.stringify({ ...blankWork(), id: row.id })
const dirty = computed(() => rows.value.some(row => !empty(row)) || Boolean(titles.value.trim()))
watch(dirty, value => emit("dirty", value), { immediate: true })
watch(rows, value => emit("rows", value), { deep: true, immediate: true })
function add(title = "") {
  if (rows.value.length < 50)
    rows.value.push({ ...blankWork(), id: crypto.randomUUID(), title })
}
function start() {
  if (!rows.value.length)
    add()
}
const confirmChange = useConfirmDocumentChange()
async function removeRow(row: MeetingActionDraft) {
  const affected = rows.value.filter(other => other.dependency_ids.includes(row.id))
  if (affected.length && !await confirmChange(t("page.projectWork.dependsConfirm")))
    return
  if (busy.value || props.disabled)
    return
  for (const other of affected)
    other.dependency_ids = other.dependency_ids.filter(id => id !== row.id)
  rows.value = rows.value.filter(other => other.id !== row.id)
}
function removeEmptyRow() {
  if (!props.draft && rows.value.length === 1 && empty(rows.value[0]))
    rows.value = []
}
function appendSuggestions(values: string[]) {
  if (values.length)
    removeEmptyRow()
  const known = new Set([...rows.value.map(row => row.title.trim()), ...(props.meeting.work || []).map(link => link.item.title.trim())])
  const additions = [...new Set(values.map(value => value.trim()))].filter(value => value && !known.has(value))
  if (rows.value.length + additions.length > 50)
    return false
  additions.forEach(add)
  return true
}
function fromComment(body: string) {
  const title = body.trim().split("\n")[0].slice(0, 255)
  const count = rows.value.filter(row => !empty(row)).length
  if (!appendSuggestions([title]) || count >= rows.value.filter(row => !empty(row)).length)
    return false
  const row = rows.value.at(-1)!
  if (body.trim() !== title)
    row.goal = body.trim()
  return true
}
const pasteArea = ref<HTMLDetailsElement>()
function reset() {
  rows.value = []
  titles.value = error.value = ""
  if (pasteArea.value)
    pasteArea.value.open = false
  requestId = crypto.randomUUID()
}
defineExpose({ appendSuggestions, fromComment, start, reset, busy })
function importTitles() {
  const values = titles.value.split(/\r?\n/).map(v => v.replace(/^\s*(?:[-*]|\d+[.)、])\s*/, "").trim()).filter(Boolean)
  if (values.length)
    removeEmptyRow()
  if (values.length + rows.value.length > 50) {
    error.value = t("page.meetings.batchLimit")
    return
  }
  values.forEach(add)
  titles.value = ""
}
async function save() {
  if (!rows.value.length || rows.value.some(row => !row.title.trim()) || busy.value || props.disabled)
    return
  busy.value = true
  error.value = ""
  try {
    const result = await saveMeetingActions(props.meeting.id, requestId, props.meeting.revision, rows.value)
    rows.value = []
    requestId = crypto.randomUUID()
    emit("saved", result)
  }
  catch (e) {
    const status = (e as { response?: { status?: number } }).response?.status
    const detail = (e as { response?: { data?: { detail?: unknown } } }).response?.data?.detail
    error.value = typeof detail === "string" && detail.startsWith("Dependencies ")
      ? t("page.projectWork.dependsInvalid")
      : t(status === 409 ? "page.meetings.conflict" : "page.meetings.batchFailed")
  }
  finally { busy.value = false }
}
</script>

<template>
  <section class="action-batch" data-testid="meeting-action-batch">
    <h3 v-if="showHeading" class="text-base font-medium">
      {{ t("page.meetings.batchTitle") }}
    </h3>
    <p class="audience">{{ t("page.meetings.actionAudience") }}</p>
    <details ref="pasteArea">
      <summary>{{ t("page.meetings.pasteTitles") }}</summary>
      <n-input v-model:value="titles" class="my-2" type="textarea" :disabled="busy || disabled" :placeholder="t('page.meetings.onePerLine')" />
      <n-button size="small" :disabled="!titles.trim() || busy || disabled" @click="importTitles">
        {{ t("page.meetings.addRows") }}
      </n-button>
    </details>
    <article v-for="(row, index) in rows" :key="row.id" class="action-row" :data-testid="`meeting-action-row-${index}`">
      <div class="field">
        <div class="title-line">
          <label :for="`action-title-${row.id}`">
            <span class="number">{{ index + 1 }}</span>{{ t("page.meetings.actionTitle") }}
          </label>
          <n-button v-if="draft || rows.length > 1" text size="small" :disabled="busy || disabled" @click="removeRow(row)">
            <template #icon><icon-tabler-trash /></template>{{ t("common.delete") }}
          </n-button>
        </div>
        <n-input v-model:value="row.title" :input-props="{ 'id': `action-title-${row.id}`, 'aria-required': true }"
                 :maxlength="255" :disabled="busy || disabled" :placeholder="t('page.projectWork.titleHint')" data-testid="meeting-action-title" />
      </div>
      <div class="assignment">
        <people-picker
          :label="t('page.projectWork.assignee')" :members="eligibleMembers" :project-id="meeting.project_id"
          :exclude="collaboratorKeys(row)"
          :model-value="assigneeKey(row)"
          :disabled="busy || disabled" @update:model-value="setAssignee(row, $event)"
        />
        <label class="field">
          {{ t("page.projectWork.end") }}
          <input :value="row.planned_end" type="date" class="action-date" :disabled="busy || disabled"
                 @input="row.planned_end = ($event.target as HTMLInputElement).value || null">
        </label>
      </div>
      <div class="field">
        <div class="plan-label">
          {{ t("page.actions.plan") }}
          <small>{{ t("page.projectWork.weekHint") }}</small>
        </div>
        <plan-picker v-model:week="row.plan_week" v-model:long-term="row.long_term" :disabled="busy || disabled" />
      </div>
      <label class="field">
        {{ t("page.projectWork.deadlineNote") }}
        <n-input v-model:value="row.deadline_note" :placeholder="t('page.projectWork.deadlineExample')" :maxlength="1000" :disabled="busy || disabled" />
      </label>
      <div class="extras">
        <action-dependencies v-model="row.dependency_ids" :row="row" :rows="rows" :project-id="meeting.project_id" :disabled="busy || disabled" />
        <details>
          <summary>{{ t("page.meetings.actionDetails") }}</summary>
          <div class="additional-fields">
            <people-picker
              :label="t('page.projectWork.collaborators')" :members="eligibleMembers" :project-id="meeting.project_id"
              :exclude="[assigneeKey(row)]"
              :model-value="collaboratorKeys(row)"
              multiple :disabled="busy || disabled" @update:model-value="setCollaborators(row, $event)"
            />
            <label class="field">
              {{ t("page.projectWork.goal") }}
              <n-input v-model:value="row.goal" type="textarea" :maxlength="20000" :disabled="busy || disabled" />
            </label>
            <label class="field">
              {{ t("page.projectWork.acceptance") }}
              <n-input v-model:value="row.acceptance" type="textarea" :maxlength="10000" :disabled="busy || disabled" />
            </label>
          </div>
        </details>
      </div>
    </article>
    <p v-if="error" class="text-sm text-red-600" role="alert">
      {{ error }}
    </p>
    <div class="batch-actions">
      <n-button :disabled="busy || disabled || rows.length >= 50" data-testid="meeting-add-action-row" @click="add()">
        <template #icon><icon-tabler-plus /></template>{{ t("page.meetings.addActionRow") }}
      </n-button>
      <div v-if="!draft" class="submit-actions">
        <n-button :disabled="busy" data-testid="meeting-cancel-items" @click="emit('cancel')">
          {{ t("common.cancel") }}
        </n-button>
        <n-button type="primary" :loading="busy" :disabled="disabled || !rows.length || rows.some(row => !row.title.trim())" data-testid="meeting-create-action" @click="save">
          {{ t("page.meetings.saveActions", { count: rows.length }) }}
        </n-button>
      </div>
    </div>
  </section>
</template>

<style scoped src="./action-fields.css"></style>

<style scoped>
.action-batch, .action-row, .field, .additional-fields {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 16px;
}
.action-batch { container-type: inline-size; margin-top: 12px; gap: 12px; }
.audience, .plan-label small { color: var(--aira-text-secondary); font-weight: 400; }
.audience { font-size: 13px; line-height: 1.6; }
summary { cursor: pointer; color: #395575; font-size: 14px; line-height: 1.6; }
summary:hover { color: #155ec6; }
.action-row {
  padding: 16px;
  border: 1px solid #dce5ef;
  border-radius: 10px;
  background: white;
  color: var(--aira-text-primary);
  font-size: 14px;
  line-height: 20px;
  font-weight: 500;
}
.field { min-width: 0; align-content: start; gap: 6px; }
.title-line, .title-line label, .plan-label, .extras, .batch-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 10px;
}
.title-line, .batch-actions { justify-content: space-between; }
.submit-actions { display:flex; gap:8px; margin-left:auto; }
.title-line .n-button { color: var(--aira-text-secondary); }
.title-line .n-button:enabled:hover { color: #bb3829; }
.number { min-width: 22px; padding: 1px 5px; text-align: center; border-radius: 6px; font-size: 13px; background: #eef4ff; color: #225fb3; }
.assignment { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: start; gap: 16px; }
.plan-label { row-gap: 2px; }
.plan-label small { font-size: 12px; }
.extras { padding-top: 12px; border-top: 1px solid #e7edf4; gap: 10px 20px; }
.extras > .dependencies-open, .extras > details[open] { flex: 1 0 100%; min-width: 0; }
.additional-fields { margin-top: 12px; }
@container (max-width: 36rem) {
  .assignment { grid-template-columns: minmax(0, 1fr); gap: 14px; }
  .action-row { padding: 12px; gap: 14px; }
  .batch-actions > .n-button { flex: 1 0 auto; }
}
@container (max-width: 26rem) {
  .submit-actions { width:100%; }
  .submit-actions .n-button { flex:1 0 auto; min-height:44px; }
  .submit-actions .n-button:last-child { flex-grow:2; }
  .batch-actions > .n-button { flex-basis:100%; }
}
</style>
