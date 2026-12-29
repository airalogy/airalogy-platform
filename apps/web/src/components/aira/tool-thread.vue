<script setup lang="ts">
import type { Tools } from "./tools"
import AiraActivityCard from "./aira-activity-card.vue"
import ProtocolCard from "./aira-protocol-card.vue"
import TaskCard from "./task-card.vue"

const props = defineProps<{ tools: Tools }>()
const { zh } = props.tools
const thread = ref<HTMLElement>()
watch(() => [props.tools.turns.at(-1), props.tools.pending, props.tools.recent, props.tools.error, props.tools.waiting], () => {
  nextTick(() => thread.value?.lastElementChild?.scrollIntoView({ block: "nearest" }))
}, { flush: "post" })
</script>

<template>
  <section ref="thread" class="tool-stream" data-testid="aira-tool-thread">
    <article v-for="(turn, i) in tools.turns" :key="i + turn.kind + ('window' in turn ? JSON.stringify(turn.window) : '')">
      <p v-if="'question' in turn" class="question">
        {{ turn.question }}
      </p>
      <p v-if="turn.kind === 'unavailable'" role="status">
        {{ zh("来源或权限已变化，请重新查询。", "Sources or permissions changed. Run a new query.") }}
      </p>
      <protocol-card v-else-if="turn.kind === 'protocol-draft'" :turn="turn" :tools="tools" />
      <task-card v-else-if="turn.kind === 'draft'" :draft="turn" :tools="tools" />
      <div v-else-if="turn.kind === 'research-task-draft'" class="tool-card" data-testid="aira-task-created">
        <h4><icon-tabler-circle-check /> {{ zh("已创建科研任务", "Research task created") }}</h4>
        <router-link :to="{ name: 'research-task-detail', params: { taskId: turn.task_id } }">
          {{ turn.title }} →
        </router-link>
      </div>
      <aira-activity-card v-else :turn="turn" :tools="tools" />
    </article>
    <div v-if="tools.pending || tools.status || tools.error || tools.warning" class="feedback">
      <p v-if="tools.pending" class="question">
        {{ tools.pending }}
      </p>
      <div v-if="tools.status" class="tool-actions" role="status">
        <n-spin :size="15" /> {{ tools.status }}
        <button type="button" @click="tools.stop">
          {{ zh("停止", "Stop") }}
        </button>
      </div>
      <div v-if="tools.error" class="tool-actions" role="alert">
        {{ tools.error }} <button type="button" @click="tools.retry">
          {{ zh("重试", "Retry") }}
        </button>
      </div>
      <p v-if="tools.warning" role="alert">
        {{ tools.warning }}
      </p>
      <template v-if="tools.waiting">
        <p v-if="tools.active === 'protocol-draft'">
          {{ zh("你想起草什么协议？请描述目的、操作步骤和需要记录的内容。", "What should the protocol cover? Describe the goal, steps and fields to record.") }}
        </p>
        <template v-else-if="tools.active === 'research-task-draft'">
          <label v-if="!tools.scope.project">
            {{ zh("这项任务属于哪个项目？", "Which project is this task for?") }}
            <select :value="tools.selectedProject" data-testid="aira-task-project" @change="tools.selectScope('project', $event)">
              <option value="" disabled>{{ zh("选择项目", "Choose project") }}</option>
              <option v-for="p in tools.projects" :key="p.value" :value="p.value">{{ p.label }}</option>
            </select>
          </label>
          <p v-if="tools.scope.project || tools.selectedProject">
            {{ zh("你想研究什么？可以告诉我有哪些输入数据、希望得到什么结果。", "What would you like to investigate? Describe the inputs and expected outcome.") }}
          </p>
        </template>
        <label v-else>
          {{ zh("想查看哪个组织的活动？", "Which organization should I use?") }}
          <select :value="tools.selectedLab" data-testid="aira-lab" @change="tools.selectScope('lab', $event)">
            <option value="" disabled>{{ zh("选择组织", "Choose organization") }}</option>
            <option v-for="o in tools.organizations" :key="o.id" :value="o.id">{{ o.name }}</option>
          </select>
        </label>
      </template>
    </div>
    <div v-if="tools.recent" class="tool-card">
      <h4>{{ zh("最近的工具对话", "Recent tool conversations") }}</h4>
      <p v-if="!tools.entries.length">
        {{ zh("暂无记录", "No history yet") }}
      </p>
      <button v-for="entry in tools.entries" :key="entry.id" class="entry" type="button" :disabled="tools.busy" @click="tools.restore(entry.id)">
        {{ tools.label(entry.kind) }} <small>{{ new Date(entry.updated).toLocaleString() }}</small>
      </button>
    </div>
  </section>
</template>

<style scoped>
.tool-stream { font-size: 14px; line-height: 1.6; min-width: 0; overflow-wrap: anywhere }
.tool-stream article, .feedback { margin-block: 12px }
.question { margin: 12px 0 12px auto; padding: 9px 14px; width: fit-content; max-width: 90%; background: #edf4ff; color: #14376c; border-radius: 16px 16px 4px 16px; white-space: pre-wrap }
.tool-stream :deep(.tool-card) { display: flex; flex-direction: column; gap: 10px; border: 1px solid #dce6f4; border-radius: 14px; padding: clamp(10px, 3%, 18px); text-align: start; min-width: 0 }
.tool-stream :deep(.tool-card h4) { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: 0; font-size: 15px }
.tool-stream :deep(.tool-card h4 svg) { color: #2263c6 }
.tool-stream :deep(.tool-card p), .tool-stream :deep(small) { font-weight: normal; margin: 0; font-size: 13px; color: #526885 }
.tool-stream :deep(.tool-actions) { display: flex; gap: 6px 12px; align-items: center; flex-wrap: wrap }
.tool-stream :deep(.tool-actions button:not(.n-button)), .entry, .tool-stream :deep(a) { color: #175bbd; font-size: 13px; min-height: 30px; display: inline-flex; align-items: center; gap: 6px }
.tool-stream :deep(button:disabled) { opacity: 0.55; cursor: default }
.tool-stream :deep(summary) { cursor: pointer }
.tool-stream :deep([role="alert"]) { color: #ae391d }
.feedback select { display: block; width: 100%; padding: 8px; border: 1px solid #cbd7e8; border-radius: 8px; background: transparent; color: inherit; margin-block: 8px }
.entry { text-align: start; justify-content: space-between; flex-wrap: wrap }
</style>
