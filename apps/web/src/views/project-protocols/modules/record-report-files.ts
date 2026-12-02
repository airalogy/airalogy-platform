import type { ReadonlyRecordAsset, ReadonlyRecordVueRendererOptions } from "@airalogy/aimd-renderer/vue"
import { aimdFileReference } from "@/utils/aimd-files"
import { AIMD_FILE_REFERENCE_VALUE_KEYS, getAimdFileValueId, isAimdFileLikeType } from "@airalogy/aimd-core"
import { createMermaidRenderer, createReadonlyRecordAimdRenderers } from "@airalogy/aimd-renderer/vue"
import MermaidBlock from "@airalogy/components/markdown-editor/modules/mermaid/mermaid-block.vue"
import { $t } from "@airalogy/shared/locales"
import { h } from "vue"
import RecordReportAttachment from "./record-report-attachment.vue"

const fileId = /^(?:airalogy\.id\.file\.)?([a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12})(?:\.[\w.-]+)?$/i

/** Use the SDK's normal report rendering once the scoped file API supplies its metadata. */
export function recordReportFileOptions(locale: string): ReadonlyRecordVueRendererOptions {
  const defaults = createReadonlyRecordAimdRenderers({
    markdownRenderOptions: { locale, math: true, gfm: true, elementRenderers: { pre: createMermaidRenderer(MermaidBlock) } },
  })
  return {
    aimdRenderers: {
      var(node, ctx, children) {
        const value = ctx.value?.var?.[node.id]
        const reference = aimdFileReference(value) || getAimdFileValueId(value, ["airalogy_file_id", ...AIMD_FILE_REFERENCE_VALUE_KEYS])
        const declared = node.fieldType === "var" && isAimdFileLikeType(node.definition?.type, node.definition?.kwargs)
        const explicitFileId = reference?.startsWith("airalogy.id.file.")
        if (!reference || (!declared && !explicitFileId))
          return defaults.var(node, ctx, children)
        const match = fileId.exec(reference)
        if (!match) {
          if (explicitFileId)
            return h("span", { role: "status", title: reference }, $t("sharing.fileUnavailable"))
          return defaults.var(node, ctx, children)
        }
        return h(RecordReportAttachment, { key: match[1], uuid: match[1], reference }, {
          default: ({ asset }: { asset: ReadonlyRecordAsset }) => createReadonlyRecordAimdRenderers({ resolveAsset: () => asset }).var(node, ctx, children),
        })
      },
    },
  }
}
