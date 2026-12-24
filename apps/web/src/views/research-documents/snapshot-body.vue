<script setup lang="ts">
import DocumentMarkdown from "@/components/common/document-markdown.vue"
import { useI18n } from "vue-i18n"

const props = defineProps<{ snapshot: Record<string, unknown> }>()
const { t } = useI18n()
const body = computed(() => String(props.snapshot.body ?? ""))
const markdown = computed(() => props.snapshot.body_format === "md"
  || (props.snapshot.document as { format_version?: string } | undefined)?.format_version === "md.v1")
</script>

<template>
  <template v-if="/^[ \t]*(?:`{3,}|~{3,})[ \t]*mermaid(?:\s|$)/im.test(body)">
    <document-markdown :body="body" :format="markdown ? 'md' : 'aimd'" />
    <details>
      <summary class="cursor-pointer text-sm">{{ t("page.researchDocuments.source") }}</summary>
      <pre class="whitespace-pre-wrap break-words">{{ body }}</pre>
    </details>
  </template>
  <pre v-else class="whitespace-pre-wrap break-words font-inherit">{{ body }}</pre>
</template>
