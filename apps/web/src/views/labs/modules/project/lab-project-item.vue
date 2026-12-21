<template>
  <div class="lab-project flex items-center gap-2">
    <div class="min-w-0 flex-1" :class="{ 'max-w-22': props.isCompact }">
      <router-link :to="projectRoute.project" class="project-name aira-type-item-title hover:router-link">
        {{ display.name }}
      </router-link>
      <div v-if="props.type === 'lab' && !props.item.organization_reader" class="relative flex flex-wrap items-center">
        <project-icon-compact />
        <span class="relative w-fit">
          <router-link :to="projectRoute.project" class="ml-4px mr-10px !hover:router-link">
            {{ display.count.protocols }}
          </router-link>
        </span>
        <profile-icon-compact />
        <span class="relative w-fit">
          <router-link :to="projectRoute.members" class="mx-4px !hover:router-link">
            {{ display.count.members }}
          </router-link>
        </span>
      </div>
      <div v-if="summary" class="aira-type-meta mt-1">{{ summary }}</div>
      <div v-else-if="!nested && item.parent_project_name" class="aira-type-meta mt-1 break-words">
        {{ $t("page.project.settingsPage.subprojectOf", { name: item.parent_project_name }) }}
      </div>
      <div v-else-if="props.item.description" class="whitespace-pre-wrap text-sm text-gray-500">
        <n-ellipsis>
          {{ props.item.description }}
        </n-ellipsis>
      </div>
    </div>
    <span
      v-if="visibilityLabel"
      class="aira-type-status inline-flex items-center whitespace-nowrap rounded px-2 py-0.5"
      :class="visibilityClass"
    >
      {{ visibilityLabel }}
    </span>
    <slot />
  </div>
</template>

<script setup lang="ts">
import type { RouteLocationRaw } from "vue-router"
import { useProjectVisibility } from "@/composables/useProjectVisibility"
import { $t } from "@airalogy/shared/locales"

export interface IProps {
  item: Api.Project.MyProjectInfo
  type: "lab" | "group" | "project"
  isCompact?: boolean
  nested?: boolean
  summary?: string
  fetchCount?: boolean
}

interface IDisplay {
  name: string
  count: {
    members: number
    protocols: number
  }
}
const props = withDefaults(defineProps<IProps>(), {
  isCompact: true,
  fetchCount: true,
})

const display = ref<IDisplay>({
  name: props.item.name,
  count: { members: props.item.users_count || 0, protocols: props.item.protocols_count || 0 },
},
)

const projectRoute = computed<Record<"lab" | "project" | "members", RouteLocationRaw>>(() => {
  const { lab_uid: labUid, uid } = props.item

  return {
    lab: {
      name: "lab-projects",
      params: {
        labUid,
      },
    },
    members: {
      name: "project-members",
      params: {
        labUid,
        projectUid: uid,
      },
    },
    project: {
      name: "project-overview",
      params: {
        labUid,
        projectUid: uid,
      },
    },
  }
})

const { visibilityLabel, visibilityClass } = useProjectVisibility(() => props.item.type, () => props.item.organization_readable)
</script>

<style scoped>
.project-name { overflow-wrap: anywhere; }
@container (max-width: 540px) {
  .lab-project { flex-direction: column; align-items: flex-start; gap: 4px; }
  .lab-project > div { width: 100%; flex: auto; }
}
</style>
