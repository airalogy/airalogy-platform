<template>
  <div class="min-w-0 flex flex-1 flex-col">
    <div data-testid="protocol-filters" class="protocol-filters" role="search" :aria-label="$t('page.protocol.findProtocols')">
      <n-input :value="keyword" clearable :maxlength="64" :input-props="{ 'aria-label': $t('page.protocol.findProtocols') }" :placeholder="$t('page.protocol.findProtocols')" @update:value="setSearch">
        <template #prefix>
          <search-icon aria-hidden="true" />
        </template>
      </n-input>
      <n-select data-testid="protocol-project-filter" :value="projectId" clearable filterable :options="projectOptions" :aria-label="$t('page.activityReview.project')" :placeholder="$t('page.home.workspace.allProjects')" @update:value="setProject" />
    </div>
    <loading-list-wrapper :key="filterKey" ref="wrapperRef" :fetcher="fetcher">
      <template #default="{ data }">
        <project-protocol-list
          :list="data"
          show-context
          :pinned-map="pinnedMap"
          :pinning-keys="pinningKeys"
          @toggle-pin="handleTogglePin"
        />
      </template>
      <template #empty>
        <n-empty v-if="projectId || term" :description="$t('page.protocol.noMatchingProtocols')">
          <template #extra>
            <n-button size="small" @click="clearFilters">
              {{ $t("page.projectWork.clearFilters") }}
            </n-button>
          </template>
        </n-empty>
        <div v-else class="absolute-center flex items-center gap-2">
          <import-aira-archive-modal @imported="handleImportArchive" />
          <add-protocol-modal @modal:new-protocol="handleCreateResearch" />
        </div>
      </template>
    </loading-list-wrapper>
  </div>
</template>

<script setup lang="ts">
import type { FetchData, FetchPayload } from "@/components/common/loading-list-wrapper.vue"
import type { ImportAiraArchiveResponse } from "@/service/api/project-protocols"
import type { ProtocolModels } from "@airalogy/shared/types"
import LoadingListWrapper from "@/components/common/loading-list-wrapper.vue"
import { useRouterPush } from "@/composables/useRouterPush"
import { createPinnedItem, deletePinnedItem, getPinnedItems, type PinnedItem, PinnedResourceType } from "@/service/api/pinned-items"
import { getProtocolInfo } from "@/service/api/protocol"
import { fetchUserProtocols } from "@/service/api/users"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"
import ProjectProtocolList from "@/views/project/modules/project-protocol-list.vue"
import { refDebounced } from "@vueuse/core"
import { useRouteQuery } from "@vueuse/router"
import SearchIcon from "~icons/tabler/search"
import AddProtocolModal from "./modules/add-protocol-modal.vue"
import ImportAiraArchiveModal from "./modules/import-aira-archive-modal.vue"

defineOptions({
  name: "ProtocolsMyDashboard",
})

const instanceStore = useInstanceStore()
const wrapperRef = ref<{ reload: () => void }>()
const { userInfo } = useAuthStore()
const route = useRoute()
const router = useRouter()
const searchRoute = useRouteQuery("q")
const keyword = computed(() => typeof searchRoute.value === "string" ? searchRoute.value : "")
const delayedKeyword = refDebounced(keyword, 220)
const term = computed(() => delayedKeyword.value.trim().slice(0, 64))
const projectId = computed(() => typeof route.query.project === "string" ? route.query.project : null)
const filterKey = computed(() => JSON.stringify([userInfo.id, projectId.value, term.value]))
const projects = ref<{ id: string, uid: string, name: string, lab_name: string }[]>([])
const projectOptions = computed(() => {
  const options = new Map(projects.value.map(p => [p.id, { label: p.name, value: p.id, org: p.lab_name, uid: p.uid }]))
  for (const pin of getPinnedProtocols()) {
    if (!options.has(pin.project_id))
      options.set(pin.project_id, { label: pin.project.name, value: pin.project_id, org: pin.lab.name, uid: pin.project.uid })
  }
  const qualified = new Set<string>()
  const repeated = new Set<string>()
  const names = new Set<string>()
  const duplicates = new Set<string>()
  for (const { label, org } of options.values()) {
    const full = JSON.stringify([org, label])
    if (qualified.has(full))
      repeated.add(full)
    qualified.add(full)
    if (names.has(label))
      duplicates.add(label)
    names.add(label)
  }
  return [...options.values()].map((p) => {
    let label = !instanceStore.isSingleOrganization && duplicates.has(p.label) ? `${p.org} / ${p.label}` : p.label
    if (instanceStore.isSingleOrganization ? duplicates.has(p.label) : repeated.has(JSON.stringify([p.org, p.label])))
      label += ` (${p.uid})`
    return { value: p.value, label }
  })
})
function setSearch(value: string) {
  if (route.query.page)
    void router.replace({ path: route.path, query: { ...route.query, q: value || undefined, page: undefined } })
  else
    searchRoute.value = value || null
}
function setProject(value: string | null) {
  void router.replace({ path: route.path, query: { ...route.query, project: value || undefined, page: undefined } })
}
function clearFilters() {
  void router.replace({ path: route.path, query: { ...route.query, project: undefined, q: undefined, page: undefined } })
}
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
        const items = data?.items || []
        const protocolItems = items.filter(item => item.resource_type === PinnedResourceType.Protocol)
        if (protocolItems.length > 0) {
          const results = await Promise.allSettled(
            protocolItems.map(item => getProtocolInfo(item.resource_id)),
          )
          results.forEach((result, index) => {
            if (result.status === "fulfilled" && result.value.data) {
              protocolItems[index]!.resource = result.value.data
            }
          })
        }
        pinnedItems.value = items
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

function getPinnedProtocols() {
  return pinnedItems.value
    .filter(item => item.resource_type === PinnedResourceType.Protocol && item.resource)
    .map(item => item.resource as ProtocolModels.ProjectProtocolInfo)
    .filter(item => item.lab && item.project)
}

async function fetcher(params: FetchPayload): Promise<FetchData> {
  const { currentPage, currentPageSize, requestId } = params
  const key = filterKey.value
  const name = term.value
  const project = projectId.value
  await ensurePinnedItems()
  const pins = getPinnedProtocols().filter(item =>
    (!project || item.project_id === project) && (!name || item.name.toLowerCase().includes(name.toLowerCase())),
  )
  const start = (currentPage - 1) * currentPageSize
  const visiblePins = pins.slice(start, start + currentPageSize)
  const data = await fetchUserProtocols(userInfo.id, {
    pageSize: currentPageSize,
    offset: Math.max(0, start - pins.length),
    excludeIds: pins.map(item => item.id),
    name,
    projectId: project,
    includeProjects: true,
  }, requestId)
  if (!data || key !== filterKey.value)
    return null
  projects.value = data.projects || []
  return {
    list: [...visiblePins, ...data.protocols.slice(0, currentPageSize - visiblePins.length)],
    total: data.total_count + pins.length,
  }
}

const { routerPushByKey } = useRouterPush()

async function handleCreateResearch(item: {
  id: string
  uid: string
  labUid: string
  labId: string
  projectUid: string
  name: string
}) {
  const { uid, labUid, projectUid } = item

  await routerPushByKey("protocol-info", {
    params: { labUid, projectUid, protocolUid: uid },
  })
}

async function handleImportArchive(result: ImportAiraArchiveResponse) {
  await wrapperRef.value?.reload()
  const importedProtocol = result.protocols[0]
  if (!importedProtocol) {
    return
  }

  await routerPushByKey("protocol-info", {
    params: {
      labUid: importedProtocol.lab_uid,
      projectUid: importedProtocol.project_uid,
      protocolUid: importedProtocol.uid,
    },
  })
}
</script>

<style scoped lang="sass">
@use "@styles/sass/list.sass" as *
.protocol-filters
  display: grid
  grid-template-columns: minmax(10rem, 26rem) minmax(9rem, 17rem)
  gap: .65rem
  margin-block: .9rem 1rem
  align-items: center
@media (max-width: 600px)
  .protocol-filters
    grid-template-columns: minmax(0, 1fr)
</style>
