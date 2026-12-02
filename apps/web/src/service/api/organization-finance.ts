import { useI18n } from "vue-i18n"
import { documentRequest } from "./research-documents"

export interface Choice {
  id: string
  name: string
}
export type FinanceRole = "approver" | "finance" | "both"
export interface FinanceSettings {
  enabled: boolean
  revision: number
  can_manage_grants: boolean
  owner_ids: string[]
  overview_viewers: string[]
  people: Choice[]
  roles: Record<string, FinanceRole | "">
}
export interface ExpenseLine {
  id: string
  title: string
  day: string
  category: string
  project: string | null
  project_id: string | null
  fund_id: string | null
  invoice: string
  requested: number
  approved: number | null
  paid: number
  processing: number
}
export interface FinanceEvent {
  at: string
  actor: string
  action: string
  reason: string
}
export interface Claim {
  number: string
  id: string
  title: string
  status: string
  applicant: string
  applicant_name: string
  created_at: string
  supplier: string | null
  voucher: string | null
  booked_on: string | null
  lines: ExpenseLine[]
  files: Choice[]
  history: FinanceEvent[]
}
export interface Payment {
  number: string
  id: string
  status: string
  day: string | null
  reference: string | null
  allocations: { claim_id: string, line_id: string, amount: number }[]
  history: FinanceEvent[]
}
export interface Fund extends Choice {
  budget?: number
  paid?: number
  committed?: number
  received?: number
  available_cash?: number
  available_budget?: number
  deadline?: string
  receipts?: { amount: number, day: string, reference: string }[]
}
export interface FinanceOverview {
  bank_balance: number | null
  day: string | null
  revision: number
  outstanding: number
  inflow_since: number | null
  outflow_since: number | null
  available: number | null
}
export interface FinanceWorkspace {
  overview: FinanceOverview | null
  user_id: string
  role: FinanceRole | null
  projects: Choice[]
  funds: Fund[]
  claims: Claim[]
  payments: Payment[]
  members: Choice[]
}
export function financeUrl(org: string, path = "") {
  return `/organization-finance/${org}${path}`
}
export function readFinance<T>(org: string, path = "") {
  return documentRequest<T>({ url: financeUrl(org, path) })
}
export function useFinanceText() {
  const { t } = useI18n()
  return (key: string) => t(`page.finance.${key}` as I18n.I18nKey)
}
export function remaining(line: ExpenseLine) {
  return (line.approved ?? 0) - line.paid - line.processing
}
export function paymentState(c: Claim) {
  if (!["approved", "archived"].includes(c.status))
    return c.status
  if (c.lines.some(l => l.processing > 0))
    return "processing"
  if (c.lines.every(l => !remaining(l)))
    return "paid"
  return c.lines.some(l => l.paid) ? "partial" : "due"
}
export type RunCommand = (
  path: string,
  payload: Record<string, unknown>,
  files?: File[],
) => Promise<boolean>

// Keep a command number across uncertain network outcomes. A deliberate edit starts a new request.
export function financeCommands(org: string) {
  const pending = new Map<string, string>()
  return async (
    path: string,
    payload: Record<string, unknown>,
    files?: File[],
    method: "POST" | "PUT" = "POST",
  ) => {
    const key = JSON.stringify([path, payload, files?.map(f => [f.name, f.size, f.lastModified])])
    const requestId = pending.get(key) ?? crypto.randomUUID()
    pending.set(key, requestId)
    const body = { ...payload, request_id: requestId }
    let data: typeof body | FormData = body
    if (files) {
      data = new FormData()
      data.append("payload", JSON.stringify(body))
      for (const file of files) data.append("files", file)
    }
    await documentRequest<{ id: string }>({ url: financeUrl(org, path), method, data })
    pending.delete(key)
  }
}
export function errorDetail(error: unknown, fallback: string) {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  return typeof detail === "string" ? detail : fallback
}
export function saveBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement("a")
  link.href = url
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
