import type { TranscriptDraft } from "@/service/api/meeting-workspace"
import type { MeetingProposal } from "@/service/api/meetings"

import type { InjectionKey, Ref } from "vue"

export interface TranscriptEditor { id: string, apply: (draft: TranscriptDraft) => boolean }
export const transcriptEditorKey: InjectionKey<Ref<TranscriptEditor | undefined>> = Symbol("transcriptEditor")

export interface MeetingHandoff {
  key: string
  projectId: string
  proposal: MeetingProposal
}

export const reviewMeetingKey: InjectionKey<(proposal: MeetingProposal) => Promise<void>> = Symbol("reviewMeeting")
export const meetingHandoffKey: InjectionKey<Ref<MeetingHandoff | null>> = Symbol("meetingHandoff")
export interface MinutesDraft {
  prompt: string
  apply: (proposal: MeetingProposal) => boolean
}
export const organizeMinutesKey: InjectionKey<{ available: Ref<boolean>, visible: Ref<boolean>, open: (draft: MinutesDraft, trigger: HTMLElement) => void }> = Symbol("organizeMinutes")
export const meetingNameKey: InjectionKey<Ref<string>> = Symbol("meetingName")
