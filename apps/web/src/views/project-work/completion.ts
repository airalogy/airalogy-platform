import type { Task } from "@/service/api/meeting-workspace"
import type { ProjectWork, WorkState } from "@/service/api/project-work"
import { workspaceSave } from "@/service/api/meeting-workspace"
import { moveProjectWork } from "@/service/api/project-work"
import { useEventBus } from "@vueuse/core"
import { useMessage } from "naive-ui"
import { h } from "vue"
import { useI18n } from "vue-i18n"

// A toast can outlive the drawer or the last card on a filtered board.
const undoKey = Symbol("work-completion-undone")
export function onDetachedUndo(refresh: (item: ProjectWork | Task) => void) {
  useEventBus<ProjectWork | Task>(undoKey).on(refresh)
}

export function useCompletionUndo() {
  const detached = useEventBus<ProjectWork | Task>(undoKey)
  const message = useMessage()
  const { t } = useI18n()
  let live = true
  onUnmounted(() => {
    live = false
  })

  return (before: ProjectWork | Task, refresh: () => void) => {
    if (before.state === "done" || before.state === "cancelled")
      return
    let toast: ReturnType<typeof message.success>
    const undo = async () => {
      toast.destroy()
      // Never overwrite intervening edits, even if a refresh has already fetched them.
      const meta = { request_id: crypto.randomUUID(), expected_revision: before.revision + 1, state: before.state as WorkState }
      const reason = t("page.actions.undone")
      try {
        const restored = "project_id" in before
          ? await moveProjectWork(before.id, { ...meta, change_reason: reason, blocker: before.state === "blocked" ? before.blocker : undefined })
          : await workspaceSave<Task>(`/meeting-workspace/tasks/${before.id}`, "PATCH", { ...meta, note: reason })
        message.success(reason)
        window.dispatchEvent(new Event("workspace-work-changed"))
        if (live)
          refresh()
        else
          detached.emit(restored)
      }
      catch (e) {
        message.error(t((e as { response?: { status?: number } }).response?.status === 409 ? "page.actions.conflict" : "page.actions.saveError"))
      }
    }
    toast = message.success(() => h("span", [
      t("page.actions.finished"),
      h("button", { "type": "button", "class": "ml-3 text-primary", "data-testid": "undo-work", "onClick": undo }, t("page.actions.undo")),
    ]), { duration: 9000, closable: true })
  }
}
