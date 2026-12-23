<script setup lang="ts">
import { useI18n } from "vue-i18n"

defineProps<{ state: string }>()
const { t } = useI18n()
</script>

<template>
  <span class="action-status" :class="state"><slot>{{ t(`page.projectWork.states.${state}`) }}</slot></span>
</template>

<style scoped>
.action-status { display:inline-block; padding:2px 7px; font-size:.78rem; border-radius:5px; background:#eef2f6; color:#526178; font-weight:500; }
.in_progress { background:#e6f2ff; color:#135eb6; }
.done { background:#daf7ee; color:#086348; }
.in_review { background:#efedff; color:#5946b5; }
.blocked { background:#ffebeb; color:#ac2828; }
.cancelled { background:#eceef2; color:#495160; }
.on_hold { background:#fff0db; color:#904700; }
</style>
