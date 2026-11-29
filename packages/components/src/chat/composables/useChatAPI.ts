import type { ToRefs } from "vue"
import type { ChatProviderContext } from "../providers/useChatProvider"
import type { ChatAPI, IProps } from "./types"
import { chatSkillEndpoint } from "@airalogy/shared/utils/aira-skills"

export function useChatAPI(provider: ChatProviderContext, props: ToRefs<IProps>): ChatAPI {
  const { baseUrl, token, stopStream: stopStreamRef } = provider

  const endpoint = computed(() => chatSkillEndpoint(baseUrl?.value ?? "", "question-answer"))
  const fieldInputEndpoint = computed(() => chatSkillEndpoint(baseUrl?.value ?? "", "record-fill"))
  const sttEndpoint = computed(() => chatSkillEndpoint(baseUrl?.value ?? "", "dictation"))

  async function stopStream(payload: { chatId: string }) {
    return await stopStreamRef?.value?.(payload)
  }

  return {
    fieldInputEndpoint,
    sttEndpoint,
    endpoint,
    token,
    baseUrl,
    stopStream,
  } as ChatAPI
}
