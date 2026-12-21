<template>
  <div class="platform-legal" :class="{ 'platform-legal--center': centered }">
    <span>© {{ currentYear }} {{ $t("common.footer.copyright") }}</span>
    <china-compliance-footer />
  </div>
</template>

<script setup lang="ts">
import ChinaComplianceFooter from "@/components/common/china-compliance-footer.vue"
import { $t } from "@/locales"

defineProps<{ centered?: boolean }>()
const currentYear = new Date().getFullYear()
</script>

<style scoped>
.platform-legal { grid-area: legal; display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 0 0.875rem; min-width: 0; overflow-wrap: anywhere; }
@media (max-width: 63.99rem) {
  .platform-legal { justify-content: flex-start; }
}
.platform-legal--center { justify-content: center; text-align: center; }
.platform-legal--center > span { justify-content: center; }
</style>
