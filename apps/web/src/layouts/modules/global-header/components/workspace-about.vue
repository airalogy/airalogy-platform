<template>
  <n-modal
    v-model:show="show" preset="card" class="aira-dialog" style="--aira-dialog-width: 28rem"
    :aria-label="$t('common.footer.about')" :bordered="false" :closable="false" data-testid="workspace-about-dialog"
  >
    <template #header>
      <div class="about-title">
        <icon-local-logo-icon aria-hidden="true" width="34" height="34" />
        <span>Airalogy Platform</span>
        <button type="button" class="about-close" :aria-label="$t('common.close')" @click="show = false">
          <x-icon aria-hidden="true" />
        </button>
      </div>
    </template>
    <div class="about-content">
      <platform-version-details class="about-details" />
      <div class="about-links aira-type-label">
        <router-link :to="{ name: 'help-center' }" @click="show = false">
          <book-icon aria-hidden="true" />
          {{ $t("page.help.title") }}
          <chevron-icon aria-hidden="true" />
        </router-link>
        <a :href="website" target="_blank" rel="noopener noreferrer">
          <world-icon aria-hidden="true" />
          {{ $t("common.footer.website") }}
          <external-icon aria-hidden="true" />
        </a>
      </div>
      <platform-credits centered class="about-credits aira-type-meta" />
    </div>
  </n-modal>
</template>

<script setup lang="ts">
import PlatformVersionDetails from "@/components/common/platform-version-details.vue"
import { $t } from "@/locales"
import { useAppStore } from "@/store/modules/app"
import BookIcon from "~icons/tabler/book"
import ChevronIcon from "~icons/tabler/chevron-right"
import ExternalIcon from "~icons/tabler/external-link"
import WorldIcon from "~icons/tabler/world"
import XIcon from "~icons/tabler/x"
import PlatformCredits from "../../global-footer/platform-credits.vue"

const show = defineModel<boolean>("show", { required: true })
const appStore = useAppStore()
const website = computed(() => appStore.locale === "zh-CN" ? "https://airalogy.com/" : "https://airalogy.com/en/")
</script>

<style scoped>
.about-title { display: flex; align-items: center; gap: 10px; color: #183453; }
.about-title svg { flex: none; }
.about-close {
  display: grid; place-items: center; flex: none; width: 44px; height: 44px;
  margin: -5px -10px -5px auto; padding: 0; border: 0; border-radius: 8px;
  color: #536782; background: transparent; cursor: pointer; font-size: 20px;
}
.about-close:hover { background: #edf4ff; color: #135ec5; }
.about-close:focus-visible { outline: 2px solid #165bb7; outline-offset: -2px; }
.about-details { padding: 16px; background: var(--aira-shell-surface); border: 1px solid var(--aira-shell-border); border-radius: 12px; }
.about-links { margin: 12px 0; }
.about-links a { display: flex; align-items: center; gap: 10px; min-height: 44px; padding: 0 10px; color: #29496b; border-radius: 8px; text-decoration: none; }
.about-links svg { width: 18px; height: 18px; }
.about-links svg:last-child { margin-inline-start: auto; color: #62738a; }
.about-links a:hover { color: #135ec5; background: #edf4ff; }
.about-credits { flex-direction: column; gap: 6px; border-top: 1px solid var(--aira-shell-border); color: #536782; padding-top: 14px; }
.about-content :deep(a:focus-visible) { outline: 2px solid #165bb7; outline-offset: -2px; }
</style>
