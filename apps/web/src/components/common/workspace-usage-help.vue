<script setup lang="ts">
import { useEventListener, useMediaQuery } from "@vueuse/core"
import HelpIcon from "~icons/tabler/help"
import { computed, ref, useId } from "vue"

const props = defineProps<{ topic: "project" | "resources" }>()
const guides = {
  project: {
    title: "page.workspaceHelp.project",
    entries: [
      ["page.documentUx.documents", "page.workspaceHelp.documents"],
      ["page.knowledge.literature", "page.workspaceHelp.literature"],
      ["page.researchDocuments.materials", "page.workspaceHelp.materials"],
      ["page.knowledge.title", "page.workspaceHelp.knowledge"],
    ],
  },
  resources: {
    title: "page.workspaceHelp.library",
    entries: [
      ["page.resourceLibrary.resources", "page.workspaceHelp.resources"],
      ["page.resourceLibrary.inventory", "page.workspaceHelp.inventory"],
    ],
  },
} as const

const guide = computed(() => guides[props.topic])
const canHover = useMediaQuery("(any-hover: hover)")
const id = useId()
const trigger = ref<HTMLButtonElement | null>(null)
const hovered = ref(false)
const focused = ref(false)
const pinned = ref(false)
const open = computed(() => hovered.value || focused.value || pinned.value)

function dismiss() {
  hovered.value = false
  focused.value = false
  pinned.value = false
}
function onOutside(event: MouseEvent) {
  if (!trigger.value?.contains(event.target as Node))
    dismiss()
}
function toggle() {
  if (pinned.value)
    dismiss()
  else
    pinned.value = true
}
useEventListener("keydown", (event) => {
  if (open.value && event.key === "Escape")
    dismiss()
})
</script>

<template>
  <n-popover
    :show="open" :trigger="canHover ? 'hover' : 'manual'" placement="bottom-end"
    :delay="0" :duration="180" :style="{ width: 'min(22rem, calc(100vw - 32px))', boxSizing: 'border-box' }"
    @update:show="hovered = $event" @clickoutside="onOutside"
  >
    <template #trigger>
      <button
        ref="trigger" type="button" class="workspace-help-trigger" :aria-label="$t(guide.title)"
        :aria-expanded="open" :aria-describedby="open ? id : undefined"
        @focus="focused = true" @blur="dismiss" @click="toggle"
      >
        <help-icon aria-hidden="true" focusable="false" />
      </button>
    </template>
    <div :id="id" role="tooltip" class="workspace-help-content">
      <strong>{{ $t(guide.title) }}</strong>
      <dl>
        <div v-for="[label, description] in guide.entries" :key="label">
          <dt>{{ $t(label) }}</dt>
          <dd>{{ $t(description) }}</dd>
        </div>
      </dl>
    </div>
  </n-popover>
</template>

<style scoped>
.workspace-help-trigger {
  display: inline-flex;
  width: 32px;
  height: 32px;
  flex: none;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: #50637a;
  cursor: pointer;
}
.workspace-help-trigger svg { width: 18px; height: 18px; }
.workspace-help-trigger:hover, .workspace-help-trigger[aria-expanded="true"] { background: #edf5ff; color: #165bb7; }
.workspace-help-trigger:focus-visible { outline: 2px solid #165bb7; outline-offset: -2px; }
.workspace-help-content { line-height: 1.5; white-space: normal; }
.workspace-help-content dl { display: grid; gap: 8px; margin: 8px 0 0; }
.workspace-help-content dt { font-weight: 600; }
.workspace-help-content dd { margin: 0; }
@media (pointer: coarse) {
  .workspace-help-trigger { width: 44px; height: 44px; }
}
</style>
