// A historical edit has a snapshot too. Only pass a state for a real transition.
export function workActivityKey(kind: string, state?: unknown, previous?: unknown) {
  const action = kind.replace(/^work\./, "")
  if (action === "updated" && typeof state === "string") {
    if ((previous === "done" || previous === "cancelled") && state !== "cancelled" && state !== "done")
      return "page.projectWork.transitions.pending"
    if (state === "pending" && previous && previous !== "on_hold")
      return "page.projectWork.transitions.reset"
    const resumed = previous === "on_hold" && (state === "pending" || state === "in_progress")
    return `page.projectWork.transitions.${resumed ? "resume" : state}` as I18n.I18nKey
  }
  return `page.projectWork.events.${action}` as I18n.I18nKey
}
