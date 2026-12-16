import { request } from "../request"

export interface Release {
  version: string
  created_at: string
  publisher: string | null
  notes: string | null
  records: number | null
  changes: Record<string, number>
  compatibility: string | null
}

interface SourceFile {
  sha256: string
  size: number
}

export interface Comparison {
  base: string
  target: string
  schema: {
    status: string
    changes: { path: string, kind: string, classification: string, before?: unknown, after?: unknown }[]
  }
  calculations_changed: boolean
  structure_changed: string[]
  files: {
    unchanged: number
    changes: { path: string, status: string, diff: string, before: SourceFile | null, after: SourceFile | null }[]
  } | null
}

export interface SourceUsage {
  versions: number
  entries: number
  logical_bytes: number
  unique_bytes: number
  files: (SourceFile & { uses: { path: string, version: string }[] })[]
}

export function getSourceUsage(id: string, signal: AbortSignal) {
  return request<SourceUsage>({
    url: `/protocols/${id}/releases/files`,
    signal,
    metadata: { showError: false },
  })
}

export function getReleases(id: string, signal: AbortSignal) {
  return request<{ versions: Release[], latest: string, can_edit: boolean }>({
    url: `/protocols/${id}/releases`,
    signal,
    metadata: { showError: false },
  })
}

export function compareReleases(id: string, base: string, target: string, signal: AbortSignal) {
  return request<Comparison>({
    url: `/protocols/${id}/releases/compare`,
    params: { base, target },
    signal,
    metadata: { showError: false },
  })
}
