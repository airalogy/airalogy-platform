<template>
  <section :aria-label="title">
    <h3 class="mb-2 text-sm font-semibold">{{ title }}</h3>
    <div ref="list" class="section-items" :data-pinned="pinned" :data-empty="$t('projectNav.dropHere')">
      <div v-for="(item, index) in items" :key="item.id" :data-section="item.id" class="section-row">
        <span class="drag-handle" :title="$t('projectNav.drag')" aria-hidden="true"><grip-icon /></span>
        <workspace-nav-icon :name="item.id" /><span class="min-w-0 grow">{{ item.label }}</span>
        <template v-if="pinned">
          <n-button quaternary circle size="small" :disabled="busy || index === 0" :aria-label="$t('projectNav.up', { name: item.label })" @click="emit('swap', item.id, items[index - 1].id)"><arrow-up-icon aria-hidden="true" /></n-button>
          <n-button quaternary circle size="small" :disabled="busy || index === items.length - 1" :aria-label="$t('projectNav.down', { name: item.label })" @click="emit('swap', item.id, items[index + 1].id)"><arrow-down-icon aria-hidden="true" /></n-button>
        </template>
        <n-button secondary size="small" :disabled="busy" :aria-label="$t(pinned ? 'projectNav.unpinName' : 'projectNav.pinName', { name: item.label })" @click="emit('place', item.id, !pinned, null)">
          {{ $t(pinned ? 'projectNav.unpin' : 'projectNav.pin') }}
        </n-button>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import type { Section } from "@/utils/projectNavigation"
import { WorkspaceNavIcon } from "@/components/common/workspace-navigation-icons"
import { useSortable } from "@airalogy/composables"
import ArrowDownIcon from "~icons/tabler/arrow-down"
import ArrowUpIcon from "~icons/tabler/arrow-up"
import GripIcon from "~icons/tabler/grip-vertical"

const props = defineProps<{ title: string, pinned: boolean, items: { id: Section, label: string }[], busy: boolean, group: string }>()
const emit = defineEmits<{ swap: [id: Section, neighbor: Section], place: [id: Section, pinned: boolean, before: Section | null] }>()
const list = ref<HTMLElement>()
const sortable = useSortable(list, () => props.items, {
  group: props.group,
  sort: props.pinned,
  disabled: props.busy,
  handle: ".drag-handle",
  draggable: "[data-section]",
  delayOnTouchOnly: true,
  delay: 180,
  touchStartThreshold: 5,
  fallbackTolerance: 4,
  ghostClass: "nav-drop-position",
  onUpdate: () => { /* Both cross-list moves and reordering update the draft in onEnd. */ },
  onEnd({ item, from, to, oldIndex, newIndex }) {
    if (oldIndex === undefined || (from === to && oldIndex === newIndex))
      return
    const id = item.dataset.section as Section
    const before = (item.nextElementSibling as HTMLElement | null)?.dataset.section as Section | undefined
    // Restore the pre-drag DOM so Vue reconciles rows in both lists by key.
    item.remove()
    from.insertBefore(item, from.children[oldIndex] ?? null)
    if (!props.busy)
      emit("place", id, to.dataset.pinned === "true", before ?? null)
  },
})
watch(() => props.busy, busy => sortable.option("disabled", busy))
</script>

<style scoped>
.section-items { min-height: 56px; max-height: min(49dvh, 420px); overflow-y: auto; border: 1px solid var(--n-border-color); border-radius: 8px; }
.section-items:empty::after { content: attr(data-empty); display: block; padding: 14px; opacity: .65; }
.section-row { display: flex; align-items: center; gap: 3px; min-height: 44px; padding: 3px 5px; border-bottom: 1px solid var(--n-border-color); }
.section-row:last-child { border-bottom: 0; }
.drag-handle { display: grid; place-items: center; width: 25px; min-height: 35px; flex: none; opacity: .65; cursor: grab; touch-action: none; user-select: none; }
.drag-handle:active { cursor: grabbing; }
.nav-drop-position { outline: 2px dashed #4287d7; outline-offset: -2px; background: rgba(70, 140, 230, .13); }
@media (max-width: 650px) {
  .section-items { max-height: 22dvh; }
}
</style>
