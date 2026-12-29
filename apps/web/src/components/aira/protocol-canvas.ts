import type { CanvasSession, CanvasTurn } from "./canvas"
import type { PrivateDraft } from "./private-draft"
import type { ProtocolTurn } from "./tools"
import { $t } from "@/locales"
import { validateProtocolSources } from "@/service/api/protocol-generate"

/** Protocol text can change freely in a private draft. Only a check of the
 * exact current source permits a handoff to the package editor. */
export function useProtocolCanvas(
  current: () => ProtocolTurn | undefined,
  storage: PrivateDraft,
  persist: (value: ProtocolTurn, manual: boolean) => void,
  locked: () => boolean,
) {
  const canvasTurns = ref<CanvasTurn[]>([])
  const checking = ref(false)
  const unavailable = ref(false)
  let timer: ReturnType<typeof setTimeout> | undefined
  let sequence = 0
  function cancel() {
    clearTimeout(timer)
    sequence++
    checking.value = false
    unavailable.value = false
  }
  watch(current, (turn) => {
    cancel()
    canvasTurns.value = []
    // A resumed manual edit may predate its check. Recompute the result locally
    // in the session without creating an extra content version or renewing TTL.
    if (turn && !turn.valid && !turn.diagnostic)
      void check()
  }, { flush: "sync" })
  onScopeDispose(cancel)
  async function check() {
    cancel()
    const turn = current()
    if (!turn || !turn.content.trim())
      return false
    const run = sequence
    const content = turn.content
    checking.value = true
    try {
      const { data, error } = await validateProtocolSources([{ path: "protocol.aimd", content, type: "aimd" }])
      if (run !== sequence || turn !== current() || content !== turn.content)
        return false
      const valid = !error && data?.status === "valid"
      unavailable.value = !!error || !data || data.status === "unavailable"
      const diagnostic = data?.diagnostics?.[0]?.message
      turn.valid = valid
      turn.diagnostic = diagnostic
      return valid
    }
    catch {
      if (run === sequence && turn === current()) {
        unavailable.value = true
        turn.valid = false
      }
      return false
    }
    finally {
      if (run === sequence)
        checking.value = false
    }
  }
  const draft = computed(() => {
    const turn = current()
    if (turn) {
      return {
        get title() { return turn.title },
        get body() { return turn.content },
      }
    }
  })
  const session = reactive({
    storage,
    draft,
    canvasTurns,
    get locked() { return locked() || storage.busy },
    edit(field: "title" | "body", text: string) {
      const turn = current()
      if (!turn || locked() || storage.busy || draft.value?.[field] === text)
        return
      if (field === "title") {
        turn.title = text
      }
      else {
        cancel()
        turn.content = text
        turn.valid = false
        turn.diagnostic = undefined
        timer = setTimeout(() => void check(), 700)
      }
      persist(turn, true)
    },
    protocol: {
      get valid() { return current()?.valid ?? false },
      get diagnostic() { return unavailable.value ? $t("editor.validation.unavailable") : current()?.diagnostic },
      checking,
      check,
    },
  })
  return session satisfies CanvasSession
}
