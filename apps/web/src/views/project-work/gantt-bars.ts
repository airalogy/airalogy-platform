import type { ScheduleRow } from "@/utils/workSchedule"
import type Gantt from "frappe-gantt"
import { isOverdue, timelineSpan } from "@/utils/workSchedule"

const svg = "http://www.w3.org/2000/svg"

function add<K extends keyof SVGElementTagNameMap>(group: SVGGElement, tag: K, name: string, hint?: string) {
  const el = document.createElementNS(svg, tag)
  el.classList.add(name)
  if (hint) {
    const title = document.createElementNS(svg, "title")
    title.textContent = hint
    el.append(title)
  }
  group.append(el)
  return el
}

function grip(group: SVGGElement, side: "left" | "right", middle: number, hint: string) {
  const handle = add(group, "rect", "work-grip", hint)
  handle.dataset.side = side
  handle.setAttribute("y", String(middle - 7))
  handle.setAttribute("width", "3")
  handle.setAttribute("height", "14")
  handle.setAttribute("rx", "1.5")
  return handle
}

// Frappe owns the axes and arrows. Keep a geometry anchor for each arrow even
// when the visible shape is a point. Never edit Frappe's task or the saved row.
export function attachBar(
  group: SVGGElement,
  gantt: Gantt,
  row: ScheduleRow,
  today: string,
  controls?: { left: string, right: string, link: string },
) {
  const bar = group.querySelector<SVGRectElement>("rect.bar")!
  const original = timelineSpan(row.planned_start, row.planned_end)!
  const origin = bar.x.baseVal.value
  const day = bar.width.baseVal.value / ((Date.parse(original.end) - Date.parse(original.start)) / 86400000 + 1)
  bar.querySelector("animate")?.remove()
  const middle = bar.y.baseVal.value + bar.height.baseVal.value / 2
  const milestone = row.kind === "milestone"
  group.classList.toggle("is-milestone", milestone)
  const trail = add(group, "path", "open-line")
  const point = add(group, "path", "work-point")
  const left = controls && grip(group, "left", middle, controls.left)
  const right = controls && grip(group, "right", middle, controls.right)
  const dot = controls && add(group, "circle", "work-link-dot", controls.link)
  if (dot) {
    dot.setAttribute("cy", String(middle))
    dot.setAttribute("r", "4")
  }
  const geometry = { x: origin, y: middle, width: bar.width.baseVal.value, point: false, hidden: false }
  const links: (() => void)[] = []
  function paint(from: string | null, to: string | null) {
    const span = timelineSpan(from, to)
    group.style.display = span ? "" : "none"
    geometry.hidden = !span
    if (!span) {
      links.forEach(update => update())
      return
    }
    const { shape, start, end } = span
    const x = origin + day * (Date.parse(start) - Date.parse(original.start)) / 86400000
    const width = day * ((Date.parse(end) - Date.parse(start)) / 86400000 + 1)
    const range = shape === "range"
    const center = x + width - day / 2
    group.dataset.shape = shape
    group.classList.toggle("is-pending", from !== row.planned_start || to !== row.planned_end)
    group.classList.toggle("is-overdue", isOverdue(row.state, to, today))
    point.style.display = range && !milestone ? "none" : ""
    point.setAttribute("transform", `translate(${center},${middle})`)
    point.setAttribute("d", shape === "start" && !milestone
      ? "M -6 0 a 6 6 0 1 0 12 0 a 6 6 0 1 0 -12 0"
      : "M 0 -9 L 9 0 L 0 9 L -9 0 Z")
    trail.setAttribute("d", shape === "start" ? `M ${center + 9} ${middle} h 32` : "")
    if (left && right && dot) {
      const inset = width < 36 ? -8 : 7
      left.style.display = shape === "start" ? "none" : ""
      right.style.display = shape === "due" ? "none" : ""
      left.setAttribute("x", String((range ? x + inset : center - 22) - 1.5))
      right.setAttribute("x", String((range ? x + width - inset : center + 42) - 1.5))
      const connector = range ? x + width + (width < 36 ? 26 : 15) : center + (shape === "start" ? 64 : 23)
      dot.setAttribute("cx", String(connector))
    }
    // Reserve space for the left grip and arrowhead around point markers.
    const anchor = range ? x : center - 21
    const size = range ? width : 42
    if (geometry.x !== anchor || geometry.width !== size || geometry.point !== !range) {
      geometry.x = anchor
      geometry.width = size
      geometry.point = !range
      bar.setAttribute("x", String(anchor))
      bar.setAttribute("width", String(size))
      gantt.get_bar(row.id).update_arrow_position()
    }
    links.forEach(update => update())
  }
  return { bar, day, paint, geometry, links }
}

// Frappe routes from the bottom of a rectangle even when its successor
// is above it. Meet the visible marker and leave space for its resize grip.
export function connectMarkers(root: HTMLElement, bars: Map<string, ReturnType<typeof attachBar>>) {
  for (const path of root.querySelectorAll<SVGPathElement>("path[data-from][data-to]")) {
    const source = bars.get(path.dataset.from!)
    const target = bars.get(path.dataset.to!)
    if (!source || !target)
      continue
    const align = () => {
      const a = source.geometry
      const b = target.geometry
      path.style.display = a.hidden || b.hidden ? "none" : ""
      if (!a.point && !b.point)
        return
      const x = a.x + a.width / 2
      const end = b.x - 12
      if (end - x < 10)
        return // Leave backwards or overlapping routes to Frappe.
      const dir = Math.sign(b.y - a.y)
      const y = a.y + dir * (a.point ? 9 : 15)
      path.setAttribute("d", `M ${x} ${y} V ${b.y - dir * 6} Q ${x} ${b.y} ${x + 6} ${b.y} H ${end} m -4 -4 l 4 4 -4 4`)
    }
    source.links.push(align)
    target.links.push(align)
  }
}
