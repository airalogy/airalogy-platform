<script setup lang="ts">
import type { Tools } from "./tools"

const props = defineProps<{ tools: Tools }>()
const { zh } = props.tools
</script>

<template>
  <div v-if="tools.active || tools.turns.length || tools.recent" class="tool-context">
    <span v-if="tools.active">
      {{ tools.active === "protocol-draft" ? zh("起草协议", "Draft protocol") : tools.active === "research-task-draft" ? zh("科研任务", "Research task") : zh("活动与回顾", "Activity & review") }}
    </span>
    <button v-if="tools.busy && !tools.creating" type="button" @click="tools.stop">
      {{ zh("停止", "Stop") }}
    </button>
    <button v-else-if="!tools.creating && !tools.draft" type="button" data-testid="aira-tools-close" @click="tools.reset">
      {{ zh("返回对话", "Back to chat") }} <icon-tabler-x />
    </button>
  </div>
</template>

<style scoped>
.tool-context { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 8px; font-size: 13px; color: #3d5982; padding: 6px 4px }
button { display: flex; align-items: center; gap: 4px; margin-inline-start: auto; color: #1559bf; min-height: 30px }
</style>
