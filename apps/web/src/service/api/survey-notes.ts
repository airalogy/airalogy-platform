import type { ResearchDocument } from "./research-documents"
import { aimdBody } from "@/utils/aimdBody"
import { airaSkillPath } from "@airalogy/shared/utils/aira-skills"
import { documentRequest, getResearchDocument, previewResearchDocument, saveResearchDocument } from "./research-documents"

export interface SurveyDraft {
  title: string
  body: string
  sources?: { label: string, excerpt: string }[]
}
export interface SurveyInput {
  instruction: string
  conversation: string
  previous_draft: string
  references: string[]
  paper_ids: string[]
  document_id?: string
  expected_revision?: number
  project_id?: string
  locale: string
}

export function previewSurvey(input: SurveyInput, signal: AbortSignal) {
  return documentRequest<SurveyDraft>({ url: airaSkillPath("survey-note-draft"), method: "POST", data: input, signal })
}

export async function appendSurvey(doc: ResearchDocument, draft: SurveyDraft, summary: string) {
  const content = {
    title: doc.title,
    kind: doc.kind,
    body_format: "aimd" as const,
    record_data: doc.record_data,
    file_ids: doc.file_ids,
    tags: doc.tags,
    collection: doc.collection,
    occurred_at: doc.occurred_at,
    body: [aimdBody(doc.body, doc.body_format), `## ${draft.title.trim()}\n\n${draft.body}`].filter(Boolean).join("\n\n"),
    expected_revision: doc.revision,
    change_summary: summary,
  }
  try {
    const preview = await previewResearchDocument(doc.id, content)
    return await saveResearchDocument(doc.id, { ...content, preview_digest: preview.preview_digest })
  }
  catch (err) {
    // A lost save response may be retried. Recognize the exact resulting revision.
    const latest = await getResearchDocument(doc.id).catch(() => undefined)
    if (latest?.revision === doc.revision + 1 && latest.body === content.body)
      return latest
    throw err
  }
}
