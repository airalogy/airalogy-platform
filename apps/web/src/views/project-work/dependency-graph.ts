/** Only include nodes already authorized by the meeting or project response. */
export interface DependencyItem {
  id: string
  title: string
  work_number?: number | null
  state: string
  owner: string
  parents: (string | null)[]
  due?: string | null
  restricted?: boolean
  external?: boolean
}

type Links = Map<string, string[]>
export function indexDependencies(items: DependencyItem[]) {
  const byId = new Map(items.map(item => [item.id, item]))
  const before: Links = new Map()
  const after: Links = new Map()
  for (const item of items) {
    const parents = new Set(item.parents.filter((id): id is string => !!id && byId.has(id)))
    if (parents.size)
      before.set(item.id, [...parents])
    for (const id of parents) {
      if (!after.has(id))
        after.set(id, [])
      after.get(id)!.push(item.id)
    }
  }
  return { byId, before, after }
}

export type DependencyIndex = ReturnType<typeof indexDependencies>

/** Traverse each direction separately. A sibling sharing a prerequisite is not a successor. */
export function reachable(links: Links, seeds: string[]) {
  const visited = new Set(seeds)
  for (const id of visited) {
    for (const next of links.get(id) ?? [])
      visited.add(next)
  }
  return visited
}

export function branch(index: DependencyIndex, ids: string[]) {
  const before = reachable(index.before, ids)
  const after = reachable(index.after, ids)
  return new Set([...before, ...after])
}

export function waitingFor(index: DependencyIndex, item: DependencyItem) {
  return item.parents.filter(id => !id || index.byId.get(id)?.state !== "done")
}

/** Put prerequisites first, including forward references and joins. */
export function orderedItems(index: DependencyIndex, ids: Set<string>) {
  const left = new Map<string, number>()
  const ready: string[] = []
  for (const id of ids) {
    const count = index.before.get(id)?.filter(parent => ids.has(parent)).length || 0
    if (count)
      left.set(id, count)
    else
      ready.push(id)
  }
  for (const id of ready) {
    for (const child of index.after.get(id) || []) {
      const count = left.get(child)
      if (count === 1) {
        ready.push(child)
        left.delete(child)
      }
      else if (count) {
        left.set(child, count - 1)
      }
    }
  }
  // Keep separate chains together in the phone layout. A global topological
  // order alone would put every project's roots before *any* of their children.
  const component = new Map<string, DependencyItem[]>()
  const groups: DependencyItem[][] = []
  for (const id of [...ready, ...left.keys()]) {
    if (!component.has(id)) {
      const group: DependencyItem[] = []
      groups.push(group)
      const connected = new Set([id])
      for (const node of connected) {
        component.set(node, group)
        for (const links of [index.before, index.after]) {
          for (const adjacent of links.get(node) ?? []) {
            if (ids.has(adjacent))
              connected.add(adjacent)
          }
        }
      }
    }
    component.get(id)!.push(index.byId.get(id)!)
  }
  return groups.flat()
}
