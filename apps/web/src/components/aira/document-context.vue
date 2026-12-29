<script setup lang="ts">
import type { ChatDocument } from "./chat-document"
import { useI18n } from "vue-i18n"

defineProps<{ doc: ChatDocument }>()
const { t } = useI18n()
</script>

<template>
  <div class="draft-context" :title="t('page.survey.editHint')">
    <button type="button" :disabled="doc.locked" @click="doc.reveal">
      <icon-tabler-file-text /><span>{{ doc.draft?.title || t("page.survey.body") }}</span>
    </button>
    <button v-if="doc.pending" data-testid="draft-stop" type="button" @click="doc.stop">{{ t("writing.stop") }}</button>
    <template v-else>
      <button type="button" :disabled="doc.locked" :title="t('page.survey.materials')" :aria-label="t('page.survey.materials')" @click="doc.adjust(true)">
        <icon-tabler-paperclip />
      </button>
      <button type="button" :disabled="doc.locked" :title="t('page.survey.pause')" :aria-label="t('page.survey.pause')" data-testid="pause-draft" @click="doc.pause">
        <icon-tabler-x />
      </button>
    </template>
  </div>
</template>

<style scoped>
.draft-context { display:flex; align-items:center; background:#eff5ff; color:#1759aa; border-radius:10px; margin-bottom:6px; font-size:13px; }
button { display:flex; align-items:center; justify-content:center; gap:6px; min-height:36px; min-width:36px; padding:0 8px; border-radius:8px; }
button:first-child { flex:1; min-width:0; justify-content:flex-start; }
button:enabled:hover { background:#dfeaff; }
span { overflow:hidden; white-space:nowrap; text-overflow:ellipsis; }
svg { font-size:16px; flex:none; }
@media (pointer:coarse) { button { min-height:42px; min-width:42px; } }
</style>
