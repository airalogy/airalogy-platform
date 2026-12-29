// Minimal read-only view of the recorder's editor. The transaction is never dispatched.
interface TextPosition { parent: { inlineContent: boolean } }
interface VisualDocument {
  textBetween: (from: number, to: number, separator: string, leafText: string) => string
}
interface SelectionTransaction {
  doc: VisualDocument
  insertText: (text: string, position: number) => SelectionTransaction
}
interface VisualSelectionState {
  doc: VisualDocument
  tr: SelectionTransaction
  selection: { from: number, to: number, empty: boolean, $from: TextPosition, $to: TextPosition }
}

/** UTF-16 offsets in the original Markdown, end exclusive. */
export interface AimdSelection {
  from: number
  to: number
}

export interface AimdChange extends AimdSelection {
  before: string
  after: string
}

function checkRange(source: string, { from, to }: AimdSelection) {
  if (!Number.isSafeInteger(from) || !Number.isSafeInteger(to)
    || from < 0 || to < from || to > source.length
    || [from, to].some(pos => /[\uD800-\uDBFF]/.test(source.charAt(pos - 1)) && /[\uDC00-\uDFFF]/.test(source.charAt(pos)))) {
    throw new RangeError("Invalid Markdown selection")
  }
}

export function aimdSourceSelection(source: string, editor: {
  getSelection: () => { getStartPosition: () => { lineNumber: number, column: number }, getEndPosition: () => { lineNumber: number, column: number } } | null
  getModel: () => { getValue: () => string, getOffsetAt: (position: { lineNumber: number, column: number }) => number } | null
}): AimdSelection | undefined {
  const selection = editor.getSelection()
  const model = editor.getModel()
  if (!selection || !model)
    return
  const from = model.getOffsetAt(selection.getStartPosition())
  const to = model.getOffsetAt(selection.getEndPosition())
  if (from === to)
    return
  if (model.getValue() !== source)
    throw new RangeError("Stale source selection")
  checkRange(source, { from, to })
  return { from, to }
}

/** Serialize markers in a detached transaction. Never dispatch or change undo history. */
export function aimdVisualSelection(
  source: string,
  state: VisualSelectionState,
  serialize: (doc: VisualDocument) => string,
): AimdSelection | undefined {
  const { from, to, empty, $from, $to } = state.selection
  if (empty)
    return
  if (!$from.parent.inlineContent || !$to.parent.inlineContent)
    throw new RangeError("Select editable text")
  const left = "AIMDSELSTARTX"
  const right = "AIMDSELENDX"
  if (source.includes(left) || source.includes(right))
    throw new RangeError("Ambiguous selection")
  const marked = serialize(state.tr.insertText(right, to).insertText(left, from).doc)
  const start = marked.indexOf(left)
  const end = marked.indexOf(right)
  if (start < 0 || end <= start + left.length)
    throw new RangeError("Unsupported selection")
  const text = marked.slice(start + left.length, end)
  const plain = state.doc.textBetween(from, to, "\n", "\uFFFC")
  // Milkdown may normalize spacing, emphasis or fence metadata. Never use the
  // first occurrence to resolve an ambiguous selection in normalized text.
  const clean = marked.replace(left, "").replace(right, "")
  let offset = clean === source ? start : -1
  if (offset < 0 && clean.trimEnd() === source.trimEnd() && source.slice(start, start + text.length) === text)
    offset = start
  if (offset < 0 && text === plain && source.indexOf(text) === source.lastIndexOf(text))
    offset = source.indexOf(text)
  if (offset < 0)
    throw new RangeError("Cannot map selection to original Markdown")
  return { from: offset, to: offset + text.length }
}

/** Snapshot-bound replacement and inverse. A stale change never touches newer input. */
export function prepareAimdChange(before: string, replacement: string, selection?: AimdSelection): AimdChange {
  const range = selection ?? { from: 0, to: before.length }
  checkRange(before, range)
  const after = before.slice(0, range.from) + replacement + before.slice(range.to)
  let from = range.from
  let to = range.to
  let end = from + replacement.length
  while (from < to && from < end && before[from] === after[from])
    from++
  while (to > from && end > from && before[to - 1] === after[end - 1]) {
    to--
    end--
  }
  if (/[\uDC00-\uDFFF]/.test(before.charAt(from)))
    from--
  if (/[\uDC00-\uDFFF]/.test(before.charAt(to)))
    to++
  return { from, to, before, after }
}

/** Retain the entire named section in the review, even if only a few words changed. */
export function prepareWritingChange(
  source: string,
  after: string,
  scope: { removed?: number[] | null, revised_section?: number[] | null },
  selection?: AimdSelection,
): AimdChange {
  const section = scope.removed ?? scope.revised_section
  if (!section)
    return prepareAimdChange(source, after, selection)
  if (selection || (scope.removed && scope.revised_section))
    throw new RangeError("Conflicting edit ranges")
  const [start, end] = section
  const points = Array.from(source)
  if (!Number.isSafeInteger(start) || !Number.isSafeInteger(end) || start < 0 || start >= end || end > points.length || !after.trim())
    throw new RangeError("Invalid section range")
  const from = points.slice(0, start).join("").length
  const to = from + points.slice(start, end).join("").length
  const tail = source.slice(to)
  const size = after.length - from - tail.length
  if (!after.startsWith(source.slice(0, from)) || !after.endsWith(tail) || (scope.removed ? size !== 0 : size <= 0))
    throw new RangeError("Unexpected changes outside section")
  return { before: source, after, from, to }
}

export function applyAimdChange(current: string, change: AimdChange, undo = false): string {
  if (current !== (undo ? change.after : change.before))
    throw new RangeError("Stale Markdown change")
  return undo ? change.before : change.after
}
