<template>
  <n-layout :has-sider="!embedded" class="h-full">
    <define-shortcuts>
      <div class="chat-shortcuts" role="group" :aria-label="$t('chat.shortcuts')">
        <survey-chat-entry :key="chatId || 'new'" :turns="surveyTurns" :disabled="loading" />
        <aira-shortcut v-for="action in actions" :action="action.id" :key="action.id" :data-testid="`aira-action-${action.id}`" @click="openSkill(action.id)">
          {{ $t(action.label) }}
        </aira-shortcut>
      </div>
    </define-shortcuts>
    <n-layout-sider
      v-if="!embedded && !appStore.isMobile"
      v-model:collapsed="appStore.siderCollapse"
      :collapsed-width="64"
      :width="248"
      collapse-mode="width"
      bordered
      show-trigger="bar"
      class="h-full"
    >
      <chat-menu />
    </n-layout-sider>
    <n-layout class="h-full">
      <div v-if="!embedded" class="flex items-center justify-between border-b border-gray-200 px-3 py-1">
        <span v-if="!appStore.isMobile" class="font-semibold">Aira</span>
        <n-button v-if="appStore.isMobile" size="small" @click="showMobileHistory = true">
          {{ $t('chat.accountHistory') }}
        </n-button>
        <skill-directory :actions="actions" compact @open="openDirectoryAction" class="ml-auto" />
        <div id="page-aira-memory-actions" />
        <n-drawer v-model:show="showMobileHistory" placement="left" width="min(85%, 300px)">
          <n-drawer-content :title="$t('chat.accountHistory')" closable :body-content-style="{ padding: 0, height: '100%', boxSizing: 'border-box' }">
            <chat-menu mobile @opened="showMobileHistory = false" />
          </n-drawer-content>
        </n-drawer>
      </div>
      <div ref="conversationViewport" class="h-full w-full overflow-x-hidden" :class="{ 'overflow-y-auto overscroll-contain': embedded }">
        <div class="mx-auto max-w-3xl min-h-full w-full flex flex-col">
          <p v-if="privatePreview && !session?.data.length" class="mx-3 mt-2 mb-1 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-900" data-testid="preview-aira-notice">
            {{ $t("common.footer.previewAiraNotice") }}
          </p>
          <use-shortcuts v-if="embedded || session?.data.length" />
          <chat-interface
            v-model:suggestion="suggestion"
            v-model:role="role"
            v-model:full-screen="appStore.fullContent"
            v-model:could-change-role="couldChangeRole"
            v-model:collapsed="isCollapsed"
            v-model:docked="docked"
            class="w-full flex-1"
            :memory-header-target="embedded ? '#home-aira-memory-actions' : '#page-aira-memory-actions'"
            source="global"
            :chat-id="chatId"
            :show-scroll-button="arrivedState.bottom"
            :resolve-file="getCachedAttachment"
            @scroll-to-bottom="handleScrollToBottom"
          >
            <template v-if="!embedded" #introduction>
              <skill-directory :actions="actions" @open="openDirectoryAction" />
            </template>
            <template v-if="!embedded" #shortcuts><use-shortcuts /></template>
            <template v-if="embedded" #empty>
              <p class="aira-type-body aira-text-muted px-2">
                {{ $t('page.home.workspace.airaPrompt') }}
              </p>
            </template>
          </chat-interface>
          <context-select-dialog source="global" v-bind="contextDialog" v-on="contextDialogEventHandlers" />
        </div>
      </div>
    </n-layout>
  </n-layout>
</template>

<script setup lang="ts">
import type { ChatProviderProps } from "@airalogy/components/chat/providers/useChatProvider"
import type { DropdownOption } from "naive-ui"
import ContextSelectDialog from "@/components/chat/modules/context-select-dialog.vue"
import AiraShortcut from "@/components/common/aira-shortcut.vue"
import { useOrProvideChatConfigStore } from "@/composables"
import { useAiraSceneSkills } from "@/composables/useAiraSceneSkills"
import { useOrganizationTranslation } from "@/composables/useOrganizationTranslation"
import { LAYOUT_SCROLL_EL_ID } from "@/layouts/base-layout/utils/shared"
import { getCachedAttachment } from "@/service/api/attachments"
import { useAppStore } from "@/store/modules/app"
import SurveyChatEntry from "@/views/research-documents/survey-chat-entry.vue"
import { useScroll } from "@airalogy/components/chat/composables"
import { useOrProvideChatInfoStore } from "@airalogy/components/chat/composables/useChatInfoStore"
import ChatInterface from "@airalogy/components/chat/index.vue"
import { useBoolean, useScrollTrap } from "@airalogy/composables"
import { createReusableTemplate } from "@vueuse/core"
import ChevronUpIcon from "~icons/ion/chevron-up"
import RemoveIcon from "~icons/ion/trash-bin-outline"
import LabIcon from "~icons/local/lab-outline"
import DiscussionIcon from "~icons/local/message-outline"
import ProjectIcon from "~icons/local/project-outline"
import ProtocolIcon from "~icons/local/protocol-outline"
import RecordIcon from "~icons/local/record-outline"
import { NDropdown, NIcon, NTag } from "naive-ui"
import { nanoid } from "nanoid"
import { h, nextTick } from "vue"
import ChatMenu from "./chat-menu.vue"
import SkillDirectory from "./skill-directory.vue"

defineOptions({
  name: "ChatRootView",
})

const { embedded = false } = defineProps<{ embedded?: boolean }>()
const suggestion = defineModel<string>("suggestion")
const privatePreview = import.meta.env.DEV && import.meta.env.VITE_PRIVATE_PREVIEW === "1"
const [DefineShortcuts, UseShortcuts] = createReusableTemplate()
const { actions, open: openSkill, dispatch } = useAiraSceneSkills("workspace")
function openDirectoryAction(id: string) {
  const action = actions.value.find(item => item.id === id)
  if (action)
    void openSkill(action.id)
}
const showMobileHistory = ref(false)
const conversationViewport = ref<HTMLElement | null>(null)

// Add scroll trapping to prevent parent scrolling
const { measure, scrollToBottom, scrollRef, arrivedState } = useScroll()
useScrollTrap(scrollRef)

function handleScrollToBottom(smart?: boolean) {
  scrollToBottom({ smart: smart ?? false, instant: true })
}

const contentRef = ref<HTMLElement | null>(null)
watch([() => scrollRef.value?.clientHeight, () => contentRef.value?.clientHeight], () => {
  setTimeout(() => {
    measure()
    scrollToBottom({ smart: false, instant: true })
  }, 200)
}, { flush: "post", immediate: true })

const {
  handleAddNewSession,
  session,
  currentMessagePath,
  loading,
  chatId,
  context,
  updateContext,
  contextDialog,
  contextOptions,
  contextDialogEventHandlers,
} = useOrProvideChatInfoStore({ source: ref("global"), airalogyId: ref("") }, (event, smart) => {
  if (event === "scrollToBottom") {
    handleScrollToBottom(smart)
  }
}, dispatch)

const surveyTurns = computed(() => currentMessagePath.value.flatMap((index) => {
  const msg = session.value?.data[index]
  if (!msg || msg.memorySummary || msg.loading || msg.cancelled || msg.error || msg.isDraft || !msg.text?.trim())
    return []
  return [{ user: Boolean(msg.inversion), text: msg.text }]
}))

const { bool: isCollapsed, setFalse: expand, toggle } = useBoolean(false)
const docked = ref(false)

const appStore = useAppStore()
const role = ref<1 | 2>(1)
const couldChangeRole = ref<boolean>(true)

const {
  enableDiscussion,
  discussionScope,
} = useOrProvideChatConfigStore()

contextDialog.value.defaultSelectedOptions = []
contextDialog.value.defaultSelectedPath = undefined
contextDialog.value.readonlyList = []
enableDiscussion.value = false
discussionScope.value = "protocol"

const { t: translateScope } = useOrganizationTranslation()
const discussionOptions = computed<DropdownOption[]>(() => [
  {
    label: translateScope("chat.discussionScope.protocol"),
    key: "protocol",
    icon: () => h(NIcon, null, { default: () => h(ProtocolIcon) }),
  },
  {
    label: translateScope("chat.discussionScope.project"),
    key: "project",
    icon: () => h(NIcon, null, { default: () => h(ProjectIcon) }),
  },
  {
    label: translateScope("chat.discussionScope.lab"),
    key: "lab",
    icon: () => h(NIcon, null, { default: () => h(LabIcon) }),
  },
  {
    label: translateScope("chat.discussionScope.remove"),
    key: "remove",
    icon: () => h(NIcon, { size: 14 }, { default: () => h(RemoveIcon) }),
  },
])

function handleConfirmContexts(
  selected: (Chat.ChatContext & { version: number })[],
) {
  if (!context.value) {
    updateContext(selected)
    return
  }

  const existingContextIds = new Set(context.value.map(item => item.id))
  const updatedContext = [...context.value]
  selected.forEach((item) => {
    if (!existingContextIds.has(item.id)) {
      updatedContext.push(item)
    }
  })
  updateContext(updatedContext)
}

function handleDiscussionSelect(key: "protocol" | "project" | "lab" | "remove") {
  if (key === "remove") {
    enableDiscussion.value = false
    discussionScope.value = "protocol"
  }
  else {
    discussionScope.value = key
  }
}

function handleDiscussionContext() {
  enableDiscussion.value = !enableDiscussion.value
}

function renderDiscussionContextTag() {
  return h(
    NDropdown,
    { placement: "top-start", options: discussionOptions.value, onSelect: key => handleDiscussionSelect(key as "protocol" | "project" | "lab" | "remove") },
    {
      default: () => h(
        NTag,
        { class: "cursor-pointer", closable: true, onClose: handleDiscussionContext },
        {
          icon: () => h(NIcon, { size: 16 }, { default: () => h(DiscussionIcon) }),
          default: () => [
            h("span", { class: "align-middle" }, translateScope(`chat.discussionScope.${discussionScope.value}`)),
            h(NIcon, { size: 16, class: "ml-1 align-middle" }, { default: () => h(ChevronUpIcon) }),
          ],
        },
      ),
    },
  )
}

watch(() => !enableDiscussion.value, (disabled) => {
  const discussionIdx = contextDialog.value.options.findIndex(({ value }) => value === "discussion")

  if (disabled) {
    if (discussionIdx !== -1) {
      contextDialog.value.options.splice(discussionIdx, 1)
    }
    return
  }

  if (discussionIdx === -1) {
    contextDialog.value.options.push({
      label: discussionScope.value,
      value: "discussion",
      component: renderDiscussionContextTag,
    })
  }
}, { immediate: true })

watch(() => discussionScope.value, (scope) => {
  const discussionOption = contextDialog.value.options.find(({ value }) => value === "discussion")
  if (discussionOption) {
    discussionOption.label = scope
  }
})

watch(() => context.value, (val) => {
  contextDialog.value.selected = val?.map(it => it.id) || []
}, { immediate: true })

watch([enableDiscussion], () => {
  const options: ChatProviderProps["contextOptions"] = [
    {
      label: "Records",
      key: "record",
      icon: () => h(NIcon, null, { default: () => h(RecordIcon) }),
    },
    {
      label: "Protocols",
      key: "protocol",
      icon: () => h(NIcon, null, { default: () => h(ProtocolIcon) }),
    },
    {
      label: "Discussion",
      key: "discussion",
      icon: () => h(NIcon, null, { default: () => h(DiscussionIcon) }),
    },
  ]

  contextOptions.value = options
}, { immediate: true })

onMounted(async () => {
  await nextTick()
  scrollRef.value = embedded ? conversationViewport.value : document.getElementById(LAYOUT_SCROLL_EL_ID)
  if (!chatId.value) {
    handleAddNewSession(nanoid(), "global")
  }
  contextDialogEventHandlers.value.confirm = handleConfirmContexts
})
</script>

<style scoped>
.chat-shortcuts {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: .5rem;
  margin: .75rem clamp(.75rem, 3%, 1.5rem) 1rem;
}
.chat-shortcuts:empty { display: none; }
</style>
