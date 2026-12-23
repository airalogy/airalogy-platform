<template>
  <global-layout>
    <content-layout v-if="tabs.length > 0" wrapper-class="organization-tabs size-full min-w-0 flex-1" :tabs="tabs" show-tab-icons :title="title" :title-icon="LabIcon">
      <template v-if="userLabRole === LabRole.OWNER || userLabRole === LabRole.MANAGER" #suffix>
        <create-lab-modal
          v-if="route.name === 'labs-my' && !instanceStore.isSingleLab" show-icon trigger="New Lab"
          @modal:new-lab="handleCreateLab"
        />
        <create-project-modal
          v-if="route.name === 'lab-projects'" :lab-info="labInfo" :show-select="false"
        />
      </template>
      <template v-if="showIcon" #title>
        <div class="mt-5 flex items-center">
          <n-avatar
            v-if="Boolean(labInfo?.logo_url)" :src="labInfo!.logo_url!" :size="40" color="transparent"
            object-fit="cover"
          />
          <lab-icon v-else />
          <template v-if="Boolean(title)">
            <h2 class="ml-5 !text-6">
              {{ title }}
            </h2>
            <lock-icon v-if="labInfo?.type === 1" class="ml-2" />
            <!-- <edit-lab-modal v-if="isManager" :item="labInfo" @modal:edit-lab="handleEditLab" /> -->
          </template>
          <n-skeleton v-else width="15em" class="ml-5" />
        </div>
        <global-description v-if="description" :description="description" />
      </template>
    </content-layout>
    <div v-else class="w-full flex-center">
      <img src="/images/project_placeholder.png" alt="" class="h-[988px] object-contain">
    </div>
  </global-layout>
</template>

<script setup lang="ts">
import type { TabPaneProps } from "naive-ui/es/tabs"
import { useOrganizationTranslation } from "@/composables/useOrganizationTranslation"
import { useRouterPush } from "@/composables/useRouterPush"
import { LabRole } from "@/enum"
import ContentLayout from "@/layouts/content-layout/index.vue"
import GlobalLayout from "@/layouts/global-layout/index.vue"
import { readOps } from "@/service/api/project-operations"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"

import { useRouteStore } from "@/store/modules/route"
import { convertDisplayname } from "@/utils/convertDisplayname"

import { singleLabManagementEntries, singleLabManagementRoutes, singleLabSharedEntries } from "@/utils/singleLabWorkspace"
import CreateProjectModal from "@/views/projects/modules/create-project-modal.vue"
import LabIcon from "../../components/icon/lab-icon.vue"
import { useLabPermissions } from "../../composables/useLabPermissions"
import { useProvideLabInfoStore } from "./hooks/useLabsInfoStore"
import CreateLabModal from "./modules/lab/create-lab-modal.vue"
// import EditLabModal from "./modules/lab/edit-lab-modal.vue"

defineOptions({
  name: "LabLayout",
})

withDefaults(defineProps<Props>(), {
  showPadding: false,
})

interface Props {
  /** Show padding for content */
  showPadding?: boolean
}

const { t: $t } = useOrganizationTranslation()
const route = useRoute()
const instanceStore = useInstanceStore()
const routerStore = useRouteStore()
const { userInfo } = useAuthStore()

const showIconRoute = ["lab-projects", "lab-knowledge", "lab-records", "lab-research-overview", "lab-finance", "lab-operations", "lab-resources", "lab-members", "lab-groups", "lab-organization", "lab-access", "lab-settings", "project-protocols", "project-records", "project-members"]
const showIcon = computed(() => typeof route.name === "string" && showIconRoute.includes(route.name))

const { routerPushByKey } = useRouterPush()
const { fetchLabInfoByUid, labInfo, userLabRole } = useProvideLabInfoStore(null)
const { canManageLab } = useLabPermissions(labInfo)
const operationsEnabled = ref(false)
const financeEnabled = ref(false)
const operationsRefresh = ref(0)
function refreshOperations() {
  operationsRefresh.value++
}
onMounted(() => window.addEventListener("operations-settings-changed", refreshOperations))
onUnmounted(() => window.removeEventListener("operations-settings-changed", refreshOperations))
watch([() => labInfo.value?.id, operationsRefresh], async ([id], _, cleanup) => {
  let current = true
  cleanup(() => {
    current = false
  })
  operationsEnabled.value = false
  financeEnabled.value = false
  if (!id)
    return
  try {
    const { can_overview, finance_enabled } = await readOps<{ can_overview: boolean, finance_enabled: boolean }>(`/organizations/${id}/access`)
    if (current) {
      operationsEnabled.value = can_overview
      financeEnabled.value = finance_enabled
    }
  }
  catch { /* Optional in existing organizations. */ }
}, { immediate: true })

const tabs = computed((): TabPaneProps[] => {
  const { name } = route
  if (instanceStore.isSingleLab) {
    const entries = singleLabManagementRoutes.has(String(name))
      ? singleLabManagementEntries(instanceStore.isStructuredLab, canManageLab.value)
      : singleLabSharedEntries
    const result: TabPaneProps[] = entries.map(entry => ({ name: entry.name, tab: $t(entry.label) }))
    if (operationsEnabled.value || name === "lab-operations")
      result.push({ name: "lab-operations", tab: $t("page.operations.overview") })
    if (financeEnabled.value)
      result.push({ name: "lab-finance", tab: $t("page.finance.title") })
    return result
  }
  if (name === "labs-my" || name === "labs-public") {
    return [
      { name: "labs-my", tab: $t("page.labs.my") },
      // { name: "labs-public", tab: $t("page.labs.public") },
    ]
  }

  if (["lab-projects", "lab-knowledge", "lab-records", "lab-research-overview", "lab-finance", "lab-operations", "lab-resources", "lab-members", "lab-groups", "lab-organization", "lab-access", "lab-settings"].includes(String(name))) {
    const list = [
      { name: "lab-projects", tab: $t("page.labs.projects") },
      ...(canManageLab.value || name === "lab-research-overview" ? [{ name: "lab-research-overview", tab: $t("page.orgResearch.title") }] : []),
      { name: "lab-knowledge", tab: $t("page.knowledge.title") },
      { name: "lab-records", tab: $t("page.recordDiary.tab") },
      { name: "lab-resources", tab: $t("page.resourceLibrary.title") },
      { name: "lab-members", tab: $t("page.labs.access.peopleAndTeams") },
    ]

    if (operationsEnabled.value || name === "lab-operations")
      list.push({ name: "lab-operations", tab: $t("page.operations.overview") })

    if (financeEnabled.value)
      list.push({ name: "lab-finance", tab: $t("page.finance.title") })

    if (instanceStore.isStructuredLab)
      list.push({ name: "lab-access", tab: $t("page.labs.access.title") })

    if (canManageLab.value) {
      list.push({ name: "lab-settings", tab: $t("page.labs.settings") })
    }

    return list
  }

  if (name === "project-protocols" || name === "project-knowledge" || name === "project-records" || name === "project-members") {
    return [
      { name: "project-protocols", tab: $t("page.project.protocols") },
      { name: "project-knowledge", tab: $t("page.knowledge.title") },
      { name: "project-records", tab: $t("page.recordDiary.tab") },
      { name: "project-members", tab: $t("page.project.members") },
    ]
  }

  if (name === "protocol-info") {
    return [
      { name: "protocol-detail", tab: $t("page.protocol.tab.protocols") },
      { name: "protocol-records", tab: $t("page.protocol.tab.logs") },
      { name: "protocol-discussions", tab: $t("page.protocol.tab.discussion") },
      { name: "protocol-settings", tab: $t("page.protocol.tab.settings") },
    ]
  }

  return []
})

const title = computed(() => {
  const { name } = route
  if (instanceStore.isSingleLab) {
    return $t(singleLabManagementRoutes.has(String(name))
      ? (canManageLab.value ? "page.singleLabWorkspace.management" : "page.singleLabWorkspace.membersAccess")
      : "page.singleLabWorkspace.shared")
  }

  if (name === "labs-my" || name === "labs-public") {
    return "Labs"
  }

  if (["lab-projects", "lab-knowledge", "lab-records", "lab-research-overview", "lab-finance", "lab-operations", "lab-resources", "lab-members", "lab-groups", "lab-organization", "lab-access", "lab-settings"].includes(String(name))) {
    const { name: labName, uid } = labInfo.value || {}

    return labName || uid || "Labs"
  }

  return "Labs"
})

const description = computed(() => {
  return instanceStore.isSingleLab ? "" : labInfo.value?.description ?? ""
})

async function handleCreateLab(item: Api.Lab.LabInfo) {
  const { id, uid } = item

  await routerPushByKey("lab-projects", { params: { labUid: uid } })
}

async function setBreadcrumbs() {
  const { setDynamicBreadcrumbs } = routerStore
  const { path, name } = route

  const { name: displayName, uid: labUid } = labInfo.value || {}
  const convertedName = await convertDisplayname(displayName)

  setDynamicBreadcrumbs([
    {
      breadcrumbLabel: labUid || "",
      key: "",
      label: labUid || "",
      routeKey: "lab" as App.Global.RouteKey,
      routePath: "/lab",
    },
  ])
}

// async function handleEditLab() {
//   const currLabInfo = await fetchLabInfoByUid(
//     route.params.labUid as string,
//     routerPushByKey.bind(null, "lab-not-found"),
//   )

//   if (!currLabInfo || !currLabInfo.users) {
//     return
//   }
//   else if (
//     currLabInfo.type === 1
//     && currLabInfo.users.findIndex(({ id }) => id === userInfo.id) === -1
//   ) {
//     labInfo.value = null
//     await routerPushByKey("no-permission")
//     return
//   }

//   await nextTick(async () => {
//     await setBreadcrumbs()
//     await reloadPage(10)
//   })
// }

onMounted(async () => {
  const { path, name } = route
  const { setDynamicBreadcrumbs } = routerStore

  if (name === "labs-my" || name === "labs-public") {
    setDynamicBreadcrumbs([])
    return
  }

  const currLabInfo = await fetchLabInfoByUid(
    route.params.labUid as string,
    routerPushByKey.bind(null, "lab-not-found"),
  )

  if (!currLabInfo || !currLabInfo.users) {
    // TODO
  }
  else if (
    currLabInfo.type === 1
    && currLabInfo.users.findIndex(({ id }) => id === userInfo.id) === -1
  ) {
    labInfo.value = null
    await routerPushByKey("no-permission")
  }
})

onUpdated(async () => {
  const { name } = route
  const { setDynamicBreadcrumbs } = routerStore

  if (name === "labs-my" || name === "labs-public") {
    setDynamicBreadcrumbs([])
    return
  }
  if (!route.params.labUid) {
    labInfo.value = null
    return
  }

  if ((labInfo.value && labInfo.value.uid !== route.params.labUid)) {
    labInfo.value = null
  }

  if (!labInfo.value) {
    await fetchLabInfoByUid(route.params.labUid as string, routerPushByKey.bind(null, "not-found"))
  }
})

watch(labInfo, async (info) => {
  if (info) {
    await setBreadcrumbs()
  }
}, { immediate: true, deep: true })

onUnmounted(() => {
  const { name } = route

  if (name === "labs-my" || name === "labs-public") {
    return
  }
  const { setDynamicBreadcrumbs } = routerStore
  setDynamicBreadcrumbs([])
})
</script>

<style scoped lang="sass">
@media (max-width: 480px)
  :deep(.organization-tabs > .n-tabs-nav .n-tabs-tab)
    font-size: 14px
    svg
      display: none
</style>
