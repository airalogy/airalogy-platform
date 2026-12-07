import { request } from "../request"

export type OwnershipOutcome = "pending" | "accepted" | "cancelled" | "declined" | "expired"

interface Transfer {
  id: string
  previous_owner: string
  successor: string
  is_recipient: boolean
  status: OwnershipOutcome
  recovery: boolean
  created_at: string
  expires_at: string
  closed_at: string | null
}

interface OwnershipStatus {
  can_start: boolean
  candidates: { id: string, username: string, name: string }[]
  transfers: Transfer[]
}

const path = "/instance/ownership"

export function getOwnership() {
  return request<OwnershipStatus>({ url: path })
}

export function proposeOwnership(successorId: string, password: string) {
  return request({ url: path, method: "POST", data: { successor_id: successorId, password } })
}

export function acceptOwnership(id: string, password: string) {
  return request({ url: `${path}/${id}/accept`, method: "POST", data: { password } })
}

export function cancelOwnership(id: string) {
  return request({ url: `${path}/${id}/cancel`, method: "POST" })
}
