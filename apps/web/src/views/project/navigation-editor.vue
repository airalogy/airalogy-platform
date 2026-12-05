<template>
  <n-modal :show="true" preset="card" role="dialog" aria-modal="true" :aria-label="title" :title="title" :style="{ width: 'min(800px, calc(100vw - 24px))' }" :closable="!busy" :mask-closable="!busy" :close-on-esc="!busy" @update:show="emit('close')">
    <p class="mb-4 text-sm color-text-secondary">{{ $t(scope === 'personal' ? 'projectNav.personalHint' : 'projectNav.defaultHint') }}</p>
    <p class="mb-3 text-sm color-text-secondary">{{ $t('projectNav.dragHint') }}</p>
    <div class="section-list">
      <navigation-section-list v-for="group in groups" :key="String(group.pinned)" :group="dragGroup" :title="group.title" :pinned="group.pinned" :items="group.items" :busy="busy" @place="place" @swap="move" />
    </div>
    <p v-if="error" role="alert" class="mt-3 text-sm text-error">{{ error }}</p>
    <template #footer>
      <div class="flex flex-wrap items-center justify-between gap-2">
        <n-button text type="primary" :disabled="busy || draft === null" @click="draft = null">{{ $t(scope === 'personal' ? 'projectNav.resetPersonal' : 'projectNav.resetDefault') }}</n-button>
        <div class="flex gap-2">
          <n-button :disabled="busy" @click="emit('close')">{{ $t('common.cancel') }}</n-button>
          <n-button type="primary" :loading="busy" @click="emit('save', draft)">{{ $t('common.save') }}</n-button>
        </div>
      </div>
    </template>
  </n-modal>
</template>

<script setup lang="ts">
import type { Layout, Scope, Section } from "@/utils/projectNavigation"
import { $t } from "@airalogy/shared/locales"

import { useId } from "vue"
import NavigationSectionList from "./navigation-section-list.vue"

const props = defineProps<{ scope: Scope, initial: Layout, inherited: Section[], items: { id: Section, label: string }[], busy: boolean, error: string }>()
const emit = defineEmits<{ save: [layout: Layout], close: [] }>()
const dragGroup = useId()
const draft = ref<Layout>(props.initial && [...props.initial])
const ordered = computed(() => draft.value ?? props.inherited)
const title = computed(() => $t(props.scope === "personal" ? "projectNav.personal" : "projectNav.default"))
const groups = computed(() => {
  const items = new Map(props.items.map(item => [item.id, item]))
  return [
    { pinned: true, title: $t("projectNav.pinned"), items: ordered.value.flatMap(id => items.get(id) ?? []) },
    { pinned: false, title: $t("common.more"), items: props.items.filter(item => !ordered.value.includes(item.id)) },
  ]
})
function place(id: Section, pinned: boolean, before: Section | null) {
  const next = ordered.value.filter(key => key !== id)
  if (pinned) {
    const index = before === null ? -1 : next.indexOf(before)
    next.splice(index < 0 ? next.length : index, 0, id)
  }
  draft.value = next
}
function move(id: Section, neighbor: Section) {
  const next = [...ordered.value]
  const a = next.indexOf(id)
  const b = next.indexOf(neighbor)
  if (a < 0 || b < 0)
    return
  next[a] = neighbor
  next[b] = id
  draft.value = next
}
</script>

<style scoped>
.section-list { display: grid; grid-template-columns: minmax(0, 1.45fr) minmax(0, 1fr); gap: 16px; }
@media (max-width: 650px) {
  .section-list { grid-template-columns: minmax(0, 1fr); gap: 10px; }
}
</style>
