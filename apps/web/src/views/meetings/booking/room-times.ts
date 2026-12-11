import type { RoomAvailability } from "@/service/api/meeting-rooms"

export interface RoomSlot { room: RoomAvailability, start: number, end: number }

export function localDay(value: Date) {
  return [value.getFullYear(), String(value.getMonth() + 1).padStart(2, "0"), String(value.getDate()).padStart(2, "0")].join("-")
}

export function dayAt(day: string, hour: number) {
  const [year, month, date] = day.split("-").map(Number)
  return new Date(year, month - 1, date, hour).getTime()
}

export function occupiedDuring(room: RoomAvailability, start: number, end: number) {
  return room.occupied.find(b => start < Date.parse(b.end) && end > Date.parse(b.start))
}

export function roomFree(room: RoomAvailability, start: number, end: number) {
  return Number.isFinite(start) && end > start && !occupiedDuring(room, start, end)
}

export function startOptions(room: RoomAvailability, from: number, until: number, minutes: number, now: number) {
  const starts: number[] = []
  const duration = minutes * 60000
  if (duration <= 0 || !Number.isFinite(duration))
    return starts
  for (let s = from; s + duration <= until; s += 30 * 60000) {
    if (s >= now && roomFree(room, s, s + duration))
      starts.push(s)
  }
  return starts
}
