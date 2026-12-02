import type { EditorView } from "@tiptap/pm/view"
import type { editor as Monaco } from "monaco-editor"

export interface SpeechCitation {
  label: string
  href: string
}
// Apply before dismissing the picker; restore editor focus after its focus trap closes.
export type InsertCitation = (citation: SpeechCitation) => () => void

export function transcriptClock(ms: number, milliseconds = false) {
  const sec = Math.floor(ms / 1000)
  const time = [Math.floor(sec / 3600), Math.floor(sec / 60) % 60, sec % 60]
    .map(v => String(v).padStart(2, "0"))
    .join(":")
  return milliseconds ? `${time}.${String(ms % 1000).padStart(3, "0")}` : time
}

function markdown({ label, href }: SpeechCitation) {
  const escaped = label.replace(/([\\[\]`*_<>~&])/g, "\\$1")
  return `[${escaped}](${href})`
}

export function captureTextarea(input?: HTMLTextAreaElement | null): InsertCitation | undefined {
  if (!input)
    return
  const { selectionStart, selectionEnd } = input
  return (citation) => {
    input.setRangeText(markdown(citation), selectionStart, selectionEnd, "end")
    input.dispatchEvent(new Event("input", { bubbles: true }))
    return () => input.focus()
  }
}

export function captureSourceEditor(editor?: Monaco.IStandaloneCodeEditor | null): InsertCitation | undefined {
  const selection = editor?.getSelection()
  if (!editor || !selection)
    return
  return (citation) => {
    editor.pushUndoStop()
    editor.executeEdits("meeting-citation", [{ range: selection, text: markdown(citation), forceMoveMarkers: true }])
    editor.pushUndoStop()
    return () => editor.focus()
  }
}

export function captureVisualEditor(view?: EditorView | null): InsertCitation | undefined {
  if (!view)
    return
  const { from, to, $from } = view.state.selection
  const link = view.state.schema.marks.link
  if (!link || !$from.parent.type.allowsMarkType(link))
    return
  return ({ label, href }) => {
    const node = view.state.schema.text(label, [link.create({ href })])
    const transaction = view.state.tr.replaceWith(from, to, node)
    view.dispatch(transaction.removeStoredMark(link).scrollIntoView())
    return () => view.focus()
  }
}

export type CitationTarget = { segment: string } | { milliseconds: number }

export function clickedCitation(event: MouseEvent): CitationTarget | undefined {
  const href = (event.target as Element).closest("a")?.getAttribute("href")
  if (!href)
    return
  const segment = /^#meeting-cue-([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})$/i.exec(href)
  const legacy = /^#recording-(\d+)$/.exec(href)
  if (segment || legacy) {
    event.preventDefault()
    return segment ? { segment: segment[1]! } : { milliseconds: Number(legacy![1]) }
  }
}
