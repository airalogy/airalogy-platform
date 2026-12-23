<template>
  <unit-filter :owned-only="section === 'report' || section === 'review' || section === 'purchase'" />
  <div v-if="scope.units.length" class="scope-bar">
    <select v-model="section" class="scope-compact" :aria-label="$t('page.labs.access.unitSelectView')" data-testid="unit-view">
      <option v-for="view in views" :key="view.id" :value="view.id">{{ view.label }}</option>
    </select>
    <div class="scope-views">
      <button
        v-for="view in views" :key="view.id" type="button" :data-testid="`unit-${view.id}`"
        :aria-pressed="section === view.id" @click="section = view.id"
      >
        {{ view.label }}
      </button>
    </div>
    <router-link v-if="scope.selected && canManageLab" class="text-primary hover:underline" :to="{ name: 'lab-access', params: { labUid: instanceStore.lab?.uid }, query: { shareUnit: scope.selected } }">
      {{ $t("page.labs.access.unitShare") }} →
    </router-link>
  </div>
  <unit-report
    v-if="section === 'report' && scope.labId" :lab-id="scope.labId"
    @open="drill"
  />
  <section v-else-if="section === 'review' && scope.labId" data-testid="unit-review-panel">
    <p v-if="scope.filter" class="aira-type-meta">{{ $t("page.labs.access.unitReportNote") }}</p>
    <activity-review
      :key="JSON.stringify([scope.labId, scope.selected, scope.descendants])"
      :fixed-unit="{ labId: scope.labId, id: scope.selected ?? undefined, label: scope.filter ? scope.label(scope.selected) : instanceStore.lab?.name || '', descendants: scope.descendants }"
    />
  </section>
  <loading-list-wrapper v-else-if="section === 'projects' || !scope.filter" :key="JSON.stringify(scope.filter)" ref="wrapperRef" :fetcher="fetcher" hide-single-page>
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
  <unit-resources v-else-if="section !== 'report' && section !== 'review'" :key="JSON.stringify([section, scope.filter])" :section="section" />
</template>

<script setup lang="ts">
import type { FetchData, FetchPayload } from "@/components/common/loading-list-wrapper.vue"
import LoadingListWrapper from "@/components/common/loading-list-wrapper.vue"
import { useSingleLabWorkspace } from "@/composables/useSingleLabWorkspace"
import { useUnitWorkspace } from "@/composables/useUnitWorkspace"
import { $t } from "@/locales"
import { createPinnedItem, deletePinnedItem, getPinnedItems, type PinnedItem, PinnedResourceType } from "@/service/api/pinned-items"
import { fetchProjectList } from "@/service/api/projects"
import { fetchResourceCapabilities } from "@/service/api/resources"
import { fetchUserProjects } from "@/service/api/users"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"
import { useOrganizationModules } from "@/store/modules/organizationModules"
import { useClosableMessage } from "@airalogy/composables"
import CreateProjectModal from "./modules/create-project-modal.vue"
import ProjectList from "./modules/project-list.vue"
import UnitFilter from "./modules/unit-filter.vue"
import UnitReport from "./modules/unit-report.vue"
import UnitResources from "./modules/unit-resources.vue"

defineOptions({
  name: "ProjectDashboard",
})
const features = useOrganizationModules()
const ActivityReview = defineAsyncComponent(() => import("@/views/home/activity-review.vue"))
const wrapperRef = ref<{ reload: () => void }>()
const scope = useUnitWorkspace()
const message = useClosableMessage()
const authStore = useAuthStore()
const instanceStore = useInstanceStore()
const { canManageLab } = useSingleLabWorkspace()
const inventory = ref(false)
watch([() => scope.labId, () => authStore.userInfo.id, () => !!scope.filter], async ([labId, , scoped], _, cleanup) => {
  inventory.value = false
  if (!labId || !scoped)
    return
  let active = true
  cleanup(() => {
    active = false
  })
  try {
    const result = await fetchResourceCapabilities(labId)
    if (active)
      inventory.value = result.capabilities.includes("inventory.read")
  }
  catch { /* Resource access is optional. */ }
}, { immediate: true })
const views = computed(() => [
  { id: "projects", label: $t("page.labs.access.unitProjects") },
  ...scope.filter
    ? [
        { id: "knowledge" as const, label: $t("page.labs.access.unitKnowledge") },
        ...features.enabled("meetings") ? [{ id: "meetings" as const, label: $t("page.labs.access.unitMeetings") }] : [],
        ...inventory.value && features.enabled("inventory") ? [{ id: "inventory" as const, label: $t("page.labs.access.unitStock") }] : [],
        ...features.enabled("procurement") ? [{ id: "purchase" as const, label: $t("page.workPlanning.purchase") }] : [],
      ]
    : [],
  { id: "report", label: $t(scope.filter ? "page.labs.access.unitReport" : "page.labs.access.unitOverview") },
  { id: "review", label: $t("page.labs.access.unitReview") },
] as const)
const section = ref<typeof views.value[number]["id"]>("projects")
watch(views, (items) => {
  if (!items.some(item => item.id === section.value))
    section.value = "projects"
})
const router = useRouter()
function drill(unit: number) {
  scope.select(unit)
  void router.replace({ name: "project-dashboard", query: { unit } })
}
watch(() => scope.selected, () => {
  if (section.value !== "report" && section.value !== "review")
    section.value = "projects"
})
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

<style scoped>
.scope-bar { display: flex; justify-content: space-between; gap: 10px 16px; align-items: center; flex-wrap: wrap; margin-bottom: 14px; }
.scope-views { display: flex; flex-wrap: wrap; gap: 5px; }
.scope-views button { border-radius: 8px; color: #435878; padding: 8px 12px; min-height: 40px; }
.scope-views button[aria-pressed=true] { background: #e5efff; color: #1655ad; font-weight: 600; }
.scope-views button:hover { background: #f0f5ff; }
.scope-views button:focus-visible { outline: 2px solid #2563eb; }
.scope-compact { display: none; }
@media (max-width: 639px) {
  .scope-views { display: none; }
  .scope-compact { display: block; min-height: 42px; padding: 0 12px; color: #164f9c; font-weight: 600; background: #edf4ff; border-radius: 8px; max-width: 100%; }
}
</style>
