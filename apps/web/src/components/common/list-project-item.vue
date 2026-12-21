<template>
  <div class="flex items-center">
    <template v-if="display && (instanceStore.isSingleLab || labName)">
      <div v-if="props.isCompact" class="ml-2 min-w-0 flex flex-1 flex-col gap-1">
        <div class="min-w-0 flex items-center gap-2">
          <router-link
            :to="{
              name: 'project-overview',
              params: { projectUid: display.project.uid, labUid: display.lab.uid },
            }"
            class="aira-type-item-title min-w-0 truncate hover:router-link"
            @click.stop
          >
            {{ item.name || item.uid }}
          </router-link>
          <span
            v-if="visibilityLabel"
            class="aira-type-status inline-flex items-center whitespace-nowrap rounded px-2 py-0.5"
            :class="visibilityClass"
          >
            {{ visibilityLabel }}
          </span>
        </div>
        <div v-if="!instanceStore.isSingleLab" class="aira-type-meta min-w-0">
          <router-link
            v-if="display.lab.uid && !instanceStore.isSingleLab"
            :to="{ name: 'lab-projects', params: { labUid: display.lab.uid } }"
            class="block truncate hover:router-link"
            @click.stop
          >
            {{ labName }}
          </router-link>
          <span v-else class="block truncate">
            {{ labName }}
          </span>
        </div>
      </div>
      <div v-else class="lab-project-line min-w-0 flex flex-1 items-center gap-x-3 gap-y-1">
        <div class="lab-project-text min-w-0 flex flex-1 flex-wrap items-baseline gap-x-1 gap-y-0.5">
          <router-link
            v-if="display.lab.uid && !instanceStore.isSingleLab"
            :to="{ name: 'lab-projects', params: { labUid: display.lab.uid } }"
            class="aira-type-meta break-words hover:router-link"
            @click.stop
          >
            {{ labName }}
          </router-link>
          <span v-else-if="!instanceStore.isSingleLab" class="aira-type-meta break-words">
            {{ labName }}
          </span>
          <span v-if="!instanceStore.isSingleLab" class="aira-type-meta aira-text-subtle select-none">/</span>
          <router-link
            :to="{
              name: 'project-overview',
              params: { projectUid: display.project.uid, labUid: display.lab.uid },
            }"
            class="aira-type-item-title break-words hover:router-link"
            @click.stop
          >
            {{ item.name || item.uid }}
          </router-link>
          <span v-if="summary" class="aira-type-meta">· {{ summary }}</span>
          <span v-if="showUnit" class="aira-type-meta w-full truncate" :title="unitScope.label(item.responsible_unit_id)">
            {{ unitScope.displayLabel(item.responsible_unit_id) }}
          </span>
        </div>
        <span
          v-if="visibilityLabel"
          class="aira-type-status inline-flex items-center self-center whitespace-nowrap rounded px-2 py-0.5"
          :class="visibilityClass"
        >
          {{ visibilityLabel }}
        </span>
      </div>
    </template>
    <n-skeleton v-else width="100%" />
  </div>
</template>

<script setup lang="ts">
import { useLoading } from "@/composables"
import { useProjectVisibility } from "@/composables/useProjectVisibility"
import { useUnitWorkspace } from "@/composables/useUnitWorkspace"
import { memoizedGetLabInfo } from "@/service/api/labs"
import { useInstanceStore } from "@/store/modules/instance"

defineOptions({ name: "ListProjectItem" })

const props = withDefaults(defineProps<IProps>(), {
  isCompact: true,
})
const unitScope = useUnitWorkspace()
const instanceStore = useInstanceStore()
export interface IProps {
  item: Api.Project.MyProjectInfo
  isCompact?: boolean
  parent?: Api.Project.MyProjectInfo
  summary?: string
}

const showUnit = computed(() => {
  const { item, parent } = props
  if (!unitScope.labId || unitScope.labId !== item.lab_id)
    return false
  return parent
    ? (item.responsible_unit_id ?? null) !== (parent.responsible_unit_id ?? null)
    : !!item.responsible_unit_id
})

interface IDisplay {
  lab: { name: string, id: string, uid: string }
  project: { name: string, id: string, uid: string }
  count: {
    member: number
    project: number
  }
}
const display = computed<IDisplay | null>(() => {
  const { item } = props
  if (!item) {
    return null
  }

  const { lab_id, lab_name, id, name, lab_uid, uid } = item
  const info: IDisplay = {
    lab: { name: lab_name, id: lab_id, uid: lab_uid },
    project: { name, id, uid },
    count: { member: 0, project: 0 },
  }

  return info
})

const labName = ref<string | null>(null)

const { startLoading, endLoading } = useLoading()

const { visibilityLabel, visibilityClass } = useProjectVisibility(() => props.item.type, () => props.item.organization_readable)

onMounted(async () => {
  if (instanceStore.isSingleLab)
    return
  startLoading()
  const labId = props.item.lab_id
  if (!labId) {
    return
  }

  const info = await memoizedGetLabInfo(labId)
  endLoading()

  if (info) {
    labName.value = info.name || info.uid
  }
  else {
    labName.value = ""
  }
})

onUnmounted(() => {
  memoizedGetLabInfo.clear()
})
</script>

<style scoped>
.lab-project-text > a { min-width: 0; overflow-wrap: anywhere; }
@container (max-width: 540px) {
  .lab-project-line { flex-direction: column; align-items: flex-start; }
  .lab-project-text { width: 100%; flex: auto; }
  .lab-project-line > .aira-type-status { margin-inline-start: 0; align-self: flex-start; }
}
</style>
