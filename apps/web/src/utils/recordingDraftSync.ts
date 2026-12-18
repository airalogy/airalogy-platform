import { documentRequest } from "@/service/api/research-documents"
import {
  deleteRecordDraft,
  getRecordDraft,
  listRecordDrafts,
  type RecordDraft,
  storeSyncedDraft,
} from "./recordDrafts"

interface RemoteDraft extends RecordDraft {
  revision: number
  deleted?: boolean
}
const root = "/recording-drafts"
const queues = new Map<string, Promise<unknown>>()
const versions = new Map<string, number>()
const conflictCopies = new Map<string, string>()
const token = (user: string, p: string, k: string) => [user, p, k].join(":")
function serialize<T>(key: string, work: () => Promise<T>): Promise<T> {
  const next = (queues.get(key) || Promise.resolve()).catch(() => {}).then(work)
  queues.set(key, next)
  void next
    .finally(() => {
      if (queues.get(key) === next)
        queues.delete(key)
    })
    .catch(() => {})
  return next
}
const receiptKey = (user: string) => `airalogy.pending-draft-removals.${user}`
function removals(user: string): Record<string, { protocol: string, key: string, revision: number, submitted?: string }> {
  return JSON.parse(localStorage.getItem(receiptKey(user)) || "{}")
}
function markRemoval(user: string, protocol: string, key: string, revision: number | null, submitted?: string) {
  const receipts = removals(user)
  if (revision === null)
    delete receipts[token(user, protocol, key)]
  else receipts[token(user, protocol, key)] = { protocol, key, revision, submitted }
  localStorage.setItem(receiptKey(user), JSON.stringify(receipts))
}
function status(e: unknown) {
  const o = e as { response?: { status?: number }, status?: number }
  return o?.response?.status || o?.status
}
async function put(protocol: string, key: string, revision: number, content: unknown, submitted?: string) {
  return documentRequest<{ revision: number }>({
    url: `${root}/${protocol}/${encodeURIComponent(key)}`,
    method: "PUT",
    data: { revision, content, submitted_record_id: submitted },
  })
}
export function removeServerDraft(user: string, protocol: string, key: string, base: number, submitted?: string) {
  const id = token(user, protocol, key)
  markRemoval(user, protocol, key, base, submitted)
  return serialize(id, async () => {
    const revision = versions.get(id) ?? base
    markRemoval(user, protocol, key, revision, submitted)
    try {
      const removed = await put(protocol, key, revision, null, submitted)
      markRemoval(user, protocol, key, null)
      versions.set(id, removed.revision)
      window.dispatchEvent(new Event("workspace-drafts-changed"))
    }
    catch (e) {
      // A different device retained newer edits. Keep its version available for recovery.
      if (status(e) === 409)
        markRemoval(user, protocol, key, null)
      else throw e
    }
  })
}
async function readRemote(protocol?: string) {
  return (
    await documentRequest<{ items: RemoteDraft[] }>({
      url: root,
      params: protocol ? { protocol_id: protocol } : undefined,
    })
  ).items
}
export async function homeDrafts(user: string) {
  const local = listRecordDrafts(user)
  try {
    const pending = removals(user)
    const rows = (await readRemote()).filter(r => !pending[token(user, r.protocolId, r.draftId)])
    const merged = new Map(
      rows.filter(r => !r.deleted).map(r => [`${r.protocolId}:${r.draftId}`, r as RecordDraft]),
    )
    const retired = new Set(rows.filter(r => r.deleted).map(r => `${r.protocolId}:${r.draftId}`))
    for (const r of local) {
      const k = `${r.protocolId}:${r.draftId}`
      if (retired.has(k) && r.timestamp === r.syncedAt)
        continue
      if (!merged.has(k) || r.timestamp > (merged.get(k)?.timestamp || 0))
        merged.set(k, r)
    }
    return [...merged.values()]
  }
  catch {
    return local
  }
}
export async function restoreServerDrafts(user: string, protocol: string) {
  const pending = Object.values(removals(user)).filter(r => r.protocol === protocol)
  await Promise.allSettled(pending.map(r => removeServerDraft(user, r.protocol, r.key, r.revision, r.submitted)))
  const rows = await readRemote(protocol)
  for (const remote of rows) {
    const id = token(user, protocol, remote.draftId)
    if (removals(user)[id] || queues.has(id))
      continue
    conflictCopies.delete(id)
    const local = getRecordDraft(user, protocol, remote.draftId)
    if (local && local.revision === remote.revision && local.timestamp !== local.syncedAt) {
      versions.set(id, remote.revision)
      continue
    }
    if (local && local.timestamp !== local.syncedAt && local.revision !== remote.revision) {
      storeSyncedDraft(user, { ...local, draftId: crypto.randomUUID(), revision: 0, syncedAt: undefined })
    }
    if (remote.deleted)
      deleteRecordDraft(user, protocol, remote.draftId)
    else storeSyncedDraft(user, { ...remote, syncedAt: remote.timestamp })
    versions.set(id, remote.revision)
  }
}
export function syncRecordingDraft(user: string, local: RecordDraft) {
  const id = token(user, local.protocolId, local.draftId)
  if (!versions.has(id))
    versions.set(id, local.revision || 0)
  return serialize(id, async () => {
    const writeKey = conflictCopies.get(id) || local.draftId
    const writeId = token(user, local.protocolId, writeKey)
    const content = {
      data: local.data,
      scope: local.scope || {},
      simulatedFields: local.simulatedFields || [],
      timestamp: local.timestamp,
    }
    try {
      const { revision } = await put(local.protocolId, writeKey, versions.get(writeId) || 0, content)
      versions.set(writeId, revision)
      const current = getRecordDraft(user, local.protocolId, writeKey)
      if (current)
        storeSyncedDraft(user, { ...current, revision, syncedAt: local.timestamp })
      return { state: "cloud" as const }
    }
    catch (e) {
      if (status(e) !== 409)
        return { state: "local" as const }
      const key = crypto.randomUUID()
      conflictCopies.set(id, key)
      const latest = getRecordDraft(user, local.protocolId, local.draftId)
      const copy = latest && latest.timestamp > local.timestamp ? latest : local
      storeSyncedDraft(user, { ...copy, draftId: key, revision: 0, syncedAt: undefined })
      try {
        const remote = (await readRemote(local.protocolId)).find(r => r.draftId === local.draftId)
        if (remote && getRecordDraft(user, local.protocolId, local.draftId)?.timestamp === copy.timestamp) {
          if (remote.deleted)
            deleteRecordDraft(user, local.protocolId, local.draftId)
          else storeSyncedDraft(user, { ...remote, syncedAt: remote.timestamp })
          versions.set(id, remote.revision)
        }
      }
      catch {
        /* The conflict copy already exists on this device. */
      }
      return { state: "conflict" as const, key }
    }
  })
}
