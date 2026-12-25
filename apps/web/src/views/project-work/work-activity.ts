import type { WorkEvent, WorkEvidence, WorkState } from "@/service/api/project-work"

const kinds = ["comment", "progress", "decision", "test", "acceptance"] as const
export type ActivityKind = typeof kinds[number]
export type FollowMode = ActivityKind | WorkState | "schedule"

export function isActivity(mode: string): mode is ActivityKind {
  return (kinds as readonly string[]).includes(mode)
}

export function resultsFor(mode: FollowMode, canApprove: boolean) {
  switch (mode) {
    case "decision": return canApprove ? ["proposed", "adopted"] : ["proposed"]
    case "test": return ["passed", "failed", "inconclusive"]
    case "acceptance": return canApprove ? ["accepted", "rejected"] : []
    default: return []
  }
}

export function blankActivity() {
  return {
    kind: "comment" as FollowMode,
    body: "",
    rationale: "",
    scope: "",
    outcome: null as string | null,
    occurred: "",
    supersedes: null as string | null,
    replyTo: null as string | null,
    evidence: [] as WorkEvidence[],
  }
}

type Draft = ReturnType<typeof blankActivity>

export function hasActivityInput(draft: Draft) {
  return !!(draft.body.trim() || draft.rationale.trim() || draft.scope.trim() || draft.outcome
    || draft.occurred || draft.supersedes || draft.evidence.length)
}

// Old activity drafts use these same fields. Never restore a draft as a state transition.
export function readActivityDraft(value: string, canApprove: boolean) {
  const data = JSON.parse(value)
  if (!data || !isActivity(data.kind) || (data.kind === "acceptance" && !canApprove))
    return
  const draft = blankActivity()
  draft.kind = data.kind
  for (const key of ["body", "rationale", "scope", "occurred"] as const) {
    if (typeof data[key] === "string")
      draft[key] = data[key]
  }
  if (resultsFor(draft.kind, canApprove).includes(data.outcome))
    draft.outcome = data.outcome
  if (draft.kind === "decision" && typeof data.supersedes === "string")
    draft.supersedes = data.supersedes
  if (draft.kind === "comment" && typeof data.replyTo === "string")
    draft.replyTo = data.replyTo
  if (Array.isArray(data.evidence))
    draft.evidence = data.evidence.filter((entry: WorkEvidence) => entry && typeof entry.kind === "string")
  return draft
}

export function validActivity(draft: Draft, canApprove: boolean) {
  if (!isActivity(draft.kind) || !draft.body.trim() || draft.body.length > 20000 || draft.evidence.some(link => link.available === false))
    return false
  if (draft.occurred && !Number.isFinite(Date.parse(draft.occurred)))
    return false
  if (draft.kind === "comment" || draft.kind === "progress")
    return true
  return !!(draft.outcome && resultsFor(draft.kind, canApprove).includes(draft.outcome)
    && draft.rationale.trim() && draft.evidence.length && (draft.kind === "decision" || draft.occurred))
}

export function activityPayload(draft: Draft) {
  const decision = draft.kind === "decision"
  const requiresResult = decision || draft.kind === "test" || draft.kind === "acceptance"
  return {
    kind: draft.kind,
    body: draft.body,
    occurred_at: draft.occurred ? new Date(draft.occurred).toISOString() : null,
    evidence: draft.evidence,
    reply_to: draft.kind === "comment" ? draft.replyTo : null,
    outcome: requiresResult ? draft.outcome : null,
    rationale: requiresResult ? draft.rationale : "",
    scope: decision ? draft.scope : "",
    supersedes: decision ? draft.supersedes : null,
  }
}

export function decisionsToReplace(events: WorkEvent[], outcome: string | null) {
  const replaced = new Set(events.map(event => event.payload.supersedes))
  return events.filter(event => event.kind === "decision" && !replaced.has(event.id)
    && (event.payload.outcome !== "adopted" || outcome === "adopted"))
}
