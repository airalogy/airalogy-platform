<template>
  <project-tree-list v-slot="{ item, parent, summary }" :nodes="nodes" class="project-list">
    <list-project-item
      :item="item" :is-compact="false" :parent="parent" :summary="summary"
      class="min-w-0 flex-1"
    />
    <div v-if="showPin || props.showActions" class="ml-2 flex shrink-0 items-center gap-2" :class="{ 'pin-column': showPin }">
      <edit-button v-if="props.showActions && !item.organization_reader" :item="item" type="lab" />
      <n-tooltip v-if="showPin && !item.organization_reader" placement="top">
        <template #trigger>
          <n-button
            quaternary circle class="pin-action"
            :aria-label="`${$t(isPinned(item) ? 'sidebar.unpin' : 'sidebar.pin')} · ${item.name || item.uid}`"
            :aria-pressed="isPinned(item)" :loading="isPinning(item)"
            @click.stop="handleTogglePin(item, $event)"
          >
            <n-icon :component="PinnedIcon" :size="17" :color="isPinned(item) ? '#1665cd' : '#70839c'" />
          </n-button>
        </template>
        {{ isPinned(item) ? $t("sidebar.unpin") : $t("sidebar.pin") }}
      </n-tooltip>
    </div>
  </project-tree-list>
</template>

<script setup lang="ts">
import ProjectTreeList from "@/components/common/project-tree-list.vue"
import { ProjectType } from "@/enum"
import { type PinnedItem, PinnedResourceType } from "@/service/api/pinned-items"
import { buildProjectTree } from "@/utils/project-tree"
import { $t } from "@airalogy/shared/locales"
import PinnedIcon from "~icons/tabler/pinned"

defineOptions({ name: "ProjectList" })

const props = withDefaults(defineProps<IProps>(), {
  list: () => [],
  showActions: false,
  showPrivate: true,
})

const emits = defineEmits<{
  (ev: "togglePin", payload: { resourceType: PinnedResourceType, resourceId: string }): void
}>()

interface IProps {
  list: Api.Project.MyProjectInfo[]
  showActions?: boolean
  showPrivate?: boolean
  pinnedMap?: Map<string, PinnedItem>
  pinningKeys?: Set<string>
}

const showPin = computed(() => Boolean(props.pinnedMap))
const nodes = computed(() => buildProjectTree(
  props.showPrivate ? props.list : props.list.filter(item => item.type !== ProjectType.PRIVATE),
))

function getPinnedKey(item: Api.Project.MyProjectInfo) {
  return item?.id ? `${PinnedResourceType.Project}:${item.id}` : null
}

function isPinned(item: Api.Project.MyProjectInfo) {
  const key = getPinnedKey(item)
  if (!key || !props.pinnedMap) {
    return false
  }
  return props.pinnedMap.has(key)
}

function isPinning(item: Api.Project.MyProjectInfo) {
  const key = getPinnedKey(item)
  if (!key || !props.pinningKeys) {
    return false
  }
  return props.pinningKeys.has(key)
}

function handleTogglePin(item: Api.Project.MyProjectInfo, event: MouseEvent) {
  event.preventDefault()
  event.stopPropagation()
  if (!item?.id) {
    return
  }
  emits("togglePin", { resourceType: PinnedResourceType.Project, resourceId: item.id })
}
</script>

<style scoped>
.pin-column { min-width: 40px; }
.pin-action { width: 40px; height: 40px; }
@container (max-width: 540px) {
  .pin-column:empty { display: none; }
  .pin-column { margin-inline-start: 0; }
}
</style>
