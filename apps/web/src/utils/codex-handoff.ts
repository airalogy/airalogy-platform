export type HandoffKind = "meeting" | "work" | "analysis"

const uuid = /^[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}$/i
const sources = {
  meeting: ["get_meeting", "id"],
  work: ["get_project_work", "id"],
  analysis: ["get_external_analysis", "run_id"],
} as const

// Only canonical identifiers cross the app boundary. The title, body, current
// URL, connection details and server-supplied instructions never enter a link.
export function handoffReference(kind: HandoffKind, projectId: string, id: string) {
  if (!uuid.test(projectId) || !uuid.test(id))
    return null
  const [tool, parameter] = sources[kind]
  return { project: projectId, source: `${tool}(${parameter}="${id}")` }
}

// This is a local workspace hint, not an arbitrary deep link or filesystem path.
// Accept credential-free HTTPS repository URLs with an owner and repository.
export function validRepo(value: string) {
  if (value.length > 300 || !/^https:\/\/[\w.-]+(?::\d+)?(?:\/[\w.-]+){2,}\/?$/.test(value))
    return false
  try {
    return new URL(value).href === value
  }
  catch {
    return false
  }
}

export function codexLink(prompt: string, repo: string) {
  if (!prompt || (repo && !validRepo(repo)))
    return null
  const origin = repo ? `&originUrl=${encodeURIComponent(repo)}` : ""
  return `codex://threads/new?prompt=${encodeURIComponent(prompt)}${origin}`
}

export function writingReference(project: string, handoff: string, multi: boolean) {
  if (!uuid.test(project) || !uuid.test(handoff))
    return null
  const target = multi ? `project_id="${project}", ` : ""
  return { project, source: `read_writing_context(${target}handoff_id="${handoff}")` }
}
