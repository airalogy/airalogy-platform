<template>
  <n-layout :has-sider="!embedded" class="h-full">
    <define-shortcuts>
      <div v-if="!doc.active" class="chat-shortcuts" role="group" :aria-label="$t('chat.shortcuts')">
        <survey-chat-entry v-if="!doc.visible" :has-turns="!!surveyTurns.length" :disabled="loading" @start="setResearch(true)" @draft="doc.generate()" @adjust="doc.adjust()" />
        <aira-shortcut v-for="action in recommended" :key="action.id" :action="action.id" :data-testid="`aira-action-${action.id}`" :disabled="loading || tools.busy" @click="openSkill(action.id)">
          {{ $t(action.label) }}
        </aira-shortcut>
        <button v-if="canSearchLibrary" type="button" data-testid="library-shortcut" class="inline-flex min-h-9 items-center gap-1 rounded-lg border px-3 text-sm hover:text-primary" :disabled="loading || tools.busy || !!tools.draft" @click="libraryQuestion = ''">
          <icon-tabler-books />{{ locale.startsWith("zh") ? "查项目资料" : "Project sources" }}
        </button>
        <skill-menu :actions="actions" :disabled="loading || tools.busy || !!tools.draft" @select="openSkill" @history="tools.history" />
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
    <n-layout class="h-full" content-style="display:flex;flex-direction:column;min-height:0">
      <div v-if="!embedded" class="flex shrink-0 items-center justify-between border-b border-gray-200 px-3 py-1">
        <span v-if="!appStore.isMobile" class="font-semibold">Aira</span>
        <n-button v-if="appStore.isMobile" size="small" @click="showMobileHistory = true">
          {{ $t('chat.accountHistory') }}
        </n-button>
        <skill-directory :actions="actions" compact class="ml-auto" @open="openDirectoryAction" />
        <div id="page-aira-memory-actions" />
        <n-drawer v-model:show="showMobileHistory" placement="left" width="min(85%, 300px)">
          <n-drawer-content :title="$t('chat.accountHistory')" closable :body-content-style="{ padding: 0, height: '100%', boxSizing: 'border-box' }">
            <chat-menu mobile @opened="showMobileHistory = false" />
          </n-drawer-content>
        </n-drawer>
      </div>
      <workspace-library v-if="libraryQuestion !== undefined && canSearchLibrary" class="flex-1" :question="libraryQuestion" @close="libraryQuestion = undefined" />
      <div v-show="libraryQuestion === undefined || !canSearchLibrary" ref="conversationViewport" class="min-h-0 w-full flex-1 overflow-x-hidden overflow-y-auto overscroll-contain">
        <div class="mx-auto max-w-3xl min-h-full w-full flex flex-col">
          <p v-if="privatePreview && !session?.data.length" class="mx-3 mb-1 mt-2 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-900" data-testid="preview-aira-notice">
            {{ $t("common.footer.previewAiraNotice") }}
          </p>
          <draft-shelf v-if="windowStore.aiEnabled" :doc="doc" :tools="tools" :parent="toolParent" :busy="loading" documents />
          <use-shortcuts v-if="!toolVisible && (embedded || session?.data.length)" />
          <chat-interface
            ref="chat"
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
            :has-tool-messages="toolVisible || doc.visible || !!doc.saved.length"
            :tools-busy="tools.busy || doc.locked"
            :submit-handler="tools.active ? tools.submit : research ? sendResearch : submitChat"
            @keydown.capture="attachSource"
            @scroll-to-bottom="handleScrollToBottom"
          >
            <template #tool-messages>
              <survey-note-panel v-if="doc.visible || doc.saved.length" :key="doc.id" :doc="doc" />
              <tool-thread v-if="toolVisible" :tools="tools" />
            </template>
            <template v-if="doc.active" #input-prefix>
              <document-context :doc="doc" />
            </template>
            <template v-else-if="toolVisible" #input-prefix>
              <tool-context :tools="tools" />
            </template>
            <template v-else-if="research" #input-prefix>
              <survey-prompt @remove="setResearch(false)" />
            </template>
            <template v-if="!embedded" #introduction>
              <skill-directory :actions="actions" @open="openDirectoryAction" />
            </template>
            <template v-if="!embedded" #shortcuts>
              <use-shortcuts />
            </template>
            <template v-if="embedded" #empty>
              <p class="aira-type-body aira-text-muted px-2">
                {{ $t(research ? 'page.survey.question' : 'page.home.workspace.airaPrompt') }}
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
import { useChatDocument } from "@/components/aira/chat-document"
import DocumentContext from "@/components/aira/document-context.vue"
import DraftShelf from "@/components/aira/draft-shelf.vue"
import { researchRequest } from "@/components/aira/scene"
import SkillMenu from "@/components/aira/skill-menu.vue"
import ToolContext from "@/components/aira/tool-context.vue"
import ToolThread from "@/components/aira/tool-thread.vue"
import { toolHistoryKey, useAiraTools } from "@/components/aira/tools"
import WorkspaceLibrary from "@/components/aira/workspace-library.vue"
import ContextSelectDialog from "@/components/chat/modules/context-select-dialog.vue"
import AiraShortcut from "@/components/common/aira-shortcut.vue"
import { useOrProvideChatConfigStore } from "@/composables"
import { useAiraSceneSkills } from "@/composables/useAiraSceneSkills"
import { useOrganizationTranslation } from "@/composables/useOrganizationTranslation"
import { getCachedAttachment } from "@/service/api/attachments"
import { organizationUid } from "@/service/request/organization"
import { useAppStore } from "@/store/modules/app"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore as useWindowStore } from "@/store/modules/instance"
import { matchChatAction } from "@/utils/aira-chat-actions"
import SurveyChatEntry from "@/views/research-documents/survey-chat-entry.vue"
import SurveyNotePanel from "@/views/research-documents/survey-note-panel.vue"
import SurveyPrompt from "@/views/research-documents/survey-prompt.vue"
import { useScroll } from "@airalogy/components/chat/composables"
import { useOrProvideChatInfoStore } from "@airalogy/components/chat/composables/useChatInfoStore"
import ChatInterface from "@airalogy/components/chat/index.vue"
import { modelWindowsKey, toolUsageKey } from "@airalogy/components/chat/modules/context-window"
import { useBoolean, useScrollTrap } from "@airalogy/composables"
import { ChatType } from "@airalogy/shared/enum/chat.js"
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
import { useI18n } from "vue-i18n"
import ChatMenu from "./chat-menu.vue"
import SkillDirectory from "./skill-directory.vue"

defineOptions({
  name: "ChatRootView",
})

const { embedded = false } = defineProps<{ embedded?: boolean }>()
const suggestion = defineModel<string>("suggestion")
const { t, locale } = useI18n()
const auth = useAuthStore()
const libraryQuestion = ref<string>()
const chat = ref<InstanceType<typeof ChatInterface>>()
const research = ref(false)
function setResearch(active: boolean) {
  research.value = active
  chat.value?.focusInput()
}
const privatePreview = import.meta.env.DEV && import.meta.env.VITE_PRIVATE_PREVIEW === "1"
const [DefineShortcuts, UseShortcuts] = createReusableTemplate()
const windowStore = useWindowStore()
provide(modelWindowsKey, computed(() => windowStore.contextWindows))
const skills = useAiraSceneSkills("workspace")
const canSearchLibrary = computed(() => windowStore.aiEnabled && auth.isLogin && !auth.userInfo.project_guest)
const { actions } = skills
const recommended = computed(() => actions.value.filter(a => a.id === "activity-heatmap" || a.id === "activity-review"))
const toolParent = ref<string>()
const tools = useAiraTools(skills, () => toolParent.value, undefined, toolModel)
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
  attachments,
  handleAddNewSession,
  handleSubmit,
  selectedModel,
  organizationModel,
  emptyDraftId,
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
}, async (text, options): Promise<boolean> => {
  if (canSearchLibrary.value && !tools.draft && !options.signal.aborted && researchRequest(text) && !matchChatAction(text, actions.value)) {
    // Bind a project before any model can see this question. Never guess from recent visits.
    libraryQuestion.value = text
    research.value = false
    return true
  }
  return !research.value && skills.dispatch(text, options, tools.start)
})
watch([chatId, emptyDraftId, () => auth.userInfo.id, organizationUid, canSearchLibrary], () => {
  libraryQuestion.value = undefined
}, { flush: "sync" })
watch(() => session.value?.serverId, (id) => {
  toolParent.value = id || undefined
}, { immediate: true, flush: "sync" })
provide(toolHistoryKey, tools)
watch([chatId, emptyDraftId], () => tools.reset())
const toolVisible = computed(() => !!(tools.active || tools.turns.length || tools.recent || tools.status || tools.error))

watch([chatId, emptyDraftId, () => session.value?.data.length], () => {
  research.value = false
})

const surveyTurns = computed(() => currentMessagePath.value.flatMap((index) => {
  const msg = session.value?.data[index]
  if (!msg || msg.memorySummary || msg.loading || msg.cancelled || msg.error || msg.isDraft || !msg.text?.trim())
    return []
  return [{ user: Boolean(msg.inversion), text: msg.text }]
}))

const doc = useChatDocument(() => surveyTurns.value, () => chat.value?.focusInput(), undefined, () => toolParent.value)
function toolModel() {
  return { model_type: selectedModel.value, organization_model: organizationModel.value }
}
function openSkill(action: Parameters<typeof skills.open>[0]) {
  if (doc.locked)
    return
  if (doc.active)
    doc.pause()
  research.value = false
  void skills.open(action, tools.start)
  chat.value?.focusInput()
}
function openDirectoryAction(id: string) {
  const action = actions.value.find(item => item.id === id)
  if (action)
    void openSkill(action.id)
}
// Research is an explicit choice to stay in this chat for the next question.
function sendResearch(question: string) {
  if (doc.refine(question) && !attachments.value?.length) {
    research.value = false
    return doc.generate(question)
  }
  return handleSubmit(`${t("page.survey.prompt")}\n${question}`, ChatType.NORMAL, selectedModel.value)
}
provide(toolUsageKey, computed(() => (doc.active && doc.draft?.contextWindow) || tools.toolUsage))
watch([chatId, emptyDraftId, () => auth.userInfo.id, organizationUid, () => windowStore.aiEnabled], () => doc.resetSession(), { flush: "sync" })
// Branch changes must not silently carry material from a different answer path.
watch(currentMessagePath, (path, previous) => {
  if (doc.visible && previous?.some((index, i) => path[i] !== index))
    doc.reset()
})
async function submitChat(question: string) {
  if (windowStore.aiEnabled && !tools.active && !attachments.value?.length && doc.refine(question)) {
    await doc.generate(question)
    return
  }
  await handleSubmit(question, ChatType.NORMAL, selectedModel.value)
}
function attachSource(event: KeyboardEvent) {
  if (doc.active && !doc.locked && event.key === "@" && !event.isComposing
    && event.target instanceof HTMLElement && event.target.isContentEditable
    && !event.target.textContent?.trim()) {
    event.preventDefault()
    doc.adjust(true)
  }
}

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
  scrollRef.value = conversationViewport.value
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
