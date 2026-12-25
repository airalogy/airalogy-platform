import type { MeetingComment } from "@/service/api/meetings"

interface DiscussionEntry {
  item: MeetingComment
  target?: MeetingComment
}

// The API pages by creation time. Keep each conversation in the position of
// its first post, and keep every reply's actual target without recursive UI.
export function discussionThreads(rows: MeetingComment[]) {
  const byId = new Map(rows.map(row => [row.id, row]))
  const roots = new Map<string, MeetingComment>()
  const groups = new Map<string, DiscussionEntry[]>()
  function targetOf(item: MeetingComment) {
    const target = item.kind === "comment" && item.reply_to ? byId.get(item.reply_to) : undefined
    return target?.kind === "private" ? undefined : target
  }
  for (const item of rows) {
    const path = new Set<string>()
    let root = item
    while (!roots.has(root.id) && !path.has(root.id)) {
      path.add(root.id)
      const parent = targetOf(root)
      if (!parent)
        break
      root = parent
    }
    root = roots.get(root.id) ?? root
    for (const id of path)
      roots.set(id, root)
    if (!groups.has(root.id))
      groups.set(root.id, [{ item: root }])
    if (root !== item)
      groups.get(root.id)!.push({ item, target: targetOf(item) })
  }
  return groups
}
