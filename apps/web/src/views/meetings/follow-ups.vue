<script setup lang="ts">
import {
  type Options,
  roomOptions,
  spaceUrl,
  type Task,
  workspaceGet,
  workspaceSave,
} from "@/service/api/meeting-workspace"
import { createResearchDocumentId } from "@/utils/research-document-id"
import ActionPanel from "@/views/project-work/action-panel.vue"
import ActionStatus from "@/views/project-work/action-status.vue"
import PlanPicker from "@/views/project-work/plan-picker.vue"
import { useI18n } from "vue-i18n"

const props = defineProps<{
  id: string
  lab: string
  projects: string[]
  revision: number
  manage: boolean
  suggestions?: string[]
  personalOnly?: boolean
}>()
const { t } = useI18n()
const tr = (key: string) => t(`page.meetingSpace.${key}`)
const tasks = ref<Task[]>([])
const options = ref<Options>({ people: [], projects: [] })
const project = ref("")
const audience = ref("personal")
const assignee = ref<string | null>(null)
const readers = ref<string[]>([])
const title = ref("")
const description = ref("")
const due = ref("")
const week = ref<string | null>(null)
const long = ref(false)
const active = ref<Task>()
const busy = ref(false)
const listError = ref(false)
const optionsError = ref(false)
const saveError = ref("")
const loaded = ref(false)
const expanded = ref(false)
let key = createResearchDocumentId()
async function load() {
  listError.value = false
  loaded.value = false
  try {
    tasks.value = await workspaceGet<Task[]>(`${spaceUrl(props.id)}/actions`)
    loaded.value = true
  }
  catch {
    listError.value = true
  }
}
onMounted(load)
const optionsAttempt = ref(0)
watch(
  [() => props.lab, () => props.manage, expanded, project, optionsAttempt],
  async (_, __, cleanup) => {
    let current = true
    cleanup(() => {
      current = false
    })
    readers.value = []
    assignee.value = null
    optionsError.value = false
    options.value = { people: [], projects: [] }
    if (!expanded.value || !props.manage || !props.lab)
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
async function save() {
  if (busy.value)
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
    key = createResearchDocumentId()
    title.value = description.value = due.value = ""
    week.value = null
    long.value = false
    expanded.value = false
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
  expanded.value = true
}
defineExpose({ fromSelection })
</script>

<template>
  <section class="follow-ups space-y-3">
    <header class="tasks-head">
      <h2 class="aira-type-section-title">{{ tr("actions") }}</h2>
      <n-button v-if="manage && !expanded" size="small" @click="expanded = true">{{ tr("addTask") }}</n-button>
    </header>
    <p v-if="personalOnly" class="aira-type-meta">{{ t("page.actions.separate") }}</p>
    <action-panel v-if="active" :id="active.id" :key="active.id" :restricted="active.audience !== 'project'" @saved="load" @close="active = undefined" />
    <div v-if="listError" class="task-error" role="alert">
      {{ tr("taskListFailed") }}
      <n-button text @click="load">{{ t("common.retry") }}</n-button>
    </div>
    <p v-else-if="loaded && !tasks.length" class="aira-type-meta">{{ tr("noMeetingTasks") }}</p>
    <ul v-if="tasks.length" class="task-list">
      <li v-for="item in tasks" :key="item.id">
        <span v-if="item.work_number" class="mr-1 font-mono text-sm text-gray-500">#{{ item.work_number }}</span><router-link :to="item.href || { name: 'my-work', query: { task: item.id } }">
          {{
            item.title
          }}
        </router-link>
        <span v-if="item.assignee_name" class="task-state">{{ item.assignee_name }}</span>
        <action-status :state="item.state" />
        <span v-if="item.plan_week || item.long_term" class="task-state">{{ item.long_term ? t("page.actions.long") : t("page.actions.weekOf", { date: item.plan_week }) }}</span>
        <time v-if="item.due" :datetime="item.due">{{ t("page.myWork.due", { day: item.due }) }}</time>
        <n-button size="small" secondary type="primary" @click="active = item">{{ t("page.actions.follow") }}</n-button>
      </li>
    </ul>
    <div v-if="manage && suggestions?.length" class="flex flex-wrap items-center gap-2">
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
    <form v-if="expanded && manage" class="task-form grid gap-3" @submit.prevent="save">
      <div v-if="optionsError" role="alert">
        {{ tr("taskOptionsFailed") }}
        <n-button text @click="optionsAttempt++">{{ t("common.retry") }}</n-button>
      </div>
      <p v-if="saveError" role="alert">{{ saveError }}</p>
      <label>{{ tr("taskTitle") }}<n-input v-model:value="title" required maxlength="255" /></label>
      <label>{{ tr("taskDescription") }}<n-input v-model:value="description" type="textarea" /></label>
      <label>{{ tr("audience") }}
        <select v-model="audience"><option value="personal">{{ tr("personal") }}</option><option value="selected">{{ tr("selected") }}</option><option v-if="projects.length && !personalOnly" value="project">{{ tr("project") }}</option></select></label>
      <label v-if="projects.length">{{ tr("projectLink") }}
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
      <div>{{ t("page.actions.plan") }}<plan-picker v-model:week="week" v-model:long-term="long" :disabled="busy" /></div>
      <label>{{ tr("due") }} <input v-model="due" type="date"></label>
      <p v-if="audience === 'project'">
        {{ tr("projectAudience") }}
      </p>
      <div>
        <n-button
          attr-type="submit"
          type="primary"
          :loading="busy"
          :disabled="!title.trim() || (audience === 'project' && !project)"
        >
          {{ tr("addTask") }}
        </n-button>
        <n-button text :disabled="busy" @click="expanded = false">{{ t("common.cancel") }}</n-button>
      </div>
    </form>
  </section>
</template>

<style scoped>
.tasks-head, .task-error, .task-form > div:last-child { display: flex; flex-wrap: wrap; align-items: center; gap: .7rem; }
.tasks-head { justify-content: space-between; }
.task-error { color: var(--aira-text-secondary); }
.task-list { padding: 0; margin: 0; list-style: none; }
.task-list li { display: flex; align-items: baseline; gap: .4rem .8rem; flex-wrap: wrap; padding-block: .55rem; border-top: 1px solid var(--n-border-color, #dce3ec); }
.task-list a { flex: 1 1 12rem; overflow-wrap: anywhere; color: #2163af; }
.task-state, .task-list time { font-size: .82rem; color: var(--aira-text-secondary); }
.task-form { padding-top: .8rem; border-top: 1px solid var(--n-border-color, #dce3ec); }
.task-form label { display: grid; gap: .25rem; }
.task-form select, .task-form input[type=date] { width: 100%; min-height: 2.15rem; padding: .25rem .55rem; border: 1px solid var(--n-border-color, #ccd5df); border-radius: .3rem; }
</style>
