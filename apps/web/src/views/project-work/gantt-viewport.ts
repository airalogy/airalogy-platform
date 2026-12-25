import type Gantt from "frappe-gantt"
import type { attachBar } from "./gantt-bars"

// The library normally updates the sticky month/year in bind_bar_events.
// Its centered week labels can fall outside a narrow viewport. Keep the
// date range inside the visible part of each week without moving its ticks.
export function timelineViewport(root: HTMLElement, gantt: Gantt, weekly: boolean, bars: Iterable<ReturnType<typeof attachBar>>) {
  const scroller = root.querySelector<HTMLElement>(".gantt-container")!
  const headings = Array.from(scroller.querySelectorAll<HTMLElement>(".upper-text"))
  const column = Number.parseFloat(scroller.style.getPropertyValue("--gv-column-width"))
  const weeks = weekly
    ? Array.from(scroller.querySelectorAll<HTMLElement>(".lower-text"), (el, i) => {
      const start = new Date(gantt.gantt_start)
      start.setDate(start.getDate() + i * 7)
      const end = new Date(start)
      end.setDate(end.getDate() + 6)
      const short = `${start.getDate()}–${end.getDate()}`
      const long = start.getMonth() === end.getMonth() ? short : `${start.getMonth() + 1}/${start.getDate()} – ${end.getMonth() + 1}/${end.getDate()}`
      return { el, long, short, left: i * column }
    })
    : []

  let first = Infinity
  let last = 0
  for (const { bar } of bars) {
    first = Math.min(first, bar.x.baseVal.value)
    last = Math.max(last, bar.x.baseVal.value + bar.width.baseVal.value)
  }
  function sync() {
    const x = scroller.scrollLeft
    const width = scroller.clientWidth
    const current = headings.findLast(h => Number.parseFloat(h.style.left) <= x + 24) ?? headings[0]
    for (const heading of headings)
      heading.classList.toggle("current-upper", current === heading)
    if (!weeks.length || !column)
      return
    const from = Math.max(0, Math.floor(x / column))
    const to = Math.min(weeks.length, Math.ceil((x + width) / column))
    for (let i = from; i < to; i++) {
      const { el, left, short, long } = weeks[i]
      const visible = Math.max(left, x)
      const size = Math.min(left + column, x + width) - visible
      el.style.margin = "0"
      el.style.left = `${visible + 3}px`
      el.style.width = `${Math.max(0, size - 6)}px`
      el.textContent = size < 42 ? "" : size < 82 ? short : long
    }
  }
  function fit() {
    const width = scroller.clientWidth
    const span = last - first
    if (width && Number.isFinite(first) && (span + 10 <= width || !root.querySelector(".current-date-highlight"))) {
      const margin = Math.max(6, (width - span) / 2)
      scroller.scrollTo({ left: first - margin, behavior: "instant" })
    }
    sync()
  }
  fit()
  return { fit, sync }
}
