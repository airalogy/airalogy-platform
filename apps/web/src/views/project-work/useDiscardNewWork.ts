import { useDialog } from "naive-ui"
import { useI18n } from "vue-i18n"

// The explicit Cancel action drops only the new item(s) in this composer.
export function useDiscardNewWork() {
  const dialog = useDialog()
  const { t } = useI18n()
  return (meeting = false) => new Promise<boolean>((resolve) => {
    dialog.warning({
      title: t("page.projectWork.discardNewTitle"),
      content: t(meeting ? "page.meetings.discardNewItems" : "page.projectWork.discardNewHint"),
      negativeText: t("page.meetingPlan.keepEditing"),
      positiveText: t("page.projectWork.discardNew"),
      positiveButtonProps: { type: "error" },
      onPositiveClick: () => resolve(true),
      onNegativeClick: () => resolve(false),
      onClose: () => resolve(false),
      onEsc: () => resolve(false),
      onMaskClick: () => resolve(false),
    })
  })
}
