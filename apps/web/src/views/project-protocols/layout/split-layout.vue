<template>
  <add-record-layout
    v-if="protocolInfo"
    v-model:collapsed="isCollapsed"
    v-model:split-size="splitSize"
    v-model:selected-tab="selectedTab"
    :wrapper="wrapper"
    responsive
    @update:collapsed="handleUpdateCollapsed"
  >
    <template #tabs>
      <n-tab-pane
        name="protocol-detail" class="relative" :tab="$t('common.fields')"
        display-directive="show"
        :style="{ paddingLeft: isCollapsed ? '32px' : undefined }"
      >
        <template #tab>
          <hub-protocol-menu-icon
            :selected="selectedTab === 'protocol-detail'" data-tab="protocol-detail"
            @click="handleCollapse"
          />
        </template>
        <div v-show="!isCollapsed" class="scrollable bg-white px-4 space-y-4">
          <div class="flex flex-wrap gap-4">
            <add-to-bookmarker-modal
              type="protocol"
              :starred="isStarred"
              :tooltip="$t('page.hub.protocolCard.addToBookmarks')"
              :icon-props="{ size: 18, color: isStarred ? '#E3B341' : '#A1A4AF' }"
              :protocol-id="protocolInfo?.id"
              @modal:add-to-bookmarker="handleStarredFoldersChange"
            >
              <template #trigger>
                <span>
                  {{ $t("common.star") }}
                  <n-tag size="tiny" class="ml-1">
                    {{ protocolInfo?.stars_count }}
                  </n-tag>
                </span>
              </template>
            </add-to-bookmarker-modal>
            <apply-protocol-modal
              show-trigger
              :protocol-id="protocolInfo?.id"
              :button-props="{ class: 'min-w-25' }"
              :icon-props="{ size: 16 }"
              :trigger="$t('common.reuse')"
              :label="$t('common.reuse')"
              title="Reuse protocol"
              @modal:apply-protocol="handleProtocolApplied"
            >
              <template #icon>
                <n-icon>
                  <icon-ion-document-outline />
                </n-icon>
              </template>
            </apply-protocol-modal>
            <protocol-download :protocol-id="protocolInfo?.id" :version="displayedVersion" />
            <template v-if="hasPermission">
              <!-- <n-button @click="handleEdit">
                Edit
              </n-button> -->
              <!-- <n-button @click="handleReupload"></n-button> -->
              <tooltip-button :tooltip="$t('page.protocol.tooltips.editReadOnly')" :icon="EditIcon" @click="handleEdit">
                {{ $t("common.edit") }}
              </tooltip-button>
              <tooltip-button :tooltip="$t('page.protocol.tooltips.reupload')" :icon="UploadIcon" @click="handleReupload">
                {{ $t("common.reupload") }}
              </tooltip-button>
            </template>
          </div>
          <protocol-stats-card
            :protocol-id="protocolInfo?.id"
            :download-count="0"
            :stars="protocolInfo?.stars_count"
            :records="protocolInfo?.records_count"
            :reuse-count="protocolInfo?.forks_count"
            :version="displayedVersion"
            :last-updated="protocolInfo?.created_at"
            :license="protocolInfo?.metadata?.license"
            :created-at="protocolInfo?.created_at"
            records-clickable
            @records-click="handleRecordsClick"
          />
          <!-- Categories and Tags Card -->
          <protocol-categories-card
            v-if="(protocolInfo?.disciplines && protocolInfo.disciplines.length > 0) || (protocolInfo?.keywords && protocolInfo.keywords.length > 0)"
            :discipline="protocolInfo?.disciplines || []"
            :keywords="protocolInfo?.keywords || []"
          />
          <protocol-info-card :protocol-info="protocolInfo" />
        </div>
      </n-tab-pane>
    </template>
    <template #content>
      <context-aira-panel v-if="showAssistant && protocolInfo" :key="protocolInfo.id" :title="protocolInfo.name" :version="displayedVersion">
        <chat-component hide-collapse in-side-panel class="relative min-h-0 w-full flex-1"
                        :protocol-id="protocolInfo.id" source="protocol" enable-tool-action :airalogy-id="protocolInfo.airalogy_id"
                        :resolve-file="getCachedAttachment" v-model:role="role" v-model:could-change-role="couldChangeRole" v-bind="chatProps" />
      </context-aira-panel>
      <slot />
    </template>
  </add-record-layout>
</template>

<script setup lang="ts">
import type { IProps as ChatProps } from "@airalogy/components/chat/composables/useChatInfoStore"
import type { ProtocolModels } from "@airalogy/shared/types"
import type { Component } from "vue"
import ChatComponent from "@/components/chat/index.vue"
import AddToBookmarkerModal, { type StarredFolder } from "@/components/common/add-to-bookmarker-modal.vue"
import ContextAiraPanel from "@/components/common/context-aira-panel.vue"
import StickyFillWrapper from "@/components/common/sticky-fill-wrapper.vue"
import AddRecordLayout from "@/components/custom/add-record-layout.vue"
import HubProtocolMenuIcon from "@/components/icon/hub-protocol-menu-icon.vue"
import ProtocolDownload from "@/components/protocol/protocol-download.vue"
import ProtocolInfoCard from "@/components/protocol/protocol-info-card.vue"
import { useProtocolChatHandoff } from "@/composables/useProtocolChatHandoff"
import { useRouterPush } from "@/composables/useRouterPush"
import { getCachedAttachment } from "@/service/api/attachments"
import { getStars, StarResourceType } from "@/service/api/star"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"
import ApplyProtocolModal from "@/views/hub/components/apply-protocol-modal.vue"
import ProtocolCategoriesCard from "@/views/hub/components/protocol-categories-card.vue"
import ProtocolStatsCard from "@/views/hub/components/protocol-stats-card.vue"
import { useProtocolInfoStore } from "@/views/project-protocols/hooks/useProtocolInfoStore"
import { $t } from "@airalogy/shared/locales"
import EditIcon from "~icons/ion/build-outline"
import UploadIcon from "~icons/ion/cloud-upload-outline"
import { useOrProvideProjectInfoStore } from "../hooks/useProjectInfoStore"

interface IProps {
  protocol?: ProtocolModels.ProjectProtocolInfo | null
  defaultSpiltSize?: number
  chatProps?: ChatProps
}

const props = withDefaults(defineProps<IProps>(), {
  protocol: null,
  defaultSpiltSize: 0.35,
  chatProps: () => ({}),
})

const wrapper: Component = (props, { slots }) => h(StickyFillWrapper, { style: { height: "100%", width: "100%", minHeight: "600px" }, offset: 20, ...props }, {
  ...slots,
  prefix: ({ position }: { position: string }) => h("div", { style: { height: "20px", width: "100%", display: position === "fixed" ? "block" : "none" } }),
})

const isCollapsed = ref(false)
const splitSize = ref(props.defaultSpiltSize)

const authStore = useAuthStore()
const instanceStore = useInstanceStore()
const showAssistant = computed(() => authStore.isLogin && instanceStore.aiEnabled)
const selectedTab = ref<"protocol-detail" | undefined>("protocol-detail")
const { protocolInfo } = useProtocolInfoStore() || { protocolInfo: ref(props.protocol || null) }
const displayedVersion = computed(() => protocolInfo.value?.metadata?.version || protocolInfo.value?.latest_version || "")
const starredStateOverride = ref<boolean | null>(null)
const starredStateFromServer = ref<boolean | null>(null)
const starredStateRequestSeq = ref(0)
const isStarred = computed(() => {
  if (typeof starredStateOverride.value === "boolean") {
    return starredStateOverride.value
  }

  if (typeof starredStateFromServer.value === "boolean") {
    return starredStateFromServer.value
  }

  return false
})

watch(
  [() => (props.protocol || protocolInfo.value)?.id, () => authStore.isLogin],
  ([protocolId, isLoggedIn]) => {
    starredStateOverride.value = null
    starredStateFromServer.value = null

    if (!protocolId || !isLoggedIn) {
      return
    }

    void loadStarredStateFromServer(protocolId)
  },
  { immediate: true },
)

async function loadStarredStateFromServer(protocolId: string) {
  const requestSeq = ++starredStateRequestSeq.value
  const pageSize = 100
  let page = 1

  try {
    while (true) {
      const result = await getStars({
        resource_type: StarResourceType.Protocol,
        page,
        page_size: pageSize,
      })

      if (requestSeq !== starredStateRequestSeq.value) {
        return
      }

      if (!result) {
        starredStateFromServer.value = false
        return
      }

      const hasStar = result.stars.some(star => String(star.resource_id) === String(protocolId))
      if (hasStar) {
        starredStateFromServer.value = true
        return
      }

      const totalCount = result.total_count || 0
      if (page * pageSize >= totalCount) {
        starredStateFromServer.value = false
        return
      }

      page += 1
    }
  }
  catch (error) {
    if (requestSeq === starredStateRequestSeq.value) {
      starredStateFromServer.value = false
    }
  }
}

function handleStarredFoldersChange(folders: StarredFolder[]) {
  const protocolVal = props.protocol || protocolInfo.value
  if (!protocolVal) {
    return
  }

  const wasStarred = isStarred.value
  const isNowStarred = folders.length > 0
  starredStateOverride.value = isNowStarred

  if (!wasStarred && isNowStarred) {
    protocolVal.stars_count = (protocolVal.stars_count || 0) + 1
    return
  }

  if (wasStarred && !isNowStarred) {
    protocolVal.stars_count = Math.max((protocolVal.stars_count || 0) - 1, 0)
  }
}

const { routerPushByKey } = useRouterPush()
const protocolChatHandoff = useProtocolChatHandoff()
function handleProtocolApplied(data: ProtocolModels.ProtocolInfo) {
  const { lab_uid: labUid, project_uid: projectUid, uid } = data
  if (labUid && projectUid && uid) {
    routerPushByKey("protocol-info", {
      params: {
        labUid,
        projectUid,
        protocolUid: uid,
      },
    })
  }
}

function handleRecordsClick() {
  const protocolVal = props.protocol || protocolInfo.value
  if (!protocolVal?.uid || !protocolVal.lab?.uid || !protocolVal.project?.uid)
    return

  routerPushByKey("protocol-records", {
    params: {
      labUid: protocolVal.lab.uid,
      projectUid: protocolVal.project.uid,
      protocolUid: protocolVal.uid,
    },
  })
}

const role = ref<1 | 2>(1)
const couldChangeRole = ref<boolean>(false)

provide("chat-role", { role, couldChangeRole })

const { hasPermission: innerHasPermission, fetchProjectInfoById } = useOrProvideProjectInfoStore(null)

const hasPermission = asyncComputed(async () => {
  const protocolVal = props.protocol || protocolInfo.value
  if (!protocolVal) {
    return false
  }

  const { user_id, project_id } = protocolVal

  if (authStore.userInfo.id === user_id) {
    return true
  }

  try {
    await fetchProjectInfoById(project_id)
    await nextTick()
    return innerHasPermission.value
  }
  catch (error) {
    return false
  }

  return false
})

function handleEdit() {
  const protocolVal = props.protocol || protocolInfo.value
  if (!protocolVal) {
    return
  }

  const { lab, project, uid } = protocolVal
  if (!uid) {
    return
  }

  routerPushByKey("protocol-editor", {
    query: protocolChatHandoff(protocolVal),
    params: {
      labUid: lab.uid,
      projectUid: project.uid,
      protocolUid: uid,
      protocolVersion: protocolVal.metadata?.version || protocolVal.latest_version,
    },
  })
}

function handleReupload() {
  const protocolVal = props.protocol || protocolInfo.value
  if (!protocolVal) {
    return
  }

  routerPushByKey("protocol-info-apply-protocol", {
    params: { protocolId: String(protocolVal.id) },
  })
}

function handleCollapse(e: MouseEvent) {
  const target = e.currentTarget as HTMLElement
  if (!target) {
    // NOPE
    return
  }

  const { tab } = target.dataset
  if (isCollapsed.value) {
    selectedTab.value = "protocol-detail"

    splitSize.value = 0.35
    void nextTick(() => {
      isCollapsed.value = false
    })
  }
  else if (!tab || tab === selectedTab.value) {
    selectedTab.value = undefined

    splitSize.value = 0
    void nextTick(() => {
      isCollapsed.value = true
    })
  }
}

function handleUpdateCollapsed(val: boolean) {
  if (val || selectedTab.value) {
    return
  }

  selectedTab.value = "protocol-detail"
}
</script>

<style scoped lang="sass">
:deep(.protocol-content .n-tabs-nav--segment-type)
  margin: 0!important

.scrollable
  scrollbar-gutter: stable
</style>
