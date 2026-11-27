<script setup lang="ts">
import { AimdMarkdownPreview } from "@airalogy/aimd-renderer/vue"

defineProps<{ body: string, format: "aimd" | "md" }>()
</script>

<template>
  <aimd-markdown-preview class="max-w-full min-w-0 break-words" :content="body" :format="format" />
</template>
