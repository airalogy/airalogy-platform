<template>
  <ul class="project-tree" :class="{ 'project-tree--nested': parent }">
    <li v-for="{ item, children } in nodes" :key="item.id" class="project-node">
      <div
        class="project-row"
        :class="{ 'has-children': children.length, 'is-open': children.length && !closed.has(item.id) }"
        data-testid="project-row"
      >
        <button
          v-if="children.length"
          type="button" class="project-toggle"
          :aria-expanded="!closed.has(item.id)" :aria-controls="`${listId}-${item.id}`"
          :aria-label="`${$t(closed.has(item.id) ? 'common.expand' : 'common.collapse')} · ${item.name || item.uid} · ${countLabel(children.length)}`"
          :title="countLabel(children.length)" @click="toggle(item.id)"
        >
          <chevron-right aria-hidden="true" />
        </button>
        <icon-local-folder aria-hidden="true" class="project-folder" />
        <slot :item="item" :parent="parent" :summary="closed.has(item.id) && children.length ? countLabel(children.length) : undefined" />
      </div>
      <project-tree-list
        v-if="children.length" v-show="!closed.has(item.id)" :id="`${listId}-${item.id}`"
        v-slot="row" :nodes="children" :parent="item"
      >
        <slot v-bind="row" />
      </project-tree-list>
    </li>
  </ul>
</template>

<script setup lang="ts">
import type { ProjectNode } from "@/utils/project-tree"
import { $t } from "@airalogy/shared/locales"
import ChevronRight from "~icons/tabler/chevron-right"
import { useId } from "vue"

defineProps<{ nodes: ProjectNode[], parent?: Api.Project.MyProjectInfo }>()
defineSlots<{ default: (row: {
  item: Api.Project.MyProjectInfo
  parent?: Api.Project.MyProjectInfo
  summary?: string
}) => any }>()

const listId = useId()
const closed = ref(new Set<string>())
function toggle(id: string) {
  if (!closed.value.delete(id))
    closed.value.add(id)
}

function countLabel(count: number) {
  return count === 1
    ? $t("page.project.settingsPage.subprojectCountSingle", { count })
    : $t("page.project.settingsPage.subprojectCountPlural", { count })
}
</script>

<style scoped>
.project-tree {
  --toggle: 34px;
  --step: 36px;
  --branch: #cbd7e7;
  margin: 0;
  padding: 0;
  list-style: none;
  min-width: 0;
}
.project-tree:not(.project-tree--nested) { container-type: inline-size; }
.project-node { position: relative; }
.project-tree:not(.project-tree--nested) > .project-node + .project-node {
  border-block-start: 1px solid #e6ecf4;
}
.project-row {
  position: relative;
  display: flex;
  align-items: center;
  min-height: 60px;
  padding: 10px 12px 10px var(--toggle);
  border-radius: 8px;
}
.project-row:hover, .project-row:focus-within { background: #f5f8fd; }
.project-row :deep(.aira-type-status) { max-width: 100%; white-space: normal; overflow-wrap: anywhere; }
.project-folder {
  width: 34px;
  height: 34px;
  flex: none;
  margin-inline-end: 12px;
  border-radius: 8px;
}
.project-toggle {
  display: grid;
  place-items: center;
  flex: none;
  width: var(--toggle);
  height: var(--toggle);
  margin-inline-start: calc(-1 * var(--toggle));
  cursor: pointer;
  color: #566d89;
  border-radius: 7px;
  background: transparent;
  border: 0;
}
.project-toggle:hover { color: #1665cd; background: #e6efff; }
.project-toggle:focus-visible { outline: 2px solid #2166da; outline-offset: -2px; }
.project-toggle svg { width: 17px; height: 17px; }
.project-toggle[aria-expanded="true"] svg { transform: rotate(90deg); }

/* Draw each elbow to the row midpoint, including rows with wrapped titles. */
.project-tree--nested { margin-inline-start: var(--step); }
.project-row.is-open::after,
.project-tree--nested > .project-node:not(:last-child)::before,
.project-tree--nested > .project-node > .project-row::before {
  content: "";
  position: absolute;
  pointer-events: none;
  inset-inline-start: calc(var(--toggle) / 2 - var(--step));
  top: 0;
  bottom: 0;
  border-inline-start: 1px solid var(--branch);
}
.project-row.is-open::after {
  inset-inline-start: calc(var(--toggle) / 2);
  top: calc(50% + 11px);
}
.project-tree--nested > .project-node > .project-row::before {
  bottom: 50%;
  width: calc(var(--step) + var(--toggle) / 2 - 6px);
  border-end-start-radius: 6px;
  border-bottom: 1px solid var(--branch);
}
.project-tree--nested > .project-node > .project-row.has-children::before {
  width: calc(var(--step) - 12px);
}
@media (max-width: 640px) {
  .project-tree { --step: 20px; --toggle: 36px; }
  .project-row { padding-inline-end: 0; }
  .project-folder { width: 28px; height: 28px; margin-inline-end: 8px; }
}
</style>
