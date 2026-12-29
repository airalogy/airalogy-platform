import { handleUnauthorized } from "@/utils/auth/unauthorized"
import { localStg } from "@/utils/storage"
import { getBytes, getLines, getMessages } from "@airalogy/shared/utils/request"
import { baseURL } from "./config"
import { organizationHeaders } from "./organization"

export type AiraStage = "planning" | "searching" | "research" | "literature" | "composing" | "verifying" | "drafting"

export interface ReadingProgress {
  stage: "outline" | "planning" | "searching" | "reading" | "read" | "synthesizing" | "checking"
  total: number
  completed: number
  batch: number
  batches: number
  title: string
}

export interface SectionLink {
  id: number
  heading: number
  line: number
  title: string
  complete: boolean
}

export interface ReadingReceipt {
  continuation?: string | null
  reused?: boolean
  full: boolean
  protected: boolean
  total: number
  completed: number
  sections: SectionLink[]
  citations: number[]
}

function failure(status: number, detail?: string) {
  if (status === 401)
    handleUnauthorized()
  return Object.assign(new Error("Aira request failed"), { response: { status, data: { detail } } })
}

// Use the shared SSE parser, but never reconnect a POST without a user retry.
// Older deployments still return JSON to the same endpoint.
export async function airaTurn<T>(path: string, body: object, signal: AbortSignal, progress?: (stage: AiraStage) => void, reading?: (event: ReadingProgress) => void): Promise<T> {
  const response = await fetch(baseURL + path, {
    method: "POST",
    signal: AbortSignal.any([signal, AbortSignal.timeout(reading ? 320000 : 100000)]),
    headers: {
      "Accept": "text/event-stream",
      "Content-Type": "application/json",
      "Auth-Token": localStg.get("token") || "",
      ...organizationHeaders(),
    },
    body: JSON.stringify(body),
  })
  if (!response.ok)
    throw failure(response.status, (await response.json().catch(() => null))?.detail)
  if (!response.headers.get("Content-Type")?.includes("text/event-stream"))
    return response.json()
  if (!response.body)
    throw failure(502)
  let result: T | undefined
  let contextWindow: unknown
  let complete = false
  const ignore = () => {}
  await getBytes(response.body, getLines(getMessages(ignore, ignore, ({ data }) => {
    if (!data)
      return
    if (data === "[DONE]") {
      complete = true
      return
    }
    const event = JSON.parse(data)
    if (event.type === "data-failure")
      throw failure(event.data.status, event.data.detail)
    if (event.type === "data-progress")
      progress?.(event.data.stage)
    if (event.type === "data-context")
      contextWindow = event.data
    if (event.type === "data-reading")
      reading?.(event.data)
    if (event.type === "data-conversation")
      result = event.data
  })))
  if (!complete || !result)
    throw failure(502)
  if (contextWindow && typeof result === "object")
    Object.defineProperty(result, "contextWindow", { value: contextWindow })
  return result
}
