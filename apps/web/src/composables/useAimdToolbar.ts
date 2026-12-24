import type { MaybeRefOrGetter } from "vue"
import { useLocalStorage, useMediaQuery } from "@vueuse/core"
import { computed, toValue } from "vue"

export type AimdWritingPurpose = "document" | "protocol" | "template" | "report" | "agenda" | "minutes" | "description" | "review" | "followup" | "comment"

/** Keep the choice local to this browser, writing context and screen size. */
export function useAimdToolbar(purpose: MaybeRefOrGetter<AimdWritingPurpose>) {
  const narrow = useMediaQuery("(max-width: 640px)")
  const preset = computed(() => ["comment", "followup", "review", "description"].includes(toValue(purpose)) ? "compact" as const : "full" as const)
  const key = computed(() => `aimd-toolbar:${toValue(purpose)}:${narrow.value ? "narrow" : "wide"}`)
  const saved = useLocalStorage<string | null>(key, null, { writeDefaults: false })
  const expanded = computed({
    get: () => saved.value == null
      ? !narrow.value && (preset.value === "full" || toValue(purpose) === "description")
      : saved.value === "1",
    set: (value: boolean) => { saved.value = value ? "1" : "0" },
  })
  return { preset, expanded }
}
