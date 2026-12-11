import { documentRequest } from "./research-documents"

export interface MeetingRoomDetails { name: string, address: string, capacity: number | null, active: boolean }
export interface MeetingRoom extends MeetingRoomDetails { id: string, busy: boolean }
function directory(lab: string) {
  return `/meeting-workspace/organizations/${lab}/meeting-rooms`
}
export function listMeetingRooms(lab: string, params: { manage?: boolean, start?: string, end?: string, meeting?: string } = {}) {
  return documentRequest<MeetingRoom[]>({ url: directory(lab), params })
}
export function saveMeetingRoom(lab: string, data: MeetingRoomDetails, id?: string) {
  return documentRequest<MeetingRoom>({ url: directory(lab) + (id ? `/${id}` : ""), method: id ? "PUT" : "POST", data })
}
export function roomErrorKey(error: unknown) {
  const detail = (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  if (detail === "Meeting room is already booked for this time")
    return "roomConflict"
  if (detail === "Meeting room is unavailable")
    return "roomUnavailable"
  if (detail === "A meeting room with this name already exists")
    return "roomDuplicate"
  return undefined
}

export interface RoomAvailability extends MeetingRoomDetails { id: string, occupied: { start: string, end: string }[] }
export function getRoomAvailability(lab: string, start: string, end: string, meeting?: string) {
  return documentRequest<RoomAvailability[]>({ url: `${directory(lab)}/availability`, params: { start, end, meeting } })
}
