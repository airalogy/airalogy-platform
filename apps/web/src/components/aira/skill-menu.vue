<script setup lang="ts">
import type { useAiraSceneSkills } from "@/composables/useAiraSceneSkills"
import type { ChatAction } from "@/utils/aira-chat-actions"
import AiraShortcut from "@/components/common/aira-shortcut.vue"
import { useI18n } from "vue-i18n"

defineProps<{ actions: ReturnType<typeof useAiraSceneSkills>["actions"]["value"], disabled?: boolean }>()
const emit = defineEmits<{ select: [action: ChatAction], history: [] }>()
const { t, locale } = useI18n()
const opened = ref(false)
</script>

<template>
  <n-popover v-model:show="opened" trigger="click" placement="top-start" :disabled="disabled" @keydown.esc="opened = false">
    <template #trigger>
      <n-button quaternary circle :disabled="disabled" :aria-expanded="opened" :aria-label="t('chat.shortcuts')" data-testid="aira-more-actions">
        <template #icon>
          <icon-tabler-plus />
        </template>
      </n-button>
    </template>
    <div class="aira-menu" @click="opened = false">
      <aira-shortcut v-for="action in actions" :key="action.id" :action="action.id" :data-testid="`aira-action-${action.id}`" @click="emit('select', action.id)">
        {{ t(action.label) }}
      </aira-shortcut>
      <button type="button" data-testid="aira-tools-history" @click="emit('history')">
        <icon-tabler-history />{{ locale.startsWith("zh") ? "工具记录" : "Tool history" }}
      </button>
    </div>
  </n-popover>
</template>

<style scoped>
.aira-menu { display:grid; min-width:170px; max-width:min(280px,75vw); max-height:52dvh; overflow:auto; gap:2px }
.aira-menu button { display:flex; gap:8px; align-items:center; min-height:40px; padding:6px 10px; border:0; color:#244368; font-size:14px; border-radius:8px; background:transparent }
.aira-menu button:hover,.aira-menu button:focus-visible { background:#edf5ff; color:#095bc1 }
</style>
