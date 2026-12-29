<script setup lang="ts">
import type { useAiraSceneSkills } from "@/composables/useAiraSceneSkills"
import type { AiraReference, MeetingConversation, MeetingProposal } from "@/service/api/meetings"
import type { AiraStage } from "@/service/request/aira-stream"
import type { ContextUsage } from "@airalogy/components/chat/modules/context-window"
import type { InputInst } from "naive-ui"
import type { MinutesDraft, TranscriptEditor } from "./aira-handoff"
import { useChatDocument } from "@/components/aira/chat-document"
import DocumentContext from "@/components/aira/document-context.vue"
import DraftShelf from "@/components/aira/draft-shelf.vue"
import DraftStatus from "@/components/aira/draft-status.vue"
import { usePrivateDraft } from "@/components/aira/private-draft"
import ResearchSources from "@/components/aira/research-sources.vue"
import { meetingRequest, projectRequest, researchRequest, sceneQuestions } from "@/components/aira/scene"
import SkillMenu from "@/components/aira/skill-menu.vue"
import ToolContext from "@/components/aira/tool-context.vue"
import ToolThread from "@/components/aira/tool-thread.vue"
import { useAiraTools } from "@/components/aira/tools"
import { draftTranscriptMinutes } from "@/service/api/meeting-workspace"
import { getMeetingConversation, requestProjectTurn } from "@/service/api/meetings"
import { documentRequest } from "@/service/api/research-documents"
import { useInstanceStore } from "@/store/modules/instance"
import { type ChatAction, matchChatAction } from "@/utils/aira-chat-actions"
import SurveyChatEntry from "@/views/research-documents/survey-chat-entry.vue"
import SurveyNotePanel from "@/views/research-documents/survey-note-panel.vue"
import SurveyPrompt from "@/views/research-documents/survey-prompt.vue"
import AiraReply from "@airalogy/components/chat/modules/aira-reply.vue"
import ContextWindow from "@airalogy/components/chat/modules/context-window.vue"
import { useI18n } from "vue-i18n"
import ProjectAnswer from "./project-answer.vue"

const props = defineProps<{ skills: ReturnType<typeof useAiraSceneSkills>, workspaceQuestion?: string, projectId: string, projectName: string, meetingName: string, meetingId: string | null, initialChat: string, canSend: boolean, canDraft: boolean, transcriptEditor?: TranscriptEditor, minutes?: MinutesDraft }>()
const emit = defineEmits<{ close: [], restart: [], review: [proposal: MeetingProposal] }>()
const { t, locale } = useI18n()
const { actions, open: openSkill, dispatch } = props.skills
const route = useRoute()
const instance = useInstanceStore()
const usage = shallowRef<ContextUsage>()
const turns = ref<MeetingConversation["turns"]>([])
const conversationId = ref(crypto.randomUUID() as string)
const tools = useAiraTools(props.skills, () => turns.value.length ? conversationId.value : undefined, () => props.projectName)
const confirmRestart = ref(false)
const input = ref(props.workspaceQuestion ?? props.minutes?.prompt ?? "")
const composer = ref<InputInst>()
const research = ref(false)
const references = ref<AiraReference[]>([])
const starters = computed(() => sceneQuestions(props.workspaceQuestion === undefined ? String(route.name) : "project-literature", Boolean(props.meetingId), locale.value.startsWith("zh"))
  .filter((q, i) => {
    if (route.name === "project-protocols" && !i)
      return tools.allowed("protocol-draft")
    return meetingRequest(q) ? props.canDraft : props.skills.canAnswerProject.value
  }))
function ask(prompt: string) {
  if (prompt === t("editor.aiCreate.draftLabel")) {
    openAction("protocol-draft")
    return
  }
  const previous = input.value
  input.value = prompt
  void send()
  if (previous)
    input.value = previous
}
const currentSource = computed<AiraReference | null>(() => {
  const { query, params, name } = route
  const valid = (value: unknown): value is string => typeof value === "string" && /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(value)
  if (name === "project-analysis" && valid(query.runId))
    return { current: true, kind: "analysis", id: query.runId, title: tools.zh("当前分析结果", "Current analysis") }
  if (name === "project-literature" && valid(query.paper))
    return { current: true, kind: "paper", id: query.paper, title: tools.zh("当前论文", "Current paper") }
  if (name === "project-knowledge" && valid(query.item))
    return { current: true, kind: "knowledge", id: query.item, title: tools.zh("当前知识条目", "Current knowledge") }
  if (valid(params.recordId) && Number(params.recordVersion) > 0)
    return { current: true, kind: "record", id: params.recordId, version: Number(params.recordVersion), title: tools.zh("当前记录", "Current record") }
  return null
})
const messageText = computed(() => research.value && !input.value.trim().startsWith("/") ? `${t("page.survey.prompt")}\n${input.value.trim()}` : input.value.trim())
const mode = ref<MeetingConversation["mode"]>(props.minutes || !props.skills.canAnswerProject.value ? "draft" : "question")
const proposal = ref<MeetingProposal | null>(null)
const meetingStorage = usePrivateDraft((value) => {
  proposal.value = value as MeetingProposal
})
async function discardMeeting() {
  if (await meetingStorage.discard()) {
    proposal.value = null
    meetingStorage.reset()
  }
}
const error = ref("")
const busy = ref(false)
const history = ref<HTMLElement>()
const pendingText = ref("")
const stage = ref<AiraStage | "preparing" | "minutes">("preparing")
const stopped = ref(false)
const failed = ref(false)
const questionRow = ref<HTMLElement>()
function revealQuestion() {
  nextTick(() => {
    const view = history.value
    const row = questionRow.value
    if (view && row)
      view.scrollTop += row.getBoundingClientRect().top - view.getBoundingClientRect().top - 10
  })
}
let controller = new AbortController()
function clearFailure() {
  if (failed.value)
    error.value = ""
  stopped.value = false
  failed.value = false
}
function stop() {
  controller.abort()
  controller = new AbortController()
  input.value = pendingText.value
  pendingText.value = ""
  busy.value = false
  stopped.value = true
}
watch(currentSource, (source) => {
  references.value = source ? [source] : []
}, { immediate: true })
const toolVisible = computed(() => !!(tools.active || tools.turns.length || tools.recent || tools.status || tools.error))
const linkedMeeting = ref<string | null>(null)
let scopeSelected = false
const restoreFailed = ref(false)
const canResearch = computed(() => props.skills.canAnswerProject.value && !props.minutes && !props.meetingId
  && !linkedMeeting.value && !restoreFailed.value)
const canOrganize = computed(() => canResearch.value && props.skills.canDraftDocument.value)
const doc = useChatDocument(
  () => turns.value.flatMap(turn => [{ user: true, text: turn.user }, { user: false, text: turn.reply }]),
  () => composer.value?.focus(),
  () => ({
    projectId: props.projectId,
    conversationId: turns.value.length ? conversationId.value : undefined,
    count: turns.value.length,
    references: references.value,
    setReferences: (next) => { references.value = next },
  }),
)
watch([conversationId, () => props.projectId, canOrganize], () => doc.resetSession(), { flush: "sync" })
let retry: { text: string, id: string } | undefined
onBeforeUnmount(() => controller.abort())

function setResearch(active: boolean) {
  if (active && mode.value !== "question") {
    mode.value = "question"
    retry = undefined
  }
  research.value = active
  composer.value?.focus()
}

function applyConversation(value: MeetingConversation) {
  if (value.project_id !== props.projectId || value.id !== conversationId.value)
    throw new Error("Conversation unavailable")
  linkedMeeting.value = value.meeting_id
  research.value = false
  mode.value = value.mode || "draft"
  usage.value = value.contextWindow
  turns.value = value.turns
  proposal.value = value.proposal
  if (value.private_draft && value.proposal)
    meetingStorage.open({ ...value.private_draft, content: value.proposal })
  else
    meetingStorage.reset()
  scopeSelected = true
}

function newConversation() {
  meetingStorage.reset()
  references.value = currentSource.value ? [currentSource.value] : []
  usage.value = undefined
  tools.reset()
  research.value = false
  controller.abort()
  controller = new AbortController()
  conversationId.value = crypto.randomUUID()
  mode.value = props.minutes || !props.skills.canAnswerProject.value ? "draft" : "question"
  scopeSelected = false
  restoreFailed.value = false
  linkedMeeting.value = null
  retry = undefined
  stopped.value = failed.value = false
  pendingText.value = ""
  turns.value = []
  input.value = props.minutes?.prompt || ""
  proposal.value = null
  error.value = ""
  busy.value = false
  confirmRestart.value = false
}

async function restore(id: string) {
  controller.abort()
  controller = new AbortController()
  const { signal } = controller
  conversationId.value = id
  busy.value = true
  restoreFailed.value = false
  error.value = ""
  // Inaccessible or stale content must never remain on screen.
  turns.value = []
  proposal.value = null
  try {
    const saved = await getMeetingConversation(id, signal)
    if (!signal.aborted)
      applyConversation(saved)
  }
  catch {
    if (!signal.aborted) {
      restoreFailed.value = true
      error.value = t("chat.historyUnavailable")
    }
  }
  finally {
    if (!signal.aborted)
      busy.value = false
  }
}

watch(() => props.initialChat, (id) => {
  if (id && !props.minutes) {
    newConversation()
    void restore(id)
  }
}, { immediate: true })

function review() {
  if (!proposal.value)
    return
  if (!props.minutes) {
    emit("review", proposal.value)
  }
  else if (props.minutes.apply(proposal.value)) {
    proposal.value = null
    emit("close")
  }
  else {
    error.value = t("page.airaActions.minutesChanged")
  }
}

async function openAction(action: ChatAction) {
  research.value = false
  error.value = ""
  composer.value?.focus()
  openSkill(action, tools.start)
}

const canChooseSkill = computed(() => props.workspaceQuestion === undefined && !props.minutes && actions.value.length > 0)
const canSubmit = computed(() => props.canSend || canChooseSkill.value || !!tools.active)

function stageFailure() {
  if (["searching", "research", "literature"].includes(stage.value))
    return t("page.projectAira.searchFailed")
  if (stage.value === "verifying")
    return t("page.projectAira.verificationFailed")
  return t("chat.sendUnconfirmed")
}

function onEnter(event: KeyboardEvent) {
  if (!event.isComposing && !event.shiftKey && !window.matchMedia("(pointer: coarse)").matches) {
    event.preventDefault()
    void send()
  }
}
async function send() {
  if (tools.busy || busy.value || meetingStorage.busy || doc.locked || confirmRestart.value)
    return
  const instruction = input.value.trim()
  if (canOrganize.value && !tools.active && instruction && doc.refine(instruction)) {
    input.value = ""
    error.value = ""
    research.value = false
    await doc.generate(instruction)
    return
  }
  const lookup = props.skills.canAnswerProject.value && !props.minutes && (references.value.length > 0
    || (researchRequest(input.value) && !matchChatAction(input.value, actions.value)))
  if (tools.active && !tools.draft && (lookup || meetingRequest(input.value) || projectRequest(input.value)))
    tools.reset()
  if (tools.active && input.value.trim()) {
    const text = input.value.trim()
    input.value = ""
    await tools.submit(text)
    return
  }
  const message = messageText.value
  if (!input.value.trim() || message.length > 16000 || !canSubmit.value || busy.value || restoreFailed.value)
    return
  busy.value = true
  stopped.value = failed.value = false
  stage.value = "preparing"
  error.value = ""
  const question = input.value.trim()
  pendingText.value = question
  input.value = ""
  revealQuestion()
  const { signal } = controller
  try {
    const editor = props.transcriptEditor
    if (!lookup && editor && !props.minutes && props.canDraft && editor.id === props.meetingId
      && (!scopeSelected || linkedMeeting.value === editor.id) && message.length <= 4000) {
      const selection = await documentRequest<{ skill: string | null }>({
        url: "/aira/skills/select",
        method: "POST",
        signal,
        data: { scene: "meeting", meeting_id: editor.id, question: message },
        timeout: 8000,
        metadata: { noRetry: true, showError: false },
      }).catch(() => null)
      if (signal.aborted)
        return
      if (props.transcriptEditor !== editor) {
        error.value = t("page.airaActions.minutesChanged")
        return
      }
      if (selection?.skill === "meeting-transcript-draft") {
        stage.value = "minutes"
        const draft = await draftTranscriptMinutes(editor.id, locale.value, signal)
        if (signal.aborted)
          return
        if (props.transcriptEditor === editor && editor.apply(draft)) {
          input.value = ""
          emit("close")
        }
        else {
          error.value = t("page.airaActions.minutesChanged")
        }
        return
      }
    }
    let draft = !lookup && props.canDraft && (Boolean(props.minutes) || meetingRequest(message, mode.value === "draft" && !!turns.value.length))
    const selectMeeting = () => {
      draft = true
    }
    if (!draft && !lookup && !research.value && canChooseSkill.value && await dispatch(message, { signal }, tools.start, selectMeeting))
      return
    mode.value = draft || !props.skills.canAnswerProject.value ? "draft" : "question"
    if (signal.aborted)
      return
    if (!props.canSend) {
      error.value = t("page.projectAira.chooseAvailable")
      return
    }
    const requestKey = JSON.stringify([message, references.value])
    if (!retry || retry.text !== requestKey)
      retry = { text: requestKey, id: crypto.randomUUID() }
    if (!scopeSelected) {
      linkedMeeting.value = props.meetingId
      scopeSelected = true
    }
    const saved = await requestProjectTurn(mode.value, props.projectId, message, conversationId.value, linkedMeeting.value, turns.value.length, retry.id, signal, (value) => {
      if (!signal.aborted)
        stage.value = value
    }, references.value)
    if (signal.aborted)
      return
    applyConversation(saved)
    references.value = currentSource.value && references.value.includes(currentSource.value) ? [currentSource.value] : []
    retry = undefined
    pendingText.value = ""
    await nextTick()
    const last = history.value?.querySelector("[data-turn]:last-of-type")
    if (history.value && last)
      history.value.scrollTop += last.getBoundingClientRect().top - history.value.getBoundingClientRect().top - 10
  }
  catch (e) {
    if (signal.aborted)
      return
    failed.value = true
    const status = (e as { response?: { status: number } }).response?.status
    if (status === 409 && (e as { response?: { data?: { detail?: string } } }).response?.data?.detail === "Reload conversation before continuing") {
      input.value = question
      pendingText.value = ""
      failed.value = false
      await restore(conversationId.value)
      if (!restoreFailed.value)
        error.value = t("chat.changedOnServer")
    }
    else {
      if (status === 403 || status === 404) {
        turns.value = []
        proposal.value = null
        restoreFailed.value = true
      }
      if (status === 503 && /^\/(?:external|站外文献)/i.test(message))
        error.value = tools.zh("当前未配置外部文献检索服务。可以改用 /文献 搜索文献库。", "External search is unavailable. Use /papers to search the library.")
      else if (restoreFailed.value)
        error.value = t("page.meetings.unavailable")
      else if (status === 503)
        error.value = t("page.projectAira.unavailable")
      else
        error.value = stageFailure()
    }
  }
  finally {
    if (!signal.aborted) {
      if (error.value && !restoreFailed.value && !input.value)
        input.value = question
      pendingText.value = ""
      busy.value = false
    }
  }
}
</script>

<template>
  <section class="aira-panel" data-testid="project-aira-panel" :aria-label="t('page.projectAira.panel')">
    <header>
      <div class="flex items-center gap-2">
        <h2 class="m-0 flex items-center gap-2 text-lg font-semibold">
          <n-icon :size="24" aria-hidden="true">
            <icon-shared-airalogy-chat />
          </n-icon>
          Aira
        </h2>
        <div class="ml-auto flex shrink-0 items-center gap-1 whitespace-nowrap">
          <router-link v-if="workspaceQuestion === undefined" :to="{ name: 'global-chat' }" target="_blank" rel="noopener" class="text-sm text-primary">
            {{ t("common.allChats") }} ↗
          </router-link>
          <n-button v-if="turns.length || restoreFailed || doc.visible || doc.saved.length" size="small" quaternary :disabled="busy || doc.saving || doc.uncertain" @click="confirmRestart = true">
            {{ t("page.projectAira.restart") }}
          </n-button>
          <n-button size="small" quaternary :aria-label="t('common.close')" @click="emit('close')">
            <template #icon>
              <n-icon><icon-tabler-x /></n-icon>
            </template>
          </n-button>
        </div>
      </div>
      <p class="m-0 mt-1 truncate text-sm color-text-secondary" :title="projectName">
        {{ projectName }}
      </p>
      <survey-chat-entry
        v-if="!toolVisible && !doc.visible && (turns.length ? canOrganize : canResearch && workspaceQuestion === undefined)"
        :has-turns="!!turns.length" :disabled="busy || confirmRestart"
        @start="setResearch(true)" @draft="doc.generate()" @adjust="doc.adjust()"
      />
      <p v-if="meetingName" class="m-0 truncate text-sm" :title="meetingName">
        {{ meetingName }}
      </p>
    </header>
    <div v-if="confirmRestart" class="my-2 border rounded-lg p-2 text-sm">
      <p>{{ t("page.projectAira.restartHint") }}</p>
      <n-button size="small" @click="confirmRestart = false">
        {{ t("common.cancel") }}
      </n-button>
      <n-button size="small" class="ml-2" @click="newConversation(); emit('restart')">
        {{ t("page.projectAira.restart") }}
      </n-button>
    </div>
    <div ref="history" class="min-h-0 flex-1 overflow-y-auto py-3">
      <draft-shelf v-if="!minutes && !restoreFailed && (!busy || turns.length > 0)"
                   :doc="doc" :tools="tools" :parent="turns.length ? conversationId : undefined" :project="projectId"
                   :busy="busy" :documents="canOrganize" />
      <div v-if="!doc.visible && !doc.saved.length && !toolVisible && !pendingText && !turns.length && !minutes && !restoreFailed" class="aira-starters">
        <h3 v-if="workspaceQuestion !== undefined">{{ tools.zh("查找项目资料", "Search project sources") }}</h3>
        <h3 v-else>{{ tools.zh("有什么可以帮你？", "How can I help?") }}</h3>
        <button v-for="prompt in starters" :key="prompt" type="button" :disabled="busy" @click="ask(prompt)">
          {{ prompt }} <icon-tabler-arrow-up-right />
        </button>
      </div>
      <article v-for="(turn, index) in turns" :key="index" class="mb-5 text-sm space-y-2" data-turn>
        <p class="question">
          {{ turn.user }}
        </p>
        <project-answer :turn="turn" @navigate="emit('close')" />
      </article>
      <survey-note-panel v-if="doc.visible || doc.saved.length" :key="doc.id" :doc="doc" @navigate="emit('close')" />
      <div v-if="pendingText" ref="questionRow" class="text-sm" data-testid="pending-turn">
        <p class="question">
          {{ pendingText }}
        </p>
        <div class="activity" role="status" aria-live="polite" data-testid="aira-stage">
          <span v-if="mode === 'question' && (stage === 'composing' || stage === 'verifying')">
            <icon-tabler-check class="text-emerald-600" />{{ t("page.projectAira.searched") }}
          </span>
          <span><n-spin :size="15" />{{ t(`page.projectAira.stage.${stage}`) }}</span>
        </div>
      </div>
      <section v-if="proposal" class="border rounded-lg p-3 text-sm space-y-3" data-testid="aira-proposal">
        <h3 class="m-0 break-words text-base">
          {{ proposal.title }}
        </h3>
        <draft-status :state="meetingStorage" :disabled="busy" />
        <aira-reply :source="proposal.body" />
        <ul v-if="proposal.actions.length" class="list-disc pl-5">
          <li v-for="(action, index) in proposal.actions" :key="index">
            {{ action }}
          </li>
        </ul>
        <n-button size="small" type="primary" :disabled="busy || meetingStorage.busy" @click="review">
          {{ !minutes && proposal.kind === "agenda" ? tools.zh("预览会议安排", "Review meeting plan") : t(minutes ? "page.airaActions.applyMinutes" : "page.projectAira.review") }}
        </n-button>
        <n-button v-if="meetingStorage.meta" size="small" quaternary :disabled="busy || meetingStorage.busy" @click="discardMeeting">
          {{ t("page.survey.discard") }}
        </n-button>
      </section>
      <tool-thread v-if="toolVisible" :tools="tools" />
    </div>
    <form class="border-t pt-3 space-y-2" @submit.prevent="send">
      <n-button v-if="restoreFailed" size="small" @click="restore(conversationId)">
        {{ t("common.retry") }}
      </n-button>
      <p v-if="error" role="alert" class="text-sm text-red-700">
        {{ error }}
      </p>
      <p v-else-if="stopped" role="status" class="text-sm color-text-secondary">
        {{ t("page.projectAira.stopped") }}
      </p>
      <document-context v-if="doc.active" :doc="doc" />
      <tool-context v-if="toolVisible" :tools="tools" />
      <survey-prompt v-if="research && !busy" @remove="setResearch(false)" />
      <research-sources v-if="skills.canAnswerProject.value && !minutes && !tools.active && !restoreFailed" v-model="references" v-model:text="input" :project-id="projectId" :disabled="busy || doc.locked" @focus="composer?.focus()" />
      <n-input ref="composer" v-model:value="input" @keydown.enter="onEnter" type="textarea" :maxlength="16000" :disabled="!canSubmit || busy || restoreFailed || doc.locked" :autosize="{ minRows: 2, maxRows: 6 }" :placeholder="doc.active ? t('page.survey.reviseHint') : tools.active ? tools.zh('继续提问或补充要求…', 'Ask a follow-up…') : tools.zh('询问 Aira…', 'Ask Aira…')" :aria-label="tools.zh('询问 Aira', 'Ask Aira')" @update:value="clearFailure" />
      <p v-if="messageText.length > 16000" role="alert" class="text-sm">
        {{ t("page.airaActions.shortenNotes", { limit: 16000 }) }}
      </p>
      <div class="flex items-center gap-1">
        <skill-menu v-if="canChooseSkill" :actions="actions" :disabled="busy || tools.busy || !!tools.draft || doc.active" @select="openAction" @history="tools.history" />
        <context-window :usage="(doc.active && doc.draft?.contextWindow) || tools.toolUsage || usage || instance.contextWindows[instance.chatModelNames[instance.enabledChatModels[0]] || '']" />
        <span class="flex-1" />
        <n-button v-if="pendingText" size="small" data-testid="stop-turn" @click="stop">
          <template #icon>
            <icon-tabler-player-stop />
          </template>
          {{ t("writing.stop") }}
        </n-button>
        <n-button v-else attr-type="submit" type="primary" size="small" :disabled="tools.busy || doc.locked || !canSubmit || restoreFailed || !input.trim() || messageText.length > 16000 || confirmRestart" :loading="busy">
          {{ t((failed || stopped) && !restoreFailed ? "common.retry" : "page.projectAira.send") }}
        </n-button>
      </div>
    </form>
  </section>
</template>

<style scoped>
.aira-panel {
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  min-width: 0;
  padding: 16px;
  padding-bottom: max(16px, env(safe-area-inset-bottom));
}
.aira-panel > header, .aira-panel > form { flex-shrink: 0; }
.question { width: fit-content; max-width: 92%; margin: 0 0 10px auto; padding: 10px 13px; border-radius: 14px 14px 3px; background: #edf4ff; white-space: pre-wrap; overflow-wrap: anywhere; }
.activity { display: grid; gap: 8px; padding: 5px 0; color: #466080; }
.activity span { display: flex; align-items: center; gap: 8px; }
.aira-panel > header { max-height: 36%; overflow-y: auto; }
.aira-panel > form { max-height: 46%; overflow-y: auto; }
.aira-starters { display:grid; gap:10px; padding-top:16px; color:#203a5d }
.aira-starters h3 { font-size:17px; margin:0 0 6px }
.aira-starters button { display:flex; align-items:center; justify-content:space-between; gap:10px; padding:10px 12px; min-height:44px; border:1px solid #dce6f4; border-radius:10px; font-size:14px; text-align:start }
.aira-starters button:hover,.aira-starters button:focus-visible { background:#f1f6ff; border-color:#8cb7f1; color:#125abd }
.aira-starters svg { flex-shrink:0; color:#6587b5 }
@media(max-width:480px) { .aira-panel { padding:12px 12px max(12px, env(safe-area-inset-bottom)) } }
</style>
