<script setup lang="ts">
import type { AiraMessageOverrides } from './i18n.js'
import { toRef } from 'vue'
import { provideAiraI18n } from './i18n.js'

const props = defineProps<{
  locale?: string | null
  messages?: AiraMessageOverrides | null
}>()

const i18n = provideAiraI18n({
  locale: toRef(props, 'locale'),
  messages: toRef(props, 'messages'),
})
</script>

<template>
  <slot :locale="i18n.locale.value" :messages="i18n.messages.value" :t="i18n.t" />
</template>
