type Project = Api.Project.MyProjectInfo

export interface ProjectNode {
  item: Project
  children: ProjectNode[]
}

// Only group projects present in the current page and scope. A matching child
// must still be reachable when its parent is on another page or filtered out.
export function buildProjectTree(items: Project[], flat = false): ProjectNode[] {
  const nodes = new Map<string, ProjectNode>()
  for (const item of items)
    nodes.set(item.id, { item, children: [] })

  const roots: ProjectNode[] = []
  for (const node of nodes.values()) {
    const parentId = node.item.parent_project_id
    const parent = !flat && parentId && nodes.get(parentId)
    if (parent)
      parent.children.push(node)
    else
      roots.push(node)
  }
  return roots
}
