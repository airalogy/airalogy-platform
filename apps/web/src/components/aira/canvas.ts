import type { ReadingReceipt } from "@/service/request/aira-stream"
import type { AimdChange } from "@/utils/documentSelection"
import type { PrivateDraft } from "./private-draft"

export interface CanvasTurn {
  role: "user" | "assistant"
  text: string
  excerpt?: string
  receipt?: ReadingReceipt
  change?: AimdChange
  revision?: number
  status?: "review" | "accepted" | "rejected" | "undone" | "stale" | "unchanged"
}

/** The host owns the artifact and decides what confirmation means. */
export interface CanvasSession {
  draft?: { title: string, body: string }
  storage: PrivateDraft
  locked: boolean
  canvasTurns: CanvasTurn[]
  edit: (field: "title" | "body", value: string) => void
  protocol?: {
    valid: boolean
    diagnostic?: string
    checking: boolean
    check: () => Promise<boolean>
  }
}
