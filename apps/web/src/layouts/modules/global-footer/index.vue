<template>
  <div class="platform-footer container mx-auto" :class="{ 'platform-footer--legal': legalOnly }" :style="containerStyle">
    <global-logo v-if="!legalOnly" class="platform-footer__brand" aria-label="Airalogy" />
    <platform-credits :centered="legalOnly" />
    <div class="platform-footer__version">
      <platform-version />
    </div>
    <div v-if="showIcon" class="platform-footer__social">
      <footer-icon v-for="item in sns" :key="item.name" :name="item.name" :to="item.to" />
    </div>
  </div>
</template>

<script setup lang="ts">
import PlatformVersion from "@/components/common/platform-version.vue"
import PlatformCredits from "./platform-credits.vue"

defineOptions({ name: "GlobalFooter" })

const props = defineProps<{
  showIcon?: boolean
  legalOnly?: boolean
  maxWidth?: number
}>()

const containerStyle = computed(() => props.maxWidth ? { maxWidth: `${props.maxWidth}px` } : undefined)
const sns = [
  { name: "facebook", to: "https://facebook.com" },
  { name: "github", to: "https://github.com" },
  { name: "wechat", to: "https://wechat.com" },
  { name: "twitter", to: "https://twitter.com" },
] as const
</script>

<style scoped>
.platform-footer {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  grid-template-areas: "brand legal version";
  align-items: center;
  gap: 0.25rem 1.5rem;
  padding: 0.625rem 1rem;
  background: var(--aira-shell-surface);
  color: #475b72;
  font-size: 0.8125rem;
  line-height: 1.5;
}
.platform-footer__brand { grid-area: brand; justify-self: start; display: inline-flex; align-items: center; min-height: 2.75rem; padding: 0; color: #183453; }
.platform-footer__brand :deep(svg) { width: 92px; height: 25px; }
.platform-footer__version { grid-area: version; justify-self: end; min-width: 0; }
.platform-footer__version :deep(button) { min-height: 2.75rem; font: inherit; }
.platform-footer__social { grid-column: 1 / -1; display: flex; flex-wrap: wrap; gap: 0.25rem; }
.platform-footer :deep(:focus-visible) { outline: 2px solid #165bb7; outline-offset: 2px; }
.platform-footer :deep(a:hover), .platform-footer__version :deep(button:enabled:hover) { color: #165bb7; }
@media (max-width: 63.99rem) {
  .platform-footer { grid-template-columns: minmax(0, 1fr) auto; grid-template-areas: "brand version" "legal legal"; gap: 0 1rem; }
}
@media (max-width: 39.99rem) {
  .platform-footer { grid-template-columns: minmax(0, 1fr); grid-template-areas: "brand" "legal" "version"; padding: 0.375rem 1rem; }
  .platform-footer__version { justify-self: start; }
  .platform-footer__version :deep(button) { padding-inline: 0; }
}
.platform-footer--legal {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 0 1rem;
}
</style>
