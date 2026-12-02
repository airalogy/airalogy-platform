<script setup lang="ts">
import TranscriptIcon from "~icons/tabler/message-2"
import NotesIcon from "~icons/tabler/notes"
import { useI18n } from "vue-i18n"
import "./meeting-reading.css"

defineProps<{ sources: boolean }>()
defineEmits<{ "update:sources": [value: boolean] }>()
const { t } = useI18n()
</script>

<template>
  <nav class="meeting-view-nav" :aria-label="t('page.meetings.title')">
    <button type="button" :aria-pressed="!sources" @click="$emit('update:sources', false)">
      <notes-icon aria-hidden="true" /> {{ t("page.meetingSpace.minutes") }}
    </button>
    <button type="button" :aria-pressed="sources" @click="$emit('update:sources', true)">
      <transcript-icon aria-hidden="true" /> {{ t("page.meetingSpace.sources") }}
    </button>
  </nav>
</template>
