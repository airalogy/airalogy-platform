import type { SectionLink } from "@/service/request/aira-stream"
import type { AimdChange, AimdSelection } from "@/utils/documentSelection"

export interface WritingSnapshot {
  body: string
  revision: number
  editToken?: string
}

export function revealDocumentSection(root: HTMLElement | undefined, section: SectionLink, hiddenHeading?: HTMLElement) {
  if (!root)
    return false
  const ordinal = section.heading - (hiddenHeading ? 1 : 0)
  const headings = root.querySelectorAll<HTMLElement>("h1,h2,h3,h4,h5,h6")
  const node = ordinal > 0 ? headings[ordinal - 1] : hiddenHeading || root
  if (!node)
    return false
  node.scrollIntoView({ block: node === root ? "start" : "center" })
  if (node !== root && !window.matchMedia("(prefers-reduced-motion: reduce)").matches)
    node.animate?.([{ backgroundColor: "#dcecff" }, { backgroundColor: "transparent" }], 1700)
  return true
}

export function codePointRange(text: string, range?: AimdSelection) {
  if (!range)
    return
  const start = Array.from(text.slice(0, range.from)).length
  return [start, start + Array.from(text.slice(range.from, range.to)).length]
}

export function changedText(change: AimdChange) {
  return {
    before: change.before.slice(change.from, change.to),
    after: change.after.slice(change.from, change.to + change.after.length - change.before.length),
  }
}

export function needsReview(change: AimdChange, prompt: string, selection: boolean) {
  const { before, after } = changedText(change)
  const numbers = (text: string) => text.match(/[+-]?\d+(?:\.\d+)?%?/g)?.join("|")
  // Only a direct editing request can update a personal draft immediately.
  return /[?？]|先讨论|不要改|先别|不修改|不改|建议|discuss|do not|don't|without editing/i.test(prompt)
    || !/润色|精简|改|替换|扩写|翻译|补充|删除|更新|写入|重写|调整|添加|整理|撰写|优化|\b(?:edit|change|shorten|replace|rewrite|translate|add|revise|polish|expand|update|insert|write)\b/i.test(prompt)
    || !after.trim() || numbers(before) !== numbers(after)
    || before.length > 500 || after.length > 500 || before.length - after.length > 160
    || (!selection && change.before.trim().length > 0 && before.length >= change.before.trim().length * 0.65)
}

export function compactExcerpt(text: string) {
  return text.replace(/data:image\/[\w.+-]+;base64,[\w+/=]+/gi, "[image]")
}
