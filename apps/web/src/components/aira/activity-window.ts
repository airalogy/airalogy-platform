import type { ReviewWindow } from "@/service/api/activity-review"
import { periodBounds } from "@/utils/activity-review-period"
import { localDocumentDate } from "@/utils/documentBrowse"

export function shiftDay(day: string, delta: number) {
  const date = new Date(day)
  date.setUTCDate(date.getUTCDate() + delta)
  return date.toISOString().slice(0, 10)
}

export function activityDates(text: string, calendar: boolean, previous?: ReviewWindow, today = localDocumentDate()) {
  const dates = text.match(/\d{4}-\d{2}-\d{2}/g)
  if (dates)
    return { date_from: dates[0]!, date_to: dates[1] || dates[0]! }
  const day = /昨天|yesterday/i.test(text) ? shiftDay(today, -1) : /今天|today/i.test(text) ? today : ""
  if (day)
    return { date_from: day, date_to: day }
  const span = /(?:近|过去|last\s*|past\s*)([一二两三四五六七八九十]|\d+)\s*(天|周|days?|weeks?)/i.exec(text)
  if (span) {
    const n = /^\d+$/.test(span[1]!) ? Number(span[1]) : " 一二三四五六七八九十".indexOf(span[1]!.replace("两", "二"))
    const count = /周|week/i.test(span[2]!) ? n * 7 : n
    if (count < 1 || count > 366)
      throw new Error("range")
    return { date_from: shiftDay(today, 1 - count), date_to: today }
  }
  const month = /(?:上个?|这个?|本)月|(?:last|this) month/i.test(text)
  const week = /[上本这]周|(?:last|this) week/i.test(text)
  if (!month && !week && previous)
    return { date_from: previous.date_from, date_to: previous.date_to }
  if (!month && !week && calendar)
    return { date_from: shiftDay(today, -27), date_to: today }
  const period = periodBounds(month ? "month" : "week", today, /上周|上个?月|last (?:week|month)/i.test(text) ? -1 : 0)
  return { date_from: period.from, date_to: period.to }
}

export function calendarGrid(window: ReviewWindow, points: { day: string, count: number }[]) {
  const counts = new Map<string, number>()
  for (const point of points)
    counts.set(point.day, (counts.get(point.day) || 0) + point.count)
  const max = Math.max(1, ...counts.values())
  const days = []
  for (let day = window.date_from; day <= window.date_to && days.length < 366; day = shiftDay(day, 1)) {
    const count = counts.get(day) || 0
    days.push({ day, count, level: Math.ceil(count / max * 4), weekday: new Date(day).getUTCDay() || 7 })
  }
  return days
}

// Check evidence for both periods in the same permission scope.
export function comparisonDates(previous: ReviewWindow, next: ReviewWindow) {
  if (previous.date_from === next.date_from && previous.date_to === next.date_to) {
    const days = 1 + (Date.parse(previous.date_to) - Date.parse(previous.date_from)) / 86400000
    return { date_from: shiftDay(previous.date_from, -days), date_to: previous.date_to }
  }
  return {
    date_from: previous.date_from < next.date_from ? previous.date_from : next.date_from,
    date_to: previous.date_to > next.date_to ? previous.date_to : next.date_to,
  }
}
