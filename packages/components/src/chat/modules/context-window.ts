import type { ComputedRef, InjectionKey } from "vue"

export interface ContextUsage {
  model: string
  capacity?: number | null
  input?: number | null
  reserve?: number | null
  compacted?: boolean
}
export const modelWindowsKey: InjectionKey<ComputedRef<Record<string, ContextUsage>>> = Symbol("aira-windows")
export const toolUsageKey: InjectionKey<ComputedRef<ContextUsage | undefined>> = Symbol("aira-tool-usage")
