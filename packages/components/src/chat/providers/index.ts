import type { BaseContextProvider } from "./BaseContextProvider"
import type { ContextProviderName } from "./types"
import VariableContextProvider from "./VariableContext"

const defaultProviders: (typeof BaseContextProvider)[] = [
  VariableContextProvider,
]

export function contextProviderClassFromName(
  name: ContextProviderName,
): typeof BaseContextProvider | undefined {
  return defaultProviders.find(cls => cls.description.title === name)
}
