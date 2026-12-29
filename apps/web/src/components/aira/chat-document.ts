import type AimdWriting from "@/components/common/aimd-writing.vue"
import type { AiraReference } from "@/service/api/meetings"
import type { SurveyDraft } from "@/service/api/survey-notes"
import type { AiraStage } from "@/service/request/aira-stream"
import type SurveySources from "@/views/research-documents/survey-sources.vue"
import type { CanvasTurn } from "./canvas"
import { documentRequest } from "@/service/api/research-documents"
import { previewSurvey } from "@/service/api/survey-notes"
import { useI18n } from "vue-i18n"
import { draftListRevision, type DraftMeta, draftUrl, usePrivateDraft } from "./private-draft"

import { documentRequestIntent, enrichDocument } from "./scene"

interface Turn { user: boolean, text: string }
interface ProjectScope {
  projectId: string
  conversationId?: string
  count: number
  references: AiraReference[]
  setReferences: (next: AiraReference[]) => void
}

export type ChatDocument = ReturnType<typeof useChatDocument>

export function useChatDocument(
  turns: () => Turn[],
  focus: () => void,
  project?: () => ProjectScope,
  parent?: () => string | undefined,
) {
  const { t, locale } = useI18n()
  const saved = ref<{ id: string, title: string, url?: string | null }[]>([])
  const draft = ref<SurveyDraft>()
  const previous = ref<SurveyDraft>()
  const writing = ref<InstanceType<typeof AimdWriting>>()
  const picker = ref<InstanceType<typeof SurveySources>>()
  const visible = ref(false)
  const active = ref(false)
  const materials = ref(false)
  const editing = ref(false)
  // Never share local review state between drafts, conversations or restores.
  const canvasTurns = ref<CanvasTurn[]>([])
  watch(draft, () => {
    canvasTurns.value = []
  }, { flush: "sync" })
  const choosing = ref(false)
  const saving = ref(false)
  const uncertain = ref(false)
  const pending = ref(false)
  const stage = ref<AiraStage>()
  const progress = computed(() => stage.value && stage.value !== "composing"
    ? t(`page.projectAira.stage.${stage.value}`)
    : t("page.survey.generating"))
  const error = ref("")
  const instructions = ref<string[]>([])
  const transcript = ref("")
  const clipped = ref(false)
  const initial = ref<string[]>([])
  // Only inferred links follow removals from the conversation. Manually
  // added references must survive a reload and the next revision.
  let originalLinks = new Set<string>()
  function linksInConversation() {
    const urls = transcript.value.match(/https?:\/\/[^\s<>）。，；、)\]]+|\b10\.\d{4,9}\/[^\s<>）。，；、)\]]+/gi) || []
    return new Set(urls.map(url => url.replace(/[.,;]+$/, "")))
  }
  const id = ref(0)
  const target = ref<HTMLElement>()
  const initialPapers = ref<string[]>([])
  const sourceScope = computed(() => project
    ? { scope_type: "project" as const, project_id: project().projectId }
    : { scope_type: "personal" as const })
  let included = 0
  let request: AbortController | undefined
  let lookup = ""
  let last = ""
  const storage = usePrivateDraft((content) => {
    const item = content as SurveyDraft & {
      instruction: string
      conversation: string
      turn_count?: number
      references: string[]
      paper_ids: string[]
      lookup: string
      selected_sources?: ProjectScope["references"]
    }
    id.value++
    initial.value = item.references
    initialPapers.value = item.paper_ids
    if (item.selected_sources) {
      project?.().setReferences(item.selected_sources.map(ref => ({
        ...ref,
        title: item.sources?.find(source => source.href?.includes(ref.id))?.label || t(`page.projectAira.kind.${ref.kind}`),
      })))
    }
    previous.value = undefined
    draft.value = { title: item.title, body: item.body, sources: item.sources }
    instructions.value = [item.instruction]
    transcript.value = item.conversation
    originalLinks = linksInConversation()
    lookup = item.lookup
    last = item.instruction
    included = item.turn_count ? item.turn_count * 2 : turns().length
    error.value = ""
    visible.value = active.value = true
    editing.value = materials.value = choosing.value = false
    reveal()
  })
  const locked = computed(() => saving.value || uncertain.value || pending.value || storage.busy)
  function edit(field: "title" | "body", value: string) {
    const current = draft.value
    if (!current || current[field] === value || storage.busy)
      return
    current[field] = value
    if (!storage.meta)
      return
    const { title, body } = current
    storage.schedule((key, revision) => documentRequest<DraftMeta>({
      url: `${draftUrl}/${key}`,
      method: "PATCH",
      data: { revision, title, body },
      metadata: { noRetry: true },
    }))
  }
  async function discard() {
    const current = id.value
    if (await storage.discard() && current === id.value)
      reset()
  }
  function consumed() {
    draftListRevision.value++
    reset()
  }
  function reveal() {
    nextTick(() => {
      const root = target.value
      if (!root)
        return
      const section = choosing.value ? ".destination" : materials.value ? ".materials" : ""
      const shown = section ? root.querySelector(section) : root
      shown?.scrollIntoView({ block: section ? "end" : "nearest" })
    })
  }
  function stop() {
    request?.abort()
    request = undefined
    stage.value = undefined
    pending.value = false
  }
  function reset() {
    storage.reset()
    initialPapers.value = []
    stop()
    id.value++
    draft.value = previous.value = undefined
    instructions.value = []
    transcript.value = last = lookup = error.value = ""
    visible.value = active.value = editing.value = materials.value = clipped.value = false
    choosing.value = saving.value = uncertain.value = false
    initial.value = []
    included = 0
  }
  function resetSession() {
    saved.value = []
    reset()
  }
  onScopeDispose(resetSession)

  function begin() {
    if (visible.value && active.value)
      return
    const current = turns()
    const added = current.slice(included).map(turn => `${turn.user ? t("page.survey.you") : "Aira"} · ${turn.text}`)
    included = current.length
    const full = [transcript.value, ...added].filter(Boolean).join("\n\n")
    clipped.value = clipped.value || full.length > 32000
    transcript.value = full.slice(-32000)
    if (visible.value)
      return
    originalLinks = linksInConversation()
    initial.value = [...originalLinks]
    visible.value = active.value = true
  }
  function adjust(openSources = false) {
    if (locked.value)
      return
    begin()
    active.value = materials.value = true
    choosing.value = false
    nextTick(() => {
      if (openSources)
        picker.value?.expand()
      reveal()
    })
  }
  function resume() {
    begin()
    active.value = true
    focus()
  }
  function pause() {
    if (!locked.value) {
      active.value = choosing.value = materials.value = false
      focus()
    }
  }
  function refine(text: string) {
    return active.value || documentRequestIntent(text)
  }
  function undo() {
    if (!previous.value || locked.value)
      return
    writing.value?.flush()
    const current = draft.value
    draft.value = previous.value
    previous.value = current
    editing.value = false
  }
  async function generate(instruction = t("page.survey.summarize"), reviewed = false) {
    if (locked.value || !instruction.trim())
      return
    const generation = id.value
    writing.value?.flush()
    begin()
    active.value = true
    error.value = ""
    last = instruction.trim()
    choosing.value = false
    const scope = project?.()
    const controller = new AbortController()
    request = controller
    pending.value = true
    await nextTick()
    if (controller.signal.aborted)
      return
    if (!await storage.flush() || controller.signal.aborted) {
      if (generation === id.value)
        stop()
      return
    }
    const base = draft.value ? `${draft.value.title}\n\n${draft.value.body}` : ""
    if (picker.value?.sourceLimit || (clipped.value && !reviewed && !materials.value) || transcript.value.length > 32000 || base.length > 24000 || last.length > 4000) {
      stop()
      if (base.length > 24000)
        error.value = t("page.survey.trimPrevious")
      else if (last.length > 4000)
        error.value = t("page.survey.promptLimit")
      else
        adjust()
      reveal()
      return
    }
    clipped.value = materials.value = editing.value = false
    if (instructions.value.at(-1) !== last)
      instructions.value.push(last)
    const nextLookup = scope && enrichDocument(last) ? last : lookup
    reveal()
    try {
      const result = await previewSurvey({
        chat_document: true,
        draft_id: storage.id,
        draft_revision: storage.meta?.revision || 0,
        parent_chat_id: parent?.(),
        instruction: last,
        conversation: transcript.value,
        previous_draft: base,
        references: (picker.value?.referenceLines || []).filter(line => !originalLinks.has(line) || transcript.value.includes(line)),
        paper_ids: picker.value?.paperIds || [],
        project_id: scope?.projectId,
        conversation_id: scope?.conversationId,
        turn_count: scope?.conversationId ? scope.count : undefined,
        selected_sources: scope?.references.map(({ id, kind, version, revision, current }) => ({ id, kind, version, revision, current })),
        lookup: nextLookup,
        time_zone: Intl.DateTimeFormat().resolvedOptions().timeZone,
        locale: locale.value,
      }, controller.signal, undefined, (value) => {
        if (!controller.signal.aborted)
          stage.value = value
      })
      if (controller.signal.aborted || generation !== id.value)
        return
      lookup = nextLookup
      storage.accept(result.private_draft)
      previous.value = draft.value
      // The stream attaches usage as a non-configurable property. Copy it before Vue proxies the editable draft.
      draft.value = { ...result, contextWindow: result.contextWindow }
    }
    catch (e) {
      if (controller.signal.aborted)
        return
      const status = (e as { response?: { status?: number } }).response?.status
      error.value = t([403, 404, 409].includes(status ?? 0) ? "page.survey.removed" : "page.survey.failed")
    }
    finally {
      if (!controller.signal.aborted) {
        stop()
        reveal()
      }
    }
  }
  return reactive({
    canvasTurns,
    storage,
    edit,
    initialPapers,
    discard,
    consumed,
    progress,
    saved,
    resetSession,
    id,
    visible,
    active,
    materials,
    editing,
    choosing,
    saving,
    uncertain,
    pending,
    locked,
    draft,
    previous,
    error,
    instructions,
    transcript,
    clipped,
    initial,
    target,
    writing,
    picker,
    sourceScope,
    reveal,
    stop,
    reset,
    resume,
    pause,
    adjust,
    refine,
    undo,
    generate,
    retry: () => generate(last || t("page.survey.summarize"), true),
  })
}
