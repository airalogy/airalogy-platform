<template>
  <record-report-presentation v-if="showPresentationControl" v-model="presentation" />
  <aimd-record-report
    :record-presentation="presentation"
    :aimd="props.aimd"
    :mermaid-component="MermaidBlock"
    :record="props.record"
    :render-options="{ locale }"
    :readonly-record-render-options="fileOptions"
    :resolve-url="resolveRecordFile"
    body-class="markdown-body"
  />
</template>

<script setup lang="ts">
import type { ProtocolModels } from "@airalogy/shared/types"
import { resolveProtocolFile } from "@/utils/resolveProtocolFile"
import { AimdRecordReport } from "@airalogy/aimd-renderer/vue"
import MermaidBlock from "@airalogy/components/markdown-editor/modules/mermaid/mermaid-block.vue"
import { useI18n } from "vue-i18n"

import { recordReportFileOptions } from "./record-report-files"
import RecordReportPresentation from "./record-report-presentation.vue"
import { useRecordReportPresentation } from "./useRecordReportPresentation"

interface Props {
  showPresentationControl?: boolean
  aimd: string
  record: object
  protocolId?: string | number
}

const props = defineProps<Props>()
const presentation = useRecordReportPresentation()
const { locale } = useI18n()
const fileOptions = computed(() => recordReportFileOptions(locale.value))

async function resolveRecordFile(src: string) {
  const record = props.record as Partial<ProtocolModels.RecordInfo>
  const protocolId = record.metadata?.airalogy_protocol_id || props.protocolId
  if (!protocolId) {
    return null
  }

  return resolveProtocolFile(src, protocolId)
}
</script>
