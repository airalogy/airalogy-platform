<script setup lang="ts">
import StyledMarkdownPreview from "@airalogy/components/markdown-editor/extensions/chat/StyledMarkdownPreview.vue"
import { computed } from "vue"
import ThinkingContent from "./Message/ThinkingContent.vue"

const props = defineProps<{
  source?: string
  loading?: boolean
  resolveFile?: (id: string) => Promise<{ url: string } | null>
}>()

// The model's optional reasoning envelope precedes the answer. Markup in the
// answer itself (including fenced and inline code) belongs to the Markdown.
const parsedContent = computed(() => {
  const text = props.source || ""
  const opening = "<think>"
  const closing = "</think>"
  if (!text.startsWith(opening)) {
    const awaitingOpening = props.loading && opening.startsWith(text)
    return { thinking: "", actual: awaitingOpening ? "" : text }
  }

  const end = text.indexOf(closing, opening.length)
  if (end >= 0)
    return { thinking: text.slice(opening.length, end).trim(), actual: text.slice(end + closing.length).replace(/^\r?\n/, "") }

  const body = text.slice(opening.length)
  const lastTag = body.lastIndexOf("<")
  const partial = lastTag >= 0 && closing.startsWith(body.slice(lastTag))
  return { thinking: (partial ? body.slice(0, lastTag) : body).trim(), actual: "" }
})
</script>

<template>
  <div class="aira-reply">
    <thinking-content v-if="parsedContent.thinking" :thinking-text="parsedContent.thinking" :has-actual-content="!!parsedContent.actual" />
    <styled-markdown-preview
      v-if="parsedContent.actual || !parsedContent.thinking"
      :source="parsedContent.actual" :loading="loading" :resolve-file="resolveFile"
    />
  </div>
</template>

<style scoped>
.aira-reply { min-width: 0; max-width: 100%; overflow-wrap: anywhere; }
.aira-reply :deep(pre) { max-width: 100%; overflow-x: auto; }
</style>
