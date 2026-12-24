<script setup lang="ts">
import { AimdMarkdownPreview } from "@airalogy/aimd-renderer/vue"
import { useI18n } from "vue-i18n"

defineProps<{ body: string, format: "aimd" | "md" }>()
const { locale } = useI18n()
</script>

<template>
  <aimd-markdown-preview class="max-w-full min-w-0 break-words" :content="body" :format="format" :render-options="{ locale }" />
</template>
