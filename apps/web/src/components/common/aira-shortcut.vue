<script setup lang="ts">
import type { ChatAction } from "@/utils/aira-chat-actions"
import ReviewIcon from "~icons/tabler/calendar-stats"
import HeatmapIcon from "~icons/tabler/chart-grid-dots"
import ProtocolIcon from "~icons/tabler/file-description"
import TaskIcon from "~icons/tabler/list-check"
import SurveyIcon from "~icons/tabler/search"

defineProps<{ action: ChatAction | "survey" }>()
const icons = {
  "activity-review": ReviewIcon,
  "activity-heatmap": HeatmapIcon,
  "protocol-draft": ProtocolIcon,
  "research-task-draft": TaskIcon,
  "survey": SurveyIcon,
}
</script>

<template>
  <button type="button" class="aira-shortcut">
    <component :is="icons[action]" aria-hidden="true" />
    <span><slot /></span>
  </button>
</template>

<style scoped>
.aira-shortcut {
  display: inline-flex;
  align-items: center;
  justify-content: flex-start;
  gap: .45rem;
  padding: .4rem .7rem;
  min-height: 34px;
  border: 1px solid #d5dfe9;
  border-radius: 8px;
  background: #fff;
  color: var(--aira-text-primary);
  font: inherit;
  font-size: .875rem;
  line-height: 1.35;
  cursor: pointer;
}
.aira-shortcut svg { flex: none; width: 1rem; height: 1rem; color: #3567a0; }
.aira-shortcut:hover:enabled { border-color: #a9c7ec; background: #f1f6fc; }
.aira-shortcut:focus-visible { outline: 2px solid #2563bf; outline-offset: 2px; }
.aira-shortcut:disabled { cursor: default; opacity: .55; }
@media (pointer: coarse) {
  .aira-shortcut { min-height: 44px; }
}
</style>
