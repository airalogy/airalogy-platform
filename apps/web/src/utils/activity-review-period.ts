export type CalendarPeriod = "week" | "month" | "year"

const dayMs = 86_400_000
const iso = (d: Date) => d.toISOString().slice(0, 10)

// The anchor is already a date in the viewer's timezone. UTC calendar arithmetic
// preserves that date across DST transitions and does not assume 24-hour local days.
export function periodBounds(period: CalendarPeriod, anchor: string, shift = 0) {
  const first = new Date(anchor)
  if (period === "week") {
    first.setUTCDate(first.getUTCDate() - (first.getUTCDay() + 6) % 7 + shift * 7)
    return { from: iso(first), to: iso(new Date(first.getTime() + 6 * dayMs)) }
  }
  first.setUTCDate(1)
  if (period === "year")
    first.setUTCFullYear(first.getUTCFullYear() + shift, 0)
  else
    first.setUTCMonth(first.getUTCMonth() + shift)
  const next = new Date(first)
  next.setUTCMonth(next.getUTCMonth() + (period === "year" ? 12 : 1))
  return { from: iso(first), to: iso(new Date(next.getTime() - dayMs)) }
}
