import type { ContextUsage } from "@airalogy/components/chat/modules/context-window"
import type { AiraStage, ReadingProgress, ReadingReceipt } from "../request/aira-stream"
import type { AiraReference } from "./meetings"
import type { DocumentContent, ResearchDocument } from "./research-documents"
import { aimdBody } from "@/utils/aimdBody"
import { airaSkillPath } from "@airalogy/shared/utils/aira-skills"
import { airaTurn } from "../request/aira-stream"
import { documentRequest, getEditDraft, previewResearchDocument, saveEditDraft, saveResearchDocument } from "./research-documents"

export interface SurveyDraft {
  private_draft?: import("@/components/aira/private-draft").DraftMeta
  contextWindow?: ContextUsage
  reading?: ReadingReceipt
  answer?: string
  title: string
  body: string
  sources?: { label: string, excerpt: string, href?: string }[]
}
export interface SurveyInput {
  draft_id?: string
  draft_revision?: number
  parent_chat_id?: string
  chat_document?: boolean
  conversation_id?: string
  turn_count?: number
  selected_sources?: Pick<AiraReference, "id" | "version" | "kind" | "current" | "revision">[]
  lookup?: string
  time_zone?: string
  continuation?: string
  read_all?: boolean
  selection?: number[]
  instruction: string
  conversation: string
  previous_draft: string
  references: string[]
  paper_ids: string[]
  document_id?: string
  expected_revision?: number
  edit_token?: string
  conversational?: boolean
  project_id?: string
  locale: string
}

export function previewSurvey(input: SurveyInput, signal: AbortSignal, reading?: (event: ReadingProgress) => void, progress?: (stage: AiraStage) => void) {
  if ((input.document_id && reading) || input.chat_document)
    return airaTurn<SurveyDraft>(airaSkillPath("survey-note-draft"), input, signal, progress, reading)
  return documentRequest<SurveyDraft>({
    url: airaSkillPath("survey-note-draft"),
    method: "POST",
    data: input,
    signal,
    timeout: 100_000,
    metadata: { noRetry: true },
  })
}

export function appendResearch(body: string, draft: SurveyDraft) {
  return [body, `## ${draft.title.trim()}\n\n${draft.body}`].filter(Boolean).join("\n\n")
}

// Reading uses the shared revision as context. Never send a hidden private
// draft to the model, and never overwrite it when accepting a reader preview.
export async function addReaderResearch(doc: ResearchDocument, draft: SurveyDraft, summary: string) {
  const personal = doc.scope_type === "personal" && doc.state === "draft"
  const working = personal ? null : (await getEditDraft(doc.id)).draft
  if (working && working.base_revision !== doc.revision)
    throw Object.assign(new Error("Stale working copy"), { response: { status: 409 } })
  const source = working?.content || doc
  const content: DocumentContent = {
    title: source.title,
    kind: source.kind,
    body_format: "aimd",
    record_data: source.record_data,
    file_ids: source.file_ids,
    tags: source.tags,
    collection: source.collection,
    occurred_at: source.occurred_at,
    body: appendResearch(aimdBody(source.body, source.body_format), draft),
  }
  if (!personal) {
    await saveEditDraft(doc.id, doc.revision, working?.token, content)
    return
  }
  const update = { ...content, expected_revision: doc.revision, change_summary: summary }
  const preview = await previewResearchDocument(doc.id, update)
  await saveResearchDocument(doc.id, { ...update, preview_digest: preview.preview_digest })
}
