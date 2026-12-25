<script setup lang="ts">
import type { Meeting, MeetingMember } from "@/service/api/meetings"
import type { ProjectPerson } from "@/service/api/project-people"
import type { ProjectWork } from "@/service/api/project-work"
import {
  type Options,
  roomOptions,
  spaceUrl,
  type Task,
  workspaceGet,
  workspaceSave,
} from "@/service/api/meeting-workspace"
import { useOrganizationModules } from "@/store/modules/organizationModules"
import { createResearchDocumentId } from "@/utils/research-document-id"
import PlanPicker from "@/views/project-work/plan-picker.vue"
import { useDiscardNewWork } from "@/views/project-work/useDiscardNewWork"
import ChevronIcon from "~icons/tabler/chevron-down"
import PlusIcon from "~icons/tabler/plus"
import { useI18n } from "vue-i18n"
import MeetingActionList from "./meeting-action-list.vue"

const props = defineProps<{
  id: string
  lab: string
  projects: string[]
  revision: number
  manage: boolean
  suggestions?: string[]
  meeting?: Meeting
  members?: MeetingMember[]
  people?: ProjectPerson[]
  editing?: boolean
  disabled?: boolean
  batchDirty?: boolean
  batchSaving?: boolean
}>()
const emit = defineEmits<{ saved: [item: ProjectWork], link: [], openBatch: [], discardBatch: [], privateDirty: [value: boolean] }>()
const features = useOrganizationModules()
const { t } = useI18n()
const tr = (key: string) => t(`page.meetingSpace.${key}`)
const tasks = ref<Task[]>([])
const visibleTasks = computed(() => tasks.value.filter(task => task.audience !== "project" || features.enabled("work")))
const options = ref<Options>({ people: [], projects: [] })
const project = ref(props.meeting?.project_id || "")
const canBatch = computed(() => Boolean(features.enabled("work") && props.meeting?.can_comment && props.meeting.can_create_work))
const canPrivate = computed(() => props.manage && !props.editing)
const audience = ref(canBatch.value ? "project" : "personal")
const mode = ref("")
const expanded = computed(() => mode.value === "create")
const batch = computed(() => canBatch.value && audience.value === "project")
const menu = computed(() => {
  const items = []
  if (canBatch.value || canPrivate.value)
    items.push({ key: "create", label: t("page.meetings.newItem") })
  if (props.meeting?.can_comment && features.enabled("work"))
    items.push({ key: "link", label: t("page.meetings.linkExisting") })
  if (canBatch.value && !props.editing)
    items.push({ key: "previous", label: t("page.meetings.reviewPrevious") })
  return items
})
function choose(value: string) {
  mode.value = value
  if (value === "link")
    emit("link")
  if (value === "create" && batch.value)
    emit("openBatch")
}
function close() {
  mode.value = ""
}
function openProject() {
  if (canBatch.value) {
    audience.value = "project"
    mode.value = "create"
  }
}
watch([canBatch, canPrivate], () => {
  if (props.meeting && audience.value === "project" && !canBatch.value)
    audience.value = "personal"
  if (props.meeting && !canPrivate.value && !canBatch.value)
    close()
})
watch(() => features.enabled("work"), (enabled) => {
  if (!enabled && audience.value === "project")
    audience.value = "personal"
})
const assignee = ref<string | null>(null)
const readers = ref<string[]>([])
const title = ref("")
const description = ref("")
const due = ref("")
const week = ref<string | null>(null)
const long = ref(false)
const privateDirty = computed(() => Boolean(title.value.trim() || description.value.trim() || due.value || long.value || week.value || readers.value.length || assignee.value))
watch(privateDirty, value => emit("privateDirty", value))
const busy = ref(false)
const listError = ref(false)
const optionsError = ref(false)
const saveError = ref("")
const loaded = ref(false)
let sequence = 0
let key = createResearchDocumentId()
const confirmDiscard = useDiscardNewWork()
const addButton = ref<{ $el: HTMLButtonElement }>()
function resetPrivate() {
  key = createResearchDocumentId()
  title.value = description.value = due.value = saveError.value = ""
  week.value = null
  long.value = false
  readers.value = []
  assignee.value = null
  project.value = props.meeting?.project_id || ""
  audience.value = canBatch.value ? "project" : "personal"
}
async function cancelNew() {
  if (!expanded.value || busy.value || props.batchSaving)
    return
  if ((privateDirty.value || props.batchDirty) && !await confirmDiscard(true))
    return
  emit("discardBatch")
  resetPrivate()
  close()
  await nextTick()
  addButton.value?.$el.focus()
}
async function load() {
  const ticket = ++sequence
  listError.value = false
  tasks.value = []
  if (props.meeting && !props.meeting.can_read_sources) {
    loaded.value = true
    return
  }
  loaded.value = false
  try {
    const result = await workspaceGet<Task[]>(`${spaceUrl(props.id)}/actions`)
    if (ticket === sequence) {
      tasks.value = result
      loaded.value = true
    }
  }
  catch {
    if (ticket === sequence)
      listError.value = true
  }
}
watch([() => props.meeting?.can_read_sources, () => props.revision], load, { immediate: true })
const optionsAttempt = ref(0)
watch([() => props.id, () => props.lab, project, canPrivate], () => {
  readers.value = []
  assignee.value = null
})
watch(
  [() => props.id, () => props.lab, canPrivate, expanded, batch, project, optionsAttempt],
  async (_, __, cleanup) => {
    let current = true
    cleanup(() => {
      current = false
    })
    optionsError.value = false
    options.value = { people: [], projects: [] }
    if (!expanded.value || !canPrivate.value || batch.value || !props.lab)
      return
    try {
      const result = await roomOptions(props.lab, project.value)
      if (current)
        options.value = result
    }
    catch {
      if (current)
        optionsError.value = true
    }
  },
  { immediate: true },
)
const valid = computed(() => Boolean(title.value.trim()) && (audience.value !== "project" || Boolean(project.value))
  && (audience.value !== "selected" || Boolean(assignee.value || readers.value.length)))
async function save() {
  if (busy.value || batch.value || !canPrivate.value || !valid.value || props.disabled)
    return
  busy.value = true
  saveError.value = ""
  try {
    await workspaceSave(`${spaceUrl(props.id)}/actions`, "POST", {
      id: key,
      expected_revision: props.revision,
      title: title.value,
      description: description.value,
      due: due.value || null,
      plan_week: week.value,
      long_term: long.value,
      audience: audience.value,
      project_id: project.value || null,
      assignee_id: audience.value === "personal" ? null : assignee.value,
      readers: audience.value === "selected" ? readers.value : [],
    })
    resetPrivate()
    close()
    await load()
  }
  catch (e) {
    const status = (e as { response?: { status?: number } })?.response?.status
    saveError.value = tr(status === 409 ? "taskConflict" : "taskSaveFailed")
  }
  finally {
    busy.value = false
  }
}
function fromSelection(value: string) {
  title.value = value.slice(0, 255)
  audience.value = "personal"
  mode.value = "create"
}
defineExpose({ fromSelection, close, openProject })
</script>

<template>
  <section :id="meeting ? 'meeting-actions' : undefined" class="follow-ups space-y-3">
    <meeting-action-list :meeting="features.enabled('work') ? meeting : undefined" :members="members" :people="people" :tasks="visibleTasks" :loaded="loaded" @saved="emit('saved', $event)" @refresh="load">
      <template #tools>
        <n-button v-if="expanded" size="small" :disabled="busy || batchSaving" data-testid="meeting-cancel-new" @click="cancelNew">
          <template #icon><icon-tabler-x /></template>{{ t("common.cancel") }}
        </n-button>
        <n-dropdown v-else-if="menu.length > 1" trigger="click" placement="bottom-end" :options="menu" @select="choose">
          <n-button ref="addButton" size="small" type="primary" :disabled="busy || disabled" data-testid="meeting-add-item">
            <template #icon>
              <plus-icon />
            </template>{{ t("page.meetings.addItem") }}<chevron-icon class="ml-1" />
          </n-button>
        </n-dropdown>
        <n-button v-else-if="menu.length" ref="addButton" type="primary" size="small" :disabled="busy || disabled" data-testid="meeting-add-item" @click="choose(menu[0].key)">
          <template #icon>
            <plus-icon />
          </template>{{ menu[0].key === 'create' ? t('page.meetings.addItem') : menu[0].label }}
        </n-button>
      </template>
      <div v-if="listError" class="task-error" role="alert">
        {{ tr("taskListFailed") }}
        <n-button text @click="load">
          {{ t("common.retry") }}
        </n-button>
      </div>
      <div v-if="canPrivate && suggestions?.length" class="flex flex-wrap items-center gap-2">
        {{ tr("draftTasks") }}
        <n-button
          v-for="suggestion in suggestions"
          :key="suggestion"
          size="small"
          @click="fromSelection(suggestion)"
        >
          {{ suggestion }}
        </n-button>
      </div>
      <div v-show="mode" class="composer">
        <header class="tasks-head">
          <label v-if="expanded" class="visibility">{{ tr("audience") }}
            <select v-model="audience" :disabled="busy || batchSaving" data-testid="item-visibility" @change="batch && emit('openBatch')">
              <option v-if="canBatch || (!meeting && projects.length && features.enabled('work'))" value="project">{{ tr("project") }}</option>
              <option v-if="canPrivate" value="selected">{{ tr("selected") }}</option>
              <option v-if="canPrivate" value="personal">{{ tr("personal") }}</option>
            </select>
          </label>
          <strong v-else>{{ menu.find(item => item.key === mode)?.label }}</strong>
          <n-button v-if="!expanded" size="small" text :disabled="busy" @click="close">
            {{ t("common.collapse") }}
          </n-button>
        </header>
        <div v-show="expanded && batch">
          <slot name="project" :cancel="cancelNew" />
        </div>
        <slot v-if="mode === 'link'" name="link" />
        <slot v-if="mode === 'previous'" name="previous" />
        <form v-if="expanded && canPrivate && !batch" class="task-form grid gap-3" @submit.prevent="save">
          <p v-if="audience === 'selected'" class="aira-type-meta">
            {{ tr("selectedHint") }}
          </p>
          <div v-if="optionsError" role="alert">
            {{ tr("taskOptionsFailed") }}
            <n-button text @click="optionsAttempt++">
              {{ t("common.retry") }}
            </n-button>
          </div>
          <p v-if="saveError" role="alert">
            {{ saveError }}
          </p>
          <label>{{ tr("taskTitle") }}<n-input v-model:value="title" required maxlength="255" data-testid="meeting-private-title" /></label>
          <label>{{ tr("taskDescription") }}<n-input v-model:value="description" type="textarea" /></label>
          <label v-if="!meeting && projects.length">{{ tr("projectLink") }}
            <select v-model="project" :required="audience === 'project'"><option value="">—</option><option
              v-for="p in options.projects.filter(p => projects.includes(p.id))"
              :key="p.id"
              :value="p.id"
            >{{ p.name }}</option></select></label>
          <label v-if="audience !== 'personal'">{{ tr("assignee")
          }}<n-select
            v-model:value="assignee"
            filterable
            clearable
            :options="options.people"
            value-field="id"
            label-field="name"
          /></label>
          <label v-if="audience === 'selected'">{{ tr("alsoRead")
          }}<n-select
            v-model:value="readers"
            multiple
            filterable
            :options="options.people"
            value-field="id"
            label-field="name"
          /></label>
          <label>{{ tr("due") }} <input v-model="due" type="date" class="action-date" :disabled="busy"></label>
          <div class="plan-field">{{ t("page.actions.plan") }}<plan-picker v-model:week="week" v-model:long-term="long" :disabled="busy" /></div>
          <p v-if="audience === 'project'">
            {{ tr("projectAudience") }}
          </p>
          <div class="justify-end">
            <n-button attr-type="button" :disabled="busy" data-testid="meeting-cancel-private" @click="cancelNew">
              {{ t("common.cancel") }}
            </n-button>
            <n-button
              attr-type="submit"
              type="primary"
              :loading="busy"
              :disabled="!valid || disabled"
            >
              {{ tr("addTask") }}
            </n-button>
          </div>
        </form>
      </div>
    </meeting-action-list>
  </section>
</template>

<style scoped src="./action-fields.css"></style>

<style scoped>
.tasks-head, .task-error, .task-form > div:last-child { display: flex; flex-wrap: wrap; align-items: center; gap: .7rem; }
.tasks-head { justify-content: space-between; }
.task-error { color: var(--aira-text-secondary); }
.composer { padding:1rem; margin-top:1rem; border:1px solid #dce6f3; border-radius:12px; background:#f8fbff; }
.visibility { display:flex; flex-wrap:wrap; align-items:center; gap:6px 10px; font-weight:500; min-width:0; }
.visibility select { background:white; max-width:100%; min-width:0; min-height:2.25rem; padding:0 .65rem; border-radius:7px; border:1px solid #cad7e7; }
.task-form { padding-top:1rem; gap:16px; grid-template-columns:minmax(0,1fr); }
@media(max-width:550px) {
  .composer { padding:.65rem; }
  .visibility { font-size:.82rem; }
  .task-form > div:last-child .n-button { flex:1 0 auto; min-height:44px; }
}
.task-form > label, .plan-field { display:grid; grid-template-columns:minmax(0,1fr); gap:6px; font-size:14px; font-weight:500; }
.task-form select { width:100%; min-width:0; min-height:3rem; padding:0 12px; border:1px solid var(--n-border-color, #ccd5df); border-radius:8px; background:white; }
</style>
