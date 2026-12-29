<script setup lang="ts">
import type { ProtocolTurn, Tools } from "./tools"
import DocumentMarkdown from "@/components/common/document-markdown.vue"
import AiraCanvas from "./aira-canvas.vue"
import DraftStatus from "./draft-status.vue"

const props = defineProps<{ turn: ProtocolTurn, tools: Tools }>()
const canvas = ref(false)
watch(() => props.turn, () => {
  canvas.value = false
})
async function openEditor() {
  await props.tools.editProtocol(props.turn, true)
}
const { zh } = props.tools
const name = computed({
  get: () => props.turn.title,
  set: value => props.tools.renameProtocol(props.turn, value),
})
</script>

<template>
  <section class="tool-card" data-testid="aira-protocol-card">
    <h4>
      <icon-tabler-file-description />
      {{ zh("协议草稿", "Protocol draft") }}
      <small v-if="turn.valid">{{ zh("静态检查通过", "Static checks passed") }}</small>
    </h4>
    <draft-status v-if="turn === tools.protocol" :state="tools.storage" :disabled="tools.busy" />
    <p v-if="!turn.valid" role="alert">
      {{ turn.diagnostic || zh("未通过静态检查，请继续修改。", "Static checks incomplete. Request a revision.") }}
    </p>
    <n-input v-model:value="name" :maxlength="80" :disabled="tools.busy" :aria-label="zh('协议名称', 'Protocol name')" />
    <aira-canvas v-if="canvas && turn === tools.protocol" :doc="tools.protocolCanvas" @close="canvas = false" @save="openEditor" />
    <details>
      <summary>{{ zh("预览协议", "Preview protocol") }}</summary>
      <document-markdown :body="turn.content" format="aimd" />
    </details>
    <details>
      <summary>{{ zh("查看 AIMD 源码", "View AIMD source") }}</summary>
      <pre>{{ turn.content }}</pre>
    </details>
    <small>{{ zh("可继续对话修改。确认后在编辑器中创建草稿，不会发布。", "Keep revising in chat. Confirmation opens an unpublished draft in the editor.") }}</small>
    <div class="tool-actions">
      <n-button v-if="turn === tools.protocol" size="small" type="primary" data-testid="protocol-canvas" :disabled="tools.busy" @click="canvas = true">
        {{ zh("打开画布", "Open canvas") }}
      </n-button>
      <n-button size="small" :disabled="tools.busy || !turn.valid || !name.trim()" @click="tools.editProtocol(turn)">
        {{ zh("确认并在编辑器中打开", "Confirm and open in editor") }}
      </n-button>
      <button v-if="turn === tools.protocol" type="button" :disabled="tools.busy" @click="tools.cancelDraft">
        {{ zh("取消", "Cancel") }}
      </button>
    </div>
  </section>
</template>

<style scoped>
pre { white-space:pre-wrap; overflow-wrap:anywhere; font-size:12px; padding:10px; background:#f4f7fb; border-radius:8px }
</style>
