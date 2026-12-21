<template>
  <n-popover v-model:show="showDetails" trigger="click" placement="top" :disabled="!systemInfo || error">
    <template #trigger>
      <button
        ref="triggerRef"
        type="button"
        data-testid="platform-version"
        class="max-w-full inline-flex flex-wrap items-center justify-center gap-x-1 rounded px-1 py-1 text-xs text-inherit focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline"
        :disabled="!systemInfo || error"
        :aria-label="`${versionLabel} · ${$t('common.footer.versionDetails')}`"
        @keydown.esc="closeDetails"
      >
        <span>Airalogy Platform</span>
        <span>{{ versionLabel }}</span>
        <span v-if="buildLabel">· {{ buildLabel }}</span>
      </button>
    </template>
    <platform-version-details
      class="max-w-[calc(100vw-48px)] w-72"
      @keydown.esc="closeDetails" @copied="closeDetails"
    />
  </n-popover>
</template>

<script setup lang="ts">
import { useSystemVersion } from "@/composables/useSystemVersion"
import { $t } from "@/locales"
import { ref } from "vue"
import PlatformVersionDetails from "./platform-version-details.vue"

const { systemInfo, error, versionLabel, buildLabel } = useSystemVersion()
const showDetails = ref(false)
const triggerRef = ref<HTMLButtonElement | null>(null)

function closeDetails() {
  showDetails.value = false
  triggerRef.value?.focus()
}
</script>
