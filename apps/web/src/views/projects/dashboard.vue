<template>
  <unit-filter />
  <loading-list-wrapper :key="JSON.stringify(scope.filter)" ref="wrapperRef" :fetcher="fetcher">
    <template #default="{ data }">
      <project-list
        :list="data"
        :pinned-map="pinnedMap"
        :pinning-keys="pinningKeys"
        @toggle-pin="handleTogglePin"
      />
    </template>
    <template #empty>
      <n-empty v-if="scope.filter" class="py-8" :description="$t('page.labs.access.unitEmpty')" />
      <div v-else class="absolute-center">
        <create-project-modal />
      </div>
    </template>
  </loading-list-wrapper>
</template>

<script setup lang="ts">
import type { FetchData, FetchPayload } from "@/components/common/loading-list-wrapper.vue"
import LoadingListWrapper from "@/components/common/loading-list-wrapper.vue"
import { useUnitWorkspace } from "@/composables/useUnitWorkspace"
import { createPinnedItem, deletePinnedItem, getPinnedItems, type PinnedItem, PinnedResourceType } from "@/service/api/pinned-items"
import { fetchProjectList } from "@/service/api/projects"
import { fetchUserProjects } from "@/service/api/users"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"
import { useClosableMessage } from "@airalogy/composables"
import CreateProjectModal from "./modules/create-project-modal.vue"
import ProjectList from "./modules/project-list.vue"
import UnitFilter from "./modules/unit-filter.vue"

defineOptions({
  name: "ProjectDashboard",
})

const wrapperRef = ref<{ reload: () => void }>()
const scope = useUnitWorkspace()
const message = useClosableMessage()
const authStore = useAuthStore()
const instanceStore = useInstanceStore()
const pinnedItems = ref<PinnedItem[]>([])
const pinnedRequest = ref<Promise<void> | null>(null)
const pinningKeys = ref(new Set<string>())

const pinnedMap = computed(() => {
  const map = new Map<string, PinnedItem>()
  pinnedItems.value.forEach((item) => {
    map.set(`${item.resource_type}:${item.resource_id}`, item)
  })
  return map
})

async function ensurePinnedItems() {
  if (!pinnedRequest.value) {
    pinnedRequest.value = (async () => {
      try {
        const { data } = await getPinnedItems()
        pinnedItems.value = data?.items || []
      }
      catch {
        pinnedItems.value = []
      }
    })()
  }
  await pinnedRequest.value
}

async function refreshPinnedList() {
  pinnedRequest.value = null
  await ensurePinnedItems()
  await wrapperRef.value?.reload()
}
onMounted(() => window.addEventListener("workspace-sidebar-pins", refreshPinnedList))
onUnmounted(() => window.removeEventListener("workspace-sidebar-pins", refreshPinnedList))

async function handleTogglePin(payload: { resourceType: PinnedResourceType, resourceId: string }) {
  const { resourceType, resourceId } = payload
  if (!resourceId) {
    return
  }
  const key = `${resourceType}:${resourceId}`
  if (pinningKeys.value.has(key)) {
    return
  }
  pinningKeys.value.add(key)
  try {
    const existing = pinnedMap.value.get(key)
    if (existing) {
      await deletePinnedItem(existing.id)
    }
    else {
      await createPinnedItem({ resource_type: resourceType, resource_id: resourceId })
    }
    await refreshPinnedList()
  }
  finally {
    pinningKeys.value.delete(key)
  }
}

function getPinnedProjects() {
  return pinnedItems.value
    .filter(item => item.resource_type === PinnedResourceType.Project && item.resource)
    .map(item => item.resource as Api.Project.MyProjectInfo)
}

async function fetcher(params: FetchPayload): Promise<FetchData> {
  const { currentPage, currentPageSize, requestId } = params
  try {
    await ensurePinnedItems()
    const pagination = { page: currentPage, pageSize: currentPageSize }
    const data = instanceStore.isSingleLab && instanceStore.lab
      ? await fetchProjectList({ ...pagination, labUid: instanceStore.lab.uid, ...scope.filter }, requestId)
      : await fetchUserProjects(authStore.userInfo.id, pagination, requestId)
    if (data) {
      const { projects, total_count } = data
      const pinnedProjects = scope.filter ? [] : getPinnedProjects()
      if (pinnedProjects.length === 0) {
        return { list: projects, total: total_count }
      }

      const pinnedIds = new Set(pinnedProjects.map(item => item.id))
      if (currentPage === 1) {
        const merged = [...pinnedProjects, ...projects.filter(item => !pinnedIds.has(item.id))]
        return { list: merged.slice(0, currentPageSize), total: total_count }
      }

      return { list: projects.filter(item => !pinnedIds.has(item.id)), total: total_count }
    }
  }
  catch (e) {
    message.error((e as Error).message)
  }
  return null
}
</script>

<style scoped lang="sass">
@use "@styles/sass/list.sass" as *
</style>
