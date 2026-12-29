<script setup lang="ts">
import type { AiraReference, MeetingProposal, ProjectTurn } from "@/service/api/meetings"
import type { ResearchDocument, WritingTurn } from "@/service/api/research-documents"
import type { SurveyDraft } from "@/service/api/survey-notes"
import type { AiraStage, ReadingProgress, ReadingReceipt, SectionLink } from "@/service/request/aira-stream"
import type { ChatAction } from "@/utils/aira-chat-actions"
import type { AimdChange, AimdSelection } from "@/utils/documentSelection"
import type { WritingSnapshot } from "@/utils/documentWriting"
import type { ContextUsage } from "@airalogy/components/chat/modules/context-window"
import AimdChangeReview from "@/components/aira/change-review.vue"
import ResearchSources from "@/components/aira/research-sources.vue"
import { meetingRequest, projectRequest, researchRequest } from "@/components/aira/scene"
import SkillMenu from "@/components/aira/skill-menu.vue"
import ToolContext from "@/components/aira/tool-context.vue"
import ToolThread from "@/components/aira/tool-thread.vue"
import { useAiraTools } from "@/components/aira/tools"
import ContextAiraPanel from "@/components/common/context-aira-panel.vue"
import DocumentMarkdown from "@/components/common/document-markdown.vue"
import { useAiraSceneSkills } from "@/composables/useAiraSceneSkills"
import { useAiraNarrowScreen, useWorkspaceAira } from "@/composables/useWorkspaceAira"
import { requestProjectTurn } from "@/service/api/meetings"
import { proposeDocumentWriting } from "@/service/api/research-documents"
import { addReaderResearch, appendResearch, previewSurvey } from "@/service/api/survey-notes"
import { useInstanceStore } from "@/store/modules/instance"
import { matchChatAction } from "@/utils/aira-chat-actions"
import { prepareAimdChange, prepareWritingChange } from "@/utils/documentSelection"
import { changedText, codePointRange, compactExcerpt, needsReview } from "@/utils/documentWriting"
import { reviewMeetingKey } from "@/views/meetings/aira-handoff"
import ProjectAnswer from "@/views/meetings/project-answer.vue"
import AiraReply from "@airalogy/components/chat/modules/aira-reply.vue"
import ContextWindow from "@airalogy/components/chat/modules/context-window.vue"
import CopyToClip from "@airalogy/components/copy-to-clip.vue"
import { useEventListener } from "@vueuse/core"
import SendIcon from "~icons/tabler/arrow-up"
import SparklesIcon from "~icons/tabler/sparkles"
import { useI18n } from "vue-i18n"
import DocumentReading from "./document-reading.vue"
import SurveyRail from "./survey-rail.vue"
import SurveySources from "./survey-sources.vue"

interface Message extends WritingTurn {
  projectAnswer?: ProjectTurn
  meeting?: MeetingProposal
  receipt?: ReadingReceipt
  note?: SurveyDraft
  base?: WritingSnapshot
  reviewing?: boolean
  uncertain?: boolean
  revision?: number
  change?: AimdChange
  selection?: AimdSelection
  status?: "suggestion" | "saved" | "undone" | "dismissed" | "unchanged"
}
const props = defineProps<{
  doc: ResearchDocument
  reading?: boolean
  readerOpen?: boolean
  locate: (section: SectionLink, snapshot: WritingSnapshot) => boolean
  snapshot?: () => Promise<WritingSnapshot | undefined>
  selection?: () => { body: string, range: AimdSelection } | undefined
  replace?: (change: AimdChange, undo: boolean, revision?: number) => boolean
}>()
const emit = defineEmits<{ applied: [], close: [] }>()
const { t, locale } = useI18n()
const aira = useWorkspaceAira()!
const { visible } = aira
const route = useRoute()
const narrow = useAiraNarrowScreen()
onMounted(() => {
  if (!props.reading && route.query.writing === "1" && !narrow.value)
    aira.open()
})
const copyButton = { text: false, quaternary: true, circle: true, size: "small" } as const
const history = ref<Message[]>([])
const instruction = ref("")
const selectedSources = ref<AiraReference[]>([])
const reviewMeeting = inject(reviewMeetingKey, null)
const instance = useInstanceStore()
const skills = useAiraSceneSkills(props.doc.project_id ? "project" : "workspace", () => ({
  project: props.doc.project_id,
  lab: props.doc.lab_id,
  visible: props.readerOpen || visible.value,
}))
const tools = useAiraTools(skills, () => undefined, () => props.doc.scope_name)
const toolVisible = computed(() => !!(tools.active || tools.turns.length || tools.recent || tools.status || tools.error))
const usage = shallowRef<ContextUsage>()
let projectChat = crypto.randomUUID()
let projectTurns = 0
let request: { question: string, id: string } | undefined
const composer = ref<HTMLTextAreaElement>()
function selectTool(action: ChatAction) {
  skills.open(action, tools.start)
  composer.value?.focus()
}
function setUsage(value: object) {
  usage.value = (value as { contextWindow?: ContextUsage }).contextWindow
}
const sources = ref<InstanceType<typeof SurveySources>>()
const composing = ref("")
const saving = ref(false)
const retryable = ref(false)
const personal = computed(() => props.doc.scope_type === "personal" && props.doc.state === "draft")
const questions = ["summarizeDoc", "evidence", "nextSteps"] as const
const excerpt = shallowRef<ReturnType<NonNullable<typeof props.selection>>>()
const invalidSelection = ref(false)
const issue = ref("")
const stream = ref<HTMLElement>()
const pending = shallowRef<AbortController>()
const progress = shallowRef<ReadingProgress>()
const projectStage = ref<AiraStage>()
function jump(section: SectionLink, item: Message) {
  if (!item.base || !props.locate(section, item.base)) {
    issue.value = t("writing.changed")
    return
  }
  issue.value = ""
  if (narrow.value) {
    if (props.reading)
      emit("close")
    else
      visible.value = false
  }
}
const shortcuts = ["polish", "shorten", "expand", "translate", "ask"] as const
const pendingChange = computed(() => history.value.some(item => item.status === "suggestion"))
const sendBlocked = computed(() => tools.busy || !!pending.value || saving.value || invalidSelection.value || pendingChange.value || !!sources.value?.sourceLimit)
const selectedText = computed(() => {
  const v = excerpt.value
  return v ? compactExcerpt(v.body.slice(v.range.from, v.range.to)) : ""
})

const anchor = ref<{ left: string, top: string }>()
function hideAction() {
  anchor.value = undefined
}
useEventListener(window, "scroll", hideAction, { capture: true, passive: true })
useEventListener(window, "resize", hideAction)
useEventListener(document, "pointerdown", (event) => {
  if (!(event.target as HTMLElement)?.closest(".write-selection"))
    hideAction()
})
function capture() {
  if (pending.value)
    return
  try {
    hideAction()
    excerpt.value = props.selection?.()
    const selection = window.getSelection()
    if (excerpt.value && !visible.value && selection?.rangeCount && !selection.isCollapsed) {
      const rect = selection.getRangeAt(0).getBoundingClientRect()
      if (rect.width && rect.bottom > 0 && rect.top < window.innerHeight) {
        anchor.value = {
          left: `${Math.max(8, Math.min(rect.left, window.innerWidth - 168))}px`,
          top: `${Math.max(8, rect.bottom + 58 < window.innerHeight ? rect.bottom + 8 : rect.top - 48)}px`,
        }
      }
    }
    invalidSelection.value = false
  }
  catch {
    excerpt.value = undefined
    invalidSelection.value = true
  }
}
defineExpose({ capture, clear })
function clear() {
  hideAction()
  excerpt.value = undefined
  invalidSelection.value = false
}
function open(event: MouseEvent) {
  hideAction()
  aira.open(event.currentTarget as HTMLElement)
  if (!narrow.value)
    nextTick(() => composer.value?.focus())
}
function scroll() {
  nextTick(() => stream.value?.scrollTo(0, stream.value.scrollHeight))
}
function apply(item: Message, undo = false) {
  if (!item.change)
    return
  if (!props.replace?.(item.change, undo, undo ? undefined : item.revision)) {
    issue.value = t("writing.changed")
    return
  }
  issue.value = ""
  item.status = undo ? "undone" : "saved"
  const target = item.selection
  if (target) {
    const { before, after } = item.change
    const to = target.to + (undo ? 0 : after.length - before.length)
    if (target.from < to) {
      excerpt.value = { body: undo ? before : after, range: { from: target.from, to } }
      invalidSelection.value = false
      return
    }
  }
  clear()
}
let alive = true
async function acceptResearch(item: Message) {
  const { note, base } = item
  if (!base || !note || item.status || saving.value || pending.value || item.uncertain)
    return
  issue.value = ""
  if (props.doc.revision !== base.revision) {
    issue.value = t("writing.changed")
    return
  }
  if (!props.reading) {
    item.change = prepareAimdChange(base.body, appendResearch(base.body, note))
    apply(item)
    if (item.status)
      item.reviewing = false
    return
  }
  saving.value = true
  try {
    await addReaderResearch(props.doc, note, t("page.survey.append"))
    item.status = "saved"
    if (alive && props.readerOpen)
      emit("applied")
  }
  catch (error) {
    const code = (error as { response?: { status?: number } }).response?.status
    item.uncertain = !code || code >= 500
    issue.value = t(item.uncertain ? "page.survey.unconfirmed" : code === 409 ? "writing.changed" : "page.survey.failed")
  }
  finally { saving.value = false }
}
function restoreQuestion() {
  // A quick question must never overwrite a different, unsent message.
  if (instruction.value)
    return
  instruction.value = composing.value
  retryable.value = true
}
function stop() {
  if (pending.value)
    restoreQuestion()
  pending.value?.abort()
  pending.value = undefined
}
onScopeDispose(() => {
  alive = false
  stop()
})
watch(() => props.reading ? props.readerOpen : visible.value, (show) => {
  if (show)
    scroll()
})

async function send(question?: string) {
  const prompt = (question ?? instruction.value).trim()
  if (sendBlocked.value || !prompt)
    return
  const manual = !!(sources.value?.paperIds.length || sources.value?.referenceLines.length || excerpt.value)
  if (manual && (selectedSources.value.length || (prompt.startsWith("/") && researchRequest(prompt)))) {
    issue.value = tools.zh("请先移除选区和补充资料，再使用项目检索。", "Clear the selection and added references before starting a project search.")
    return
  }
  const library = !manual && props.reading && props.doc.project_id && skills.canAnswerProject.value && (selectedSources.value.length > 0
    || (researchRequest(prompt) && !matchChatAction(prompt, skills.actions.value))
    || (!!history.value.at(-1)?.projectAnswer && !projectRequest(prompt) && !meetingRequest(prompt)
      && !matchChatAction(prompt, skills.actions.value) && !/本文|本篇|这篇|全文|当前文档|this document|whole document/i.test(prompt)))
  const nextMeeting = !manual && !library && props.reading && reviewMeeting && skills.canDraftMinutes.value
    && meetingRequest(prompt, !!history.value.at(-1)?.meeting)
  const nextProject = !manual && props.reading && !nextMeeting && props.doc.project_id && skills.canAnswerProject.value && (library || projectRequest(prompt))
  if (props.reading && !manual && !nextMeeting && !nextProject) {
    const action = matchChatAction(prompt, skills.actions.value)
    if (tools.active || action) {
      if (!question)
        instruction.value = ""
      if (tools.active)
        await tools.submit(prompt)
      else if (action)
        await tools.start(action, prompt)
      scroll()
      return
    }
  }
  if ((nextMeeting || nextProject) && tools.active && !tools.draft)
    tools.reset()
  const controller = new AbortController()
  projectStage.value = undefined
  composing.value = prompt
  if (!question || instruction.value.trim() === prompt)
    instruction.value = ""
  retryable.value = false
  pending.value = controller
  progress.value = undefined
  function onReading(event: ReadingProgress) {
    if (pending.value === controller)
      progress.value = event
  }
  sources.value?.collapse()
  scroll()
  issue.value = ""
  const target = excerpt.value
  try {
    const base: WritingSnapshot | undefined = props.reading
      ? { body: props.doc.body, revision: props.doc.revision }
      : await props.snapshot?.()
    if (controller.signal.aborted)
      return
    if (!base || (target && target.body !== base.body)) {
      issue.value = t(base ? "writing.changed" : "writing.locked")
      if (base)
        clear()
      return
    }
    if (nextProject && props.doc.project_id) {
      const selected = [...selectedSources.value]
      if (library && !selected.some(item => item.id === props.doc.id))
        selected.push({ kind: "document", id: props.doc.id, title: props.doc.title, revision: props.doc.revision, current: true })
      const requestKey = JSON.stringify([prompt, selected])
      if (request?.question !== requestKey)
        request = { question: requestKey, id: crypto.randomUUID() }
      const response = await requestProjectTurn("question", props.doc.project_id, prompt, projectChat, null, projectTurns, request.id, controller.signal, (stage) => {
        if (pending.value === controller)
          projectStage.value = stage
      }, selected)
      if (controller.signal.aborted)
        return
      request = undefined
      selectedSources.value = []
      projectTurns = response.turns.length
      const turn = response.turns.at(-1)!
      setUsage(response)
      history.value.push({ role: "user", text: prompt }, { role: "assistant", text: turn.reply, projectAnswer: turn })
      scroll()
      return
    }
    // Only the last acknowledged document turn can resume. Project answers
    // have their own source permissions and must not be forwarded as document text.
    const last = history.value.findLast(item => item.base)
    const continuation = last?.receipt?.continuation || undefined
    // Older servers and a temporarily unavailable cache can still accept recent
    // pairs. Never include turns from a different snapshot or a project query.
    const prior: WritingTurn[] = []
    if (!continuation) {
      for (let i = history.value.length - 1; i >= 1 && prior.length < 12; i -= 2) {
        const answer = history.value[i]
        if (!answer.base || answer.base.body !== base.body || answer.base.revision !== base.revision)
          break
        prior.unshift(...[history.value[i - 1], answer].map(({ role, text }) => ({ role, text: text.slice(0, 2400) })))
      }
    }
    const references = sources.value?.referenceLines || []
    const papers = sources.value?.paperIds || []
    // A reader never executes an edit. In the editor, adding references
    // explicitly requests a grounded answer in the same conversation.
    if (props.reading || references.length || papers.length) {
      const conversation = prior.map(item => `${item.role} · ${item.text}`)
      const note = await previewSurvey({
        instruction: prompt,
        selection: codePointRange(base.body, target?.range),
        conversational: true,
        continuation,
        locale: locale.value,
        document_id: props.doc.id,
        edit_token: base.editToken,
        expected_revision: base.revision,
        conversation: conversation.join("\n\n").slice(-32000),
        previous_draft: "",
        references,
        paper_ids: papers,
      }, controller.signal, onReading)
      if (controller.signal.aborted)
        return
      setUsage(note)
      const agenda = /议程|预约|下次|下周|agenda|next meeting|schedule/i.test(prompt) || history.value.at(-1)?.meeting?.kind === "agenda"
      history.value.push({ role: "user", text: prompt }, {
        role: "assistant",
        meeting: nextMeeting ? { title: note.title, body: note.answer || note.body, actions: [], occurred_on: null, kind: agenda ? "agenda" : "minutes" } : undefined,
        text: note.answer || note.body,
        note,
        receipt: note.reading,
        base,
        revision: base.revision,
      })
      scroll()
      return
    }
    const result = await proposeDocumentWriting(props.doc.id, {
      expected_revision: base.revision,
      edit_token: base.editToken,
      instruction: prompt,
      locale: locale.value,
      selection: codePointRange(base.body, target?.range),
      history: prior,
      continuation,
    }, controller.signal, onReading)
    if (controller.signal.aborted)
      return
    setUsage(result)
    const answer: Message = { role: "assistant", text: result.message, revision: base.revision, base, receipt: result.reading }
    if (result.action === "replace" && result.replacement !== null) {
      const change = prepareWritingChange(base.body, result.replacement, result, target?.range)
      if (change.after === change.before) {
        answer.status = "unchanged"
      }
      else {
        answer.change = target ? { ...change, ...target.range } : change
        answer.selection = target?.range
        answer.status = "suggestion"
        if (!result.revised_section && props.doc.scope_type === "personal" && props.doc.state === "draft" && !needsReview(change, prompt, !!target))
          apply(answer)
      }
    }
    history.value.push({ role: "user", text: prompt }, answer)
    scroll()
  }
  catch (error) {
    if (controller.signal.aborted)
      return
    const code = (error as { response?: { status?: number } }).response?.status
    if (nextProject && (code === 403 || code === 404)) {
      history.value = history.value.filter((m, i, all) => !(m.projectAnswer || all[i + 1]?.projectAnswer))
      projectChat = crypto.randomUUID()
      projectTurns = 0
      request = undefined
      issue.value = t("chat.historyUnavailable")
    }
    else if (code === 503 && /^\/(?:external|站外文献)/i.test(prompt)) {
      issue.value = tools.zh("未配置外部文献检索。可用 /文献 查找已有论文。", "External search is unavailable. Use /papers to search the library.")
    }
    else {
      issue.value = t(code === 409 ? "writing.changed" : code === 413 ? "writing.long" : code === 422 ? "writing.blocked" : "writing.failed")
    }
  }
  finally {
    if (pending.value === controller) {
      if (issue.value)
        restoreQuestion()
      pending.value = undefined
      if (!narrow.value && (props.reading ? props.readerOpen : visible.value))
        nextTick(() => composer.value?.focus({ preventScroll: true }))
    }
  }
}
function usePrompt(text: string) {
  retryable.value = false
  instruction.value = text
  composer.value?.focus()
}
function enter(event: KeyboardEvent) {
  if (!event.shiftKey && !event.isComposing) {
    event.preventDefault()
    void send()
  }
}
</script>

<template>
  <n-button v-if="!reading" type="primary" secondary data-testid="document-writing-open" :aria-expanded="visible" @click="open">
    <template #icon>
      <sparkles-icon />
    </template>
    {{ t("writing.open") }}
  </n-button>
  <Teleport to="body">
    <button v-if="anchor && excerpt && !visible" class="write-selection" type="button" :style="anchor" data-testid="writing-selection-action" @pointerdown.prevent @click="open" @keydown.esc="hideAction">
      <sparkles-icon />{{ t("writing.open") }}
    </button>
  </Teleport>
  <component :is="reading ? SurveyRail : ContextAiraPanel" :title="doc.title" :version="`v${doc.revision}`" v-bind="reading ? { open: readerOpen, locked: !!pending || tools.busy } : { handlesFieldSelection: true }" @close="emit('close')">
    <div class="writer" data-testid="document-writing">
      <div ref="stream" class="writer-stream" aria-live="polite">
        <div v-if="!history.length && !pending && !toolVisible" class="intro">
          <sparkles-icon />
          <h3>{{ t(reading ? "page.survey.intro" : "writing.intro") }}</h3>
          <p>{{ t(reading ? "page.survey.help" : "writing.help") }}</p>
          <div v-if="reading" class="starters">
            <button v-for="key in questions" :key="key" type="button" :disabled="sendBlocked" @click="send(t(`page.survey.${key}`))">
              {{ t(`page.survey.${key}`) }} <send-icon aria-hidden="true" />
            </button>
          </div>
        </div>
        <article v-for="(item, i) in history" :key="i" :class="item.role">
          <template v-if="item.role === 'user'">
            {{ item.text }}
          </template>
          <template v-else>
            <strong>Aira</strong>
            <project-answer v-if="item.projectAnswer" :turn="item.projectAnswer" @navigate="emit('close')" />
            <aira-reply v-else-if="item.text" :source="item.text" :data-testid="item.note ? 'survey-answer' : undefined" />
            <document-reading v-if="item.receipt" :receipt="item.receipt" @jump="jump($event, item)" />
            <n-button v-if="item.meeting && reviewMeeting && skills.canDraftMinutes.value" type="primary" secondary size="small" class="mt-2" data-testid="review-doc-meeting" @click="reviewMeeting(item.meeting)">
              {{ item.meeting.kind === "agenda" ? tools.zh("预览会议安排", "Review meeting plan") : tools.zh("预览会议纪要", "Review minutes") }}
            </n-button>
            <details v-if="item.note?.sources?.length">
              <summary>{{ t("page.survey.checkSources") }} · {{ item.note.sources.length }}</summary>
              <ol class="list-decimal pl-5 pt-2 text-sm space-y-2">
                <li v-for="(source, n) in item.note.sources" :key="n">
                  <strong>{{ source.label }}</strong>
                  <p v-if="source.excerpt" class="whitespace-pre-wrap">
                    {{ source.excerpt }}
                  </p>
                </li>
              </ol>
            </details>
            <div v-if="item.text && !item.change" class="choices">
              <n-button v-if="item.note && !item.status" size="small" secondary type="primary" :disabled="!!pending || saving || pendingChange" data-testid="review-note" :aria-expanded="item.reviewing || false" @click="item.reviewing = !item.reviewing">
                {{ t(item.reviewing ? "common.cancel" : "page.survey.reviewNote") }}
              </n-button>
              <copy-to-clip class="copy-action" :text="item.text" :show-text="false" :button-props="copyButton" data-testid="copy-answer" />
            </div>
            <section v-if="item.note && item.reviewing && !item.status" class="proposal" data-testid="survey-preview">
              <h4 class="font-semibold">
                {{ item.note.title }}
              </h4>
              <document-markdown :body="item.note.body" format="aimd" />
              <p class="my-3 text-sm text-gray-600">
                {{ t(personal ? "page.survey.personalHint" : "page.survey.privateHint") }}
              </p>
              <n-button type="primary" size="small" data-testid="survey-save" :loading="saving" :disabled="!!pending || pendingChange || item.uncertain" @click="acceptResearch(item)">
                {{ t("page.survey.addDraft") }}
              </n-button>
            </section>
            <section v-if="item.status" class="proposal" :data-testid="`writing-${item.status}`">
              <strong>{{ t(`writing.${item.status}`) }}</strong>
              <template v-if="item.change && item.status !== 'dismissed'">
                <details :open="item.status === 'suggestion' || item.status === 'saved'">
                  <summary>{{ t("writing.diff") }}</summary>
                  <aimd-change-review :change="item.change" readonly />
                </details>
                <div class="choices">
                  <template v-if="item.status === 'suggestion'">
                    <n-button size="small" type="primary" data-testid="writing-apply" @click="apply(item)">
                      {{ t("writing.apply") }}
                    </n-button>
                    <n-button size="small" @click="item.status = 'dismissed'; clear(); issue = ''">
                      {{ t("writing.dismiss") }}
                    </n-button>
                  </template>
                  <n-button v-if="item.status === 'saved'" size="small" :disabled="!!pending" data-testid="writing-undo" @click="apply(item, true)">
                    {{ t("writing.undo") }}
                  </n-button>
                  <copy-to-clip v-if="changedText(item.change).after" class="copy-action" :text="changedText(item.change).after" :show-text="false" :button-props="copyButton" data-testid="copy-revision" />
                </div>
              </template>
            </section>
          </template>
        </article>
        <tool-thread v-if="toolVisible" :tools="tools" />
        <article v-if="pending" class="user">
          {{ composing }}
        </article>
      </div>
      <footer>
        <div v-if="pending" class="notice" role="status">
          <n-spin :size="15" />
          <document-reading v-if="progress" :progress="progress" />
          <span v-else-if="projectStage" class="flex-1">{{ t(`page.projectAira.stage.${projectStage}`) }}</span>
          <span v-else class="flex-1">{{ t("writing.loading") }}</span>
          <n-button text @click="stop">
            {{ t("writing.stop") }}
          </n-button>
        </div>
        <p v-if="issue || invalidSelection" class="warning" role="alert">
          {{ invalidSelection ? t("writing.selectionError") : issue }}
        </p>
        <div v-if="!reading" class="target">
          <strong>{{ t(excerpt || invalidSelection ? "writing.selection" : "writing.whole") }}</strong>
          <span class="truncate">{{ selectedText || doc.title }}</span>
          <button v-if="excerpt || invalidSelection" type="button" :disabled="!!pending" :aria-label="t('writing.clear')" @click="clear">
            ×
          </button>
        </div>
        <div v-if="!reading" class="choices">
          <button v-for="key in shortcuts" :key="key" type="button" :disabled="!!pending || pendingChange" @click="usePrompt(t(`writing.${key}Prompt`))">
            {{ t(`writing.${key}`) }}
          </button>
        </div>
        <tool-context v-if="toolVisible" :tools="tools" />
        <div class="writer-tools">
          <skill-menu v-if="reading && skills.actions.value.length" :actions="skills.actions.value" :disabled="sendBlocked || !!tools.draft" @select="selectTool" @history="tools.history" />
          <research-sources v-if="reading && doc.project_id && skills.canAnswerProject.value && !tools.active && !sources?.referenceLines.length && !sources?.paperIds.length" v-model="selectedSources" v-model:text="instruction" :project-id="doc.project_id" :disabled="sendBlocked" @focus="composer?.focus()" />
          <survey-sources v-show="!tools.active && !selectedSources.length" ref="sources" :scope="doc" :locked="!!pending || saving" :excerpts-only="!!(reading && doc.project_id && skills.canAnswerProject.value && !sources?.paperIds.length)" />
          <div class="ml-auto flex items-center gap-1">
            <n-popover trigger="click" placement="top-end" :style="{ width: 'min(290px, calc(100vw - 32px))' }">
              <template #trigger>
                <button type="button" class="reading-info" :aria-label="t('writing.readHow')">
                  <icon-tabler-info-circle aria-hidden="true" />
                </button>
              </template>
              <strong>{{ t("writing.readHow") }}</strong>
              <p class="m-0 mt-1 text-sm">{{ t("writing.readHelp") }}</p>
            </n-popover>
            <context-window :usage="tools.toolUsage || usage || instance.contextWindows[instance.chatModelNames[instance.enabledChatModels[0]] || '']" />
          </div>
        </div>
        <form @submit.prevent="send()">
          <textarea ref="composer" v-model="instruction" data-testid="writing-input" rows="2" :disabled="!!pending || saving" maxlength="4000" :placeholder="tools.active ? tools.zh('继续提问或补充要求…', 'Ask a follow-up…') : t(reading ? 'page.survey.askDoc' : 'writing.prompt')" :aria-label="t(reading ? 'page.survey.askDoc' : 'writing.prompt')" @input="retryable = false" @keydown.enter="enter" />
          <n-button attr-type="submit" type="primary" circle :aria-label="t(retryable ? 'common.retry' : 'writing.send')" data-testid="writing-send" :disabled="!instruction.trim() || sendBlocked">
            <template #icon>
              <icon-tabler-refresh v-if="retryable" /><send-icon v-else />
            </template>
          </n-button>
        </form>
        <small>{{ t("writing.privacy") }} {{ reading || personal ? "" : t("writing.shared") }}</small>
      </footer>
    </div>
  </component>
</template>

<style scoped>
.write-selection { position: fixed; z-index: 1010; display: inline-flex; align-items: center; gap: 6px; padding: 8px 12px; color: #fff; background: #155ec9; box-shadow: 0 4px 14px #143c7b26; font-size: 14px; border-radius: 10px; }
.writer { display:flex; flex-direction:column; min-height:0; flex:1; color:#203550; font-size:14px; }
.writer-tools { display:flex; align-items:center; gap:6px; flex-wrap:wrap; }
.writer-tools > * { min-width:0; max-width:100%; }
.writer-tools :deep(details[open]) { flex-basis:100%; order:3 }
.writer-stream { flex:1; overflow:auto; overscroll-behavior:contain; padding:16px; overflow-wrap:anywhere; }
.intro { padding:26px 4px; line-height:1.65; }
.intro > svg { color:#176de0; font-size:26px; }
.intro h3 { margin:10px 0 5px; font-size:17px; }
.intro p, small { color:#5c6f86; }
.starters { display:grid; gap:8px; margin-block:20px; }
.starters button { display:flex; justify-content:space-between; align-items:center; gap:8px; padding:10px 12px; border:1px solid #dce6f4; border-radius:10px; color:#264464; text-align:left; }
.starters button:enabled:hover, .starters button:focus-visible { background:#f1f6ff; color:#125abd; border-color:#8cb7f1; }
.starters button:disabled { opacity:.5; cursor:not-allowed; }
.starters svg { flex-shrink:0; color:#6587b5; }
article { margin-bottom:18px; }
.user { background:#eef5ff; border-radius:14px 14px 3px 14px; padding:10px 14px; margin-left:auto; width:fit-content; max-width:92%; white-space:pre-wrap; }
.assistant > strong { display:block; margin-bottom:6px; color:#125abd; }
.proposal { border:1px solid #d9e3ef; border-radius:12px; margin:10px 0; padding:12px; }
details { margin-top:7px; }
summary { cursor:pointer; color:#48678a; font-size:13px; }
ins, del { display:block; white-space:pre-wrap; padding:7px; border-radius:6px; margin-top:5px; max-height:14rem; overflow:auto; }
ins { background:#ebfaf1; color:#186140; text-decoration:none; }
del { background:#fff1ef; color:#9b4036; }
footer { border-top:1px solid #e6ecf4; padding:12px 14px max(12px, env(safe-area-inset-bottom)); max-height:65%; overflow:auto; }
.target, .choices, .notice { display:flex; align-items:center; gap:8px; }
.target { color:#49627d; font-size:13px; }
.target strong { white-space:nowrap; color:#125abd; }
.target button { margin-left:auto; font-size:20px; min-width:32px; }
.choices { flex-wrap:wrap; margin-top:10px; gap:6px; }
.choices > button:not(.n-button) { font-size:13px; padding:5px 9px; color:#395779; border-radius:8px; background:#f1f5fb; }
.choices button:hover { color:#125abd; }
.copy-action { color:#60718a; min-width:32px; min-height:32px; }
@media (pointer:coarse), (max-width:700px) { .copy-action { min-width:44px; min-height:44px; } }
form { margin:10px 0 6px; display:flex; align-items:flex-end; padding:10px; border:1px solid #bacce3; border-radius:12px; }
form:focus-within { border-color:#216de2; box-shadow:0 0 0 3px #e6f0ff; }
textarea { resize:none; flex:1; min-width:0; background:transparent; font:inherit; outline:0; }
.warning { color:#aa4226; margin-bottom:6px; }
.notice { color:#135ec5; margin-bottom:8px; }
.reading-info { display:grid; place-items:center; background:none; color:#64748b; width:32px; height:32px; font-size:16px; border:0; border-radius:50%; cursor:pointer; }
.reading-info:hover, .reading-info:focus-visible { background:#edf3fa; color:#175ea9; }
@media (pointer:coarse) { .reading-info { width:40px; height:40px; } }
.notice :deep(.n-spin) { flex:none; }
@media(max-width:700px) { textarea { font-size:16px; } .choices > button:not(.n-button) { min-height:36px; } }
</style>
