export interface Booking {
  mode: "onsite" | "link" | "feishu"
  ends_at: string
  room_id?: string
  location: string
  join_url: string
}

export function nextStart(now = Date.now()) {
  return new Date((Math.floor(now / 1800000) + 1) * 1800000).toISOString()
}

export function defaultBooking(start: string): Booking {
  return { mode: "onsite", ends_at: new Date(Date.parse(start) + 3600000).toISOString(), location: "", join_url: "" }
}

export function localInput(iso?: string | null) {
  if (!iso)
    return ""
  const d = new Date(iso)
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}

export function bookingError(b: Booking, start?: string | null) {
  if (!start || !b.ends_at || !(Date.parse(b.ends_at) > Date.parse(start)))
    return "interval"
  if (b.mode === "link") {
    try {
      const url = new URL(b.join_url)
      if (url.protocol !== "https:" || !url.hostname || url.username || url.password || /[\s\\]/u.test(b.join_url))
        return "invalidLink"
    }
    catch { return "invalidLink" }
  }
  return ""
}
