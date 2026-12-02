<script setup lang="ts">
import { useEventListener, useTimeoutFn } from "@vueuse/core"
import { useId } from "vue"
import { useI18n } from "vue-i18n"

defineProps<{ name: string, username?: string, original: string }>()
const { t } = useI18n()
const trigger = ref<HTMLButtonElement>()
const detailId = useId()
const hovered = ref(false)
const focused = ref(false)
const pinned = ref(false)
const open = computed(() => hovered.value || focused.value || pinned.value)
const leave = useTimeoutFn(() => {
  hovered.value = false
}, 120, { immediate: false })

function enter(event: PointerEvent) {
  if (event.pointerType === "mouse") {
    leave.stop()
    hovered.value = true
  }
}

function close() {
  hovered.value = focused.value = pinned.value = false
}
function outside(event: MouseEvent) {
  if (!trigger.value?.contains(event.target as Node))
    close()
}
useEventListener(computed(() => open.value ? window : null), "keydown", (event) => {
  if (event instanceof KeyboardEvent && event.key === "Escape")
    close()
}, { capture: true })
</script>

<template>
  <n-popover
    trigger="manual"
    placement="bottom-start"
    :show="open"
    @clickoutside="outside"
  >
    <template #trigger>
      <button
        ref="trigger"
        type="button"
        class="inline-flex items-center gap-1 align-baseline text-primary font-semibold"
        :aria-label="t('page.meetingSpace.linkedSpeaker', { name })"
        :aria-expanded="open"
        :aria-describedby="open ? detailId : undefined"
        @focus="focused = !!trigger?.matches(':focus-visible')"
        @blur="close"
        @pointerenter="enter"
        @pointerleave="leave.start()"
        @keydown.esc.stop="close"
        @click="pinned ? close() : pinned = true"
      >
        <span>{{ name }}</span><icon-tabler-link aria-hidden="true" class="text-xs" />
      </button>
    </template>
    <div :id="detailId" role="tooltip" class="max-w-64 break-words" @pointerenter="enter" @pointerleave="leave.start()">
      <div class="aira-type-meta">
        {{ t("page.meetingSpace.linkedAccount") }}
      </div>
      <strong>{{ name }}</strong> <bdi v-if="username">@{{ username }}</bdi>
      <div v-if="original && original !== name" class="aira-type-meta">
        {{ t("page.meetingSpace.speaker") }} · <bdi>{{ original }}</bdi>
      </div>
    </div>
  </n-popover>
</template>
