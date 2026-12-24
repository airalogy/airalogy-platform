import type { DependencyItem } from "./dependency-graph"
import dagre from "@dagrejs/dagre"

interface Edge { from: string, to: string, path: string }
interface Placement { x: number, y: number, width: number, height: number }
const height = 114
const gap = 16

export function dependencyLayout(items: DependencyItem[], width: number) {
  const positions = new Map<string, Placement>()
  const edges: Edge[] = []
  const ids = new Set(items.map(item => item.id))
  const links = items.flatMap(item => item.parents.flatMap(from => from && ids.has(from) ? [{ from, to: item.id }] : []))
  const vertical = width < 510
  if (vertical || !links.length) {
    // A single column avoids horizontal panning on phones. Fan-outs share a rail.
    const sources = new Map<string, number>()
    const rail = links.length ? Math.min(40, Math.max(28, Math.round(width * 0.13))) : 0
    items.forEach((item, i) => {
      positions.set(item.id, { x: rail, y: i * (height + gap), width: Math.max(1, width - rail), height })
    })
    for (const link of links) {
      const { from, to } = link
      if (!sources.has(from))
        sources.set(from, sources.size % 3)
      const track = 3 + sources.get(from)! * 6
      const start = positions.get(from)!.y + height * 0.68
      const end = positions.get(to)!.y + height * 0.32
      edges.push({ ...link, path: `M ${rail} ${start} H ${track} V ${end} H ${rail - 2}` })
    }
    return { vertical, width, height: Math.max(0, items.length * (height + gap) - gap), positions, edges }
  }

  const graph = new dagre.graphlib.Graph()
  const ranksep = Math.min(98, Math.round(width * 0.12))
  const nodeWidth = Math.min(282, Math.floor((width - ranksep) / 2))
  graph.setGraph({ rankdir: "LR", ranker: "longest-path", nodesep: gap, ranksep })
  graph.setDefaultEdgeLabel(() => ({}))
  for (const { id } of items)
    graph.setNode(id, { width: nodeWidth, height })
  for (const { from, to } of links)
    graph.setEdge(from, to)
  dagre.layout(graph)
  for (const { id } of items) {
    const node = graph.node(id)
    positions.set(id, { x: node.x - nodeWidth / 2, y: node.y - height / 2, width: nodeWidth, height })
  }
  for (const link of links) {
    const start = graph.node(link.from)
    const end = graph.node(link.to)
    const left = start.x + nodeWidth / 2
    const right = end.x - nodeWidth / 2 - 2
    const points = graph.edge(link.from, link.to).points
    const middle = (left + right) / 2
    const path = points.length <= 3
      ? `M ${left} ${start.y} C ${middle} ${start.y}, ${middle} ${end.y}, ${right} ${end.y}`
      : `M ${left} ${start.y} ${points.slice(1, -1).map(p => `L ${p.x} ${p.y}`).join(" ")} L ${right} ${end.y}`
    edges.push({ ...link, path })
  }
  return { vertical, width: Math.ceil(graph.graph().width!), height: Math.ceil(graph.graph().height!), positions, edges }
}
