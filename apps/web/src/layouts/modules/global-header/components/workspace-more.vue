<template>
  <section
    ref="panel" data-testid="workspace-more-panel" :aria-label="$t('common.more')" class="more-panel"
    :class="{ 'more-panel--mobile': mobile }" @keydown.esc.stop.prevent="emit('close')"
    @keydown.up.prevent="move(-1)" @keydown.down.prevent="move(1)"
  >
    <button v-if="mobile" type="button" class="more-back" :aria-label="$t('sidebar.backToNavigation')" data-testid="workspace-more-back" @click="emit('close')">
      <back-icon aria-hidden="true" />{{ $t("common.more") }}
    </button>
    <p class="more-hint">{{ $t("sidebar.navigationHint") }}</p>
    <button v-if="error === 'load'" type="button" class="more-error" @click="emit('retry')">{{ $t("sidebar.navigationRetry") }}</button>
    <p v-else-if="error === 'save'" role="alert" class="more-error">{{ $t("sidebar.navigationError") }}</p>
    <template v-for="(item, index) in entries" :key="item.key">
      <template v-if="index && item.group !== entries[index - 1].group">
        <hr>
        <p v-if="item.heading" class="more-heading">{{ item.heading }}</p>
      </template>
      <div class="more-row">
        <router-link
          :to="item.to" :aria-current="activeKey === item.key ? 'page' : undefined"
          class="more-link" @click="emit('navigate')"
        >
          <workspace-nav-icon :name="item.key" />
          <span>{{ item.label }}</span>
        </router-link>
        <button
          type="button" class="more-pin" :aria-label="pinLabel(item)" :title="pinLabel(item)"
          :aria-pressed="isPinned(item)" :aria-disabled="busy || error === 'load'"
          :data-testid="`nav-pin-${item.key}`" @click="emit('toggle', item.key)"
        >
          <pin-filled v-if="isPinned(item)" aria-hidden="true" />
          <pin-icon v-else aria-hidden="true" />
        </button>
      </div>
    </template>
  </section>
</template>

<script setup lang="ts">
import type { NavigationEntry } from "@/composables/useNavigationPins"
import { WorkspaceNavIcon } from "@/components/common/workspace-navigation-icons"
import { $t } from "@airalogy/shared/locales"
import BackIcon from "~icons/tabler/arrow-left"
import PinIcon from "~icons/tabler/pin"
import PinFilled from "~icons/tabler/pin-filled"

const props = defineProps<{
  entries: NavigationEntry[]
  pinned: NavigationEntry[]
  activeKey?: string
  mobile: boolean
  busy: boolean
  error: "load" | "save" | null
}>()
const emit = defineEmits<{ close: [], navigate: [], retry: [], toggle: [key: string] }>()
const panel = ref<HTMLElement>()
function isPinned(item: NavigationEntry) {
  return props.pinned.some(pin => pin.key === item.key)
}
function pinLabel(item: NavigationEntry) {
  return $t(isPinned(item) ? "sidebar.unpinNavigation" : "sidebar.pinNavigation", { name: item.label })
}
function move(delta: number) {
  const selector = document.activeElement?.matches(".more-pin") ? ".more-pin" : ".more-link"
  const targets = Array.from(panel.value?.querySelectorAll<HTMLElement>(selector) ?? [])
  const index = targets.findIndex(target => target === document.activeElement)
  targets[(Math.max(0, index) + delta + targets.length) % targets.length]?.focus()
}
onMounted(() => {
  panel.value?.querySelector<HTMLElement>(".more-back, .more-link")?.focus({ preventScroll: true })
})
</script>

<style scoped>
.more-panel {
  width: 268px; padding: 6px; max-height: calc(100dvh - 32px); overflow-y: auto; overscroll-behavior: contain;
  font-size: 14px; color: #354962; box-sizing: border-box; scrollbar-width: thin;
}
.more-heading, .more-hint { font-size: 12px; color: #5f718b; line-height: 18px; margin: 6px 10px; }
.more-heading { font-weight: 600; }
hr { height: 1px; border: 0; background: #e6ebf3; margin: 6px; }
.more-row { display: flex; gap: 3px; }
.more-link, .more-back, .more-pin {
  display: flex; align-items: center; gap: 11px; padding: 0 10px; border: 0; min-height: 38px;
  font: inherit; color: inherit; cursor: pointer; text-align: left; text-decoration: none; background: none;
  border-radius: 8px;
}
.more-link { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.more-back { width: 100%; font-weight: 600; font-size: 15px; }
.more-pin { color: #627894; width: 38px; justify-content: center; border: 3px solid transparent; background-clip: padding-box; padding: 0; }
.more-pin svg, .more-back svg { width: 17px; height: 17px; }
.more-pin[aria-pressed="true"] { color: #115ed2; }
.more-pin[aria-disabled="true"] { cursor: wait; opacity: .55; }
.more-error { color: #ad3126; font-size: 13px; margin: 6px 10px; }
button.more-error { text-decoration: underline; }
.more-link[aria-current], .more-pin[aria-pressed="true"] { background-color: #e2edff; color: #115ed2; }
@media (hover: hover) {
  .more-link:hover, .more-back:hover, .more-pin[aria-disabled="false"]:hover { background-color: #edf3fd; color: #115ed2; }
}
.more-panel :focus-visible { outline: 2px solid #2163cc; outline-offset: -2px; }
.more-panel--mobile { width: 100%; max-height: none; overflow: visible; padding: 0; }
.more-panel--mobile :is(.more-link, .more-pin, .more-back) { min-height: 46px; }
.more-panel--mobile .more-pin { width: 46px; }
</style>
