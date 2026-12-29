import { documentRequest } from "@/service/api/research-documents"
import { createResearchDocumentId } from "@/utils/research-document-id"

export const draftUrl = "/aira/drafts"
export const draftListRevision = ref(0)
export interface DraftMeta {
  id: string
  kind: "document" | "task" | "protocol" | "meeting"
  revision: number
  updated_at: string
  expires_at: string
  versions: { revision: number, at: string }[]
}
export interface DraftResult extends DraftMeta { content: unknown }
type Write = (id: string, revision: number) => Promise<DraftMeta>

// A separate queue per open artifact keeps an old tab or a late response from
// replacing a newer edit. Never reissue a model call on autosave or restoration.
export function usePrivateDraft(load: (content: unknown) => void) {
  function session(meta?: DraftMeta) {
    return shallowReactive({
      id: meta?.id || createResearchDocumentId(),
      meta,
      pending: undefined as Write | undefined,
      running: undefined as Promise<void> | undefined,
      timer: undefined as ReturnType<typeof setTimeout> | undefined,
      failed: false,
      conflict: false,
      loading: false,
    })
  }
  const current = shallowRef(session())
  const meta = computed(() => current.value.meta)
  const saving = computed(() => !!(current.value.running || current.value.pending))
  const busy = computed(() => current.value.loading)
  async function flush(s = current.value): Promise<boolean> {
    clearTimeout(s.timer)
    while (s.running)
      await s.running
    if (s.failed || s.conflict)
      return false
    if (!s.pending)
      return true
    const write = s.pending
    s.pending = undefined
    s.running = write(s.id, s.meta?.revision || 0).then((value) => {
      s.meta = value
      draftListRevision.value++
    }).catch((e) => {
      s.conflict = [403, 404, 409].includes(e?.response?.status)
      s.failed = true
      s.pending ||= write
    }).finally(() => {
      s.running = undefined
    })
    await s.running
    return flush(s)
  }
  function schedule(write: Write, immediate = false) {
    const s = current.value
    clearTimeout(s.timer)
    s.pending = write
    if (immediate)
      return flush(s)
    s.timer = setTimeout(() => void flush(s), 500)
  }
  function reset() {
    const old = current.value
    if (old.pending)
      void flush(old)
    current.value = session()
  }
  function open(result: DraftResult) {
    reset()
    current.value = session(result)
    load(result.content)
  }
  async function preview(version: number) {
    const s = current.value
    if (!s.meta || s.pending || s.running || s.failed || s.loading)
      throw new Error("Draft unavailable")
    return documentRequest<{ title: string, body: string }>({
      url: `${draftUrl}/${s.id}/versions/${version}`,
      params: { revision: s.meta.revision },
    })
  }
  async function restore(version?: number) {
    const s = current.value
    if (s.loading || !s.meta)
      return
    s.loading = true
    try {
      if (version && !await flush(s))
        return
      const url = `${draftUrl}/${s.id}`
      const result = await documentRequest<DraftResult>(version
        ? { url: `${url}/restore/${version}`, method: "POST", params: { revision: s.meta.revision }, metadata: { noRetry: true } }
        : { url })
      if (s === current.value) {
        open(result)
        draftListRevision.value++
      }
    }
    catch { s.conflict = true }
    finally { s.loading = false }
  }
  async function discard() {
    const s = current.value
    if (s.loading)
      return false
    s.loading = true
    clearTimeout(s.timer)
    s.pending = undefined
    try {
      await s.running
      if (s.meta)
        await documentRequest({ url: `${draftUrl}/${s.id}`, method: "DELETE", params: { revision: s.meta.revision } })
      draftListRevision.value++
      return s === current.value
    }
    catch {
      s.conflict = true
      return false
    }
    finally { s.loading = false }
  }
  useEventListener(window, "pagehide", () => void flush())
  useEventListener(window, "beforeunload", (e) => {
    if (saving.value || current.value.failed) {
      void flush()
      e.preventDefault()
      e.returnValue = true
    }
  })
  onScopeDispose(reset)
  return reactive({
    meta,
    saving,
    busy,
    reset,
    open,
    discard,
    restore,
    preview,
    schedule,
    id: computed(() => current.value.id),
    failed: computed(() => current.value.failed),
    conflict: computed(() => current.value.conflict),
    flush: () => flush(),
    retry() {
      current.value.failed = false
      return flush()
    },
    accept(value?: DraftMeta) {
      if (value && value.id === current.value.id) {
        current.value.meta = value
        draftListRevision.value++
      }
    },
  })
}
export type PrivateDraft = ReturnType<typeof usePrivateDraft>
