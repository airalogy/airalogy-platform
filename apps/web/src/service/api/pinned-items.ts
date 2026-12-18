import type { ProtocolModels } from "@airalogy/shared/types"
import { request } from "@/service/request"

export enum PinnedResourceType {
  Lab = 1,
  Project = 2,
  Protocol = 3,
  Record = 4,
  Document = 5,
  Work = 6,
  Draft = 7,
}

export type PinnedResource =
  | Api.Lab.LabInfo
  | Api.Project.MyProjectInfo
  | ProtocolModels.ProtocolResponseInfo
  | ProtocolModels.ProjectProtocolInfo

export interface PinnedItem {
  id: number
  resource_type: PinnedResourceType
  resource_id: string
  sort_order: number
  created_at: string
  resource: PinnedResource
}

export interface PinnedItemsResponse {
  items: PinnedItem[]
  total: number
}

export interface PinnedActionResponse {
  success: boolean
}

export async function getPinnedItems(compact = false) {
  return await request<PinnedItemsResponse>({
    url: "/pinned_items",
    method: "GET",
    params: compact ? { compact: true } : undefined,
  })
}

export async function createPinnedItem(payload: {
  resource_type: PinnedResourceType
  resource_id: string
  draft_key?: string
}) {
  const result = await request<PinnedActionResponse>({
    url: "/pinned_items",
    method: "POST",
    data: payload,
  })
  if (!result.error)
    window.dispatchEvent(new Event("workspace-pins-changed"))
  return result
}

export async function deletePinnedItem(pinnedId: number) {
  const result = await request<PinnedActionResponse>({
    url: `/pinned_items/${pinnedId}`,
    method: "DELETE",
  })
  if (!result.error)
    window.dispatchEvent(new Event("workspace-pins-changed"))
  return result
}

export async function reorderPinnedItems(pinnedItemIds: number[]) {
  const result = await request<PinnedActionResponse>({
    url: "/pinned_items/reorder",
    method: "PUT",
    data: {
      pinned_item_ids: pinnedItemIds,
    },
  })
  if (!result.error)
    window.dispatchEvent(new Event("workspace-pins-changed"))
  return result
}
