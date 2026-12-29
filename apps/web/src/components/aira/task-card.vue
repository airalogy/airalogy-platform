<script setup lang="ts">
import type { ResearchTaskDraft, ResearchTaskPreview } from "@/service/api/research-tasks"
import type { TaskDraft, Tools } from "./tools"
import { createResearchTask, previewResearchTask } from "@/service/api/research-tasks"
import DraftStatus from "./draft-status.vue"

const props = defineProps<{ draft: TaskDraft, tools: Tools }>()
const { zh } = props.tools
const preview = shallowRef<{ data: ResearchTaskPreview, payload: ResearchTaskDraft }>()
const failure = ref("")
const uncertain = ref(false)
const stage = ref<"preview" | "create">()
const lines = (value: string) => value.split("\n").map(s => s.trim()).filter(Boolean)
const ready = computed(() => props.draft.title.trim() && props.draft.goal.trim() && lines(props.draft.criteria).length)
watch(() => props.draft, () => {
  preview.value = undefined
  failure.value = ""
}, { deep: true })

async function proceed() {
  if (props.tools.busy || uncertain.value || !ready.value)
    return
  const draft = props.draft
  const checked = preview.value
  props.tools.setCreating(true)
  stage.value = checked ? "create" : "preview"
  failure.value = ""
  try {
    if (!checked) {
      // Chat creates assisted tasks only. Never bind model-recommended executors or budgets implicitly.
      const payload: ResearchTaskDraft = {
        project_id: draft.project_id,
        title: draft.title.trim(),
        goal: draft.goal.trim(),
        success_criteria: lines(draft.criteria),
        stop_conditions: lines(draft.stops),
        autonomy_level: "assisted",
        protocol_ids: [],
        tool_keys: [],
        knowledge_ids: [],
        resource_type_ids: [],
        service_offering_ids: [],
        compute_environment_ids: [],
      }
      const data = await previewResearchTask(payload)
      if (props.tools.draft === draft && data.destination.project.id === payload.project_id)
        preview.value = { data, payload }
      return
    }
    if (!await props.tools.storage.flush() || props.tools.draft !== draft)
      return
    const task = await createResearchTask({ ...checked.payload, preview_digest: checked.data.preview_digest })
    if (props.tools.draft === draft)
      await props.tools.created({ kind: "research-task-draft", task_id: task.id, title: task.title })
  }
  catch (err) {
    const status = (err as { response?: { status?: number } }).response?.status
    uncertain.value = !!checked && (!status || status >= 500)
    preview.value = undefined
    failure.value = uncertain.value
      ? zh("无法确认创建结果。请先查看任务列表，避免重复创建。", "Creation could not be confirmed. Check the task list before trying again.")
      : zh("请检查内容和项目权限，再重新预览。", "Check the fields and project access, then preview again.")
  }
  finally {
    props.tools.setCreating(false)
    stage.value = undefined
  }
}
</script>

<template>
  <section class="tool-card" data-testid="aira-task-card">
    <h4><icon-tabler-flask /> {{ zh("科研任务草稿", "Research task draft") }}</h4>
    <draft-status :state="tools.storage" :disabled="tools.busy || uncertain" />
    <p>{{ draft.project_name }}</p>
    <fieldset :disabled="tools.busy || !!preview || uncertain">
      <label>{{ zh("任务名称", "Task name") }}<input :value="draft.title" maxlength="255" @input="tools.editDraft('title', $event)"></label>
      <label>{{ zh("研究目标与输入数据", "Goal and input data") }}<textarea :value="draft.goal" rows="4" maxlength="20000" @input="tools.editDraft('goal', $event)" /></label>
      <label>{{ zh("预期成果（每行一项）", "Expected outcomes (one per line)") }}<textarea :value="draft.criteria" rows="3" @input="tools.editDraft('criteria', $event)" /></label>
      <label>{{ zh("停止条件（每行一项）", "Stop conditions (one per line)") }}<textarea :value="draft.stops" rows="2" @input="tools.editDraft('stops', $event)" /></label>
    </fieldset>
    <details v-if="draft.warnings?.length">
      <summary>{{ zh("待核实的假设与提示", "Assumptions and notes") }}</summary>
      <p v-for="(item, i) in draft.warnings" :key="i">
        {{ item }}
      </p>
    </details>
    <p>{{ zh("仅创建辅助模式任务。不会自动启动、绑定资源或设置预算。", "Assisted task only. No automatic launch, resource bindings or budget.") }}</p>
    <div v-if="preview" class="confirm">
      <strong>{{ preview.data.destination.lab.name }} / {{ preview.data.destination.project.name }}</strong>
      <p>{{ zh("负责人", "Owner") }} · {{ preview.data.owner.name || preview.data.owner.username }}</p>
      <p v-for="item in [...preview.data.effects, ...preview.data.warnings]" :key="item">
        {{ item }}
      </p>
    </div>
    <p v-if="failure" role="alert">
      {{ failure }}
    </p>
    <div class="tool-actions">
      <n-button size="small" :disabled="tools.busy" @click="tools.cancelDraft">
        {{ zh("取消", "Cancel") }}
      </n-button>
      <n-button v-if="preview" size="small" :disabled="tools.busy" @click="preview = undefined">
        {{ zh("修改", "Edit") }}
      </n-button>
      <router-link v-if="uncertain" :to="{ name: 'research-tasks' }">
        {{ zh("查看任务", "View tasks") }} →
      </router-link>
      <n-button v-else type="primary" size="small" :disabled="tools.busy || !ready" :loading="!!stage" data-testid="aira-task-proceed" @click="proceed">
        {{ preview ? zh("确认创建", "Confirm creation") : zh("预览任务", "Preview task") }}
      </n-button>
    </div>
  </section>
</template>

<style scoped>
fieldset { display: grid; gap: 10px; margin: 0; border: 0; padding: 0; min-width: 0 }
label { display: grid; gap: 5px; font-size: 13px; min-width: 0 }
textarea, input { width: 100%; box-sizing: border-box; border: 1px solid #cbd7e8; border-radius: 8px; padding: 8px; font: inherit; resize: vertical; color: inherit; background: transparent }
.confirm { padding: 10px; border-radius: 8px; background: #ebf4ff; color: #1c477d }
</style>
