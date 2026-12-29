<script setup lang="ts">
import type { AimdChange } from "@/utils/documentSelection"
import type { Component } from "vue"
import { changedText, compactExcerpt } from "@/utils/documentWriting"
import * as editor from "@airalogy/aimd-editor/vue"
import { useI18n } from "vue-i18n"

const props = defineProps<{ change: AimdChange, readonly?: boolean, disabled?: boolean }>()
const emit = defineEmits<{ accept: [], reject: [] }>()
const { t, locale } = useI18n()
// The published 1.19.1 editor predates the upstream review component.
const Review = Reflect.get(editor, "AimdChangeReview") as Component | undefined
const text = computed(() => changedText(props.change))
const zh = computed(() => locale.value.startsWith("zh"))
</script>

<template>
  <div class="review">
    <b v-if="!text.after" class="operation">{{ zh ? "将删除以下内容" : "Remove this text" }}</b>
    <b v-else-if="!text.before" class="operation">{{ zh ? "将插入以下内容" : "Insert this text" }}</b>
    <component :is="Review" v-if="Review" :change="change" :locale="locale" :disabled="disabled" @accept="emit('accept')" @reject="emit('reject')">
      <template v-if="readonly" #actions><span /></template>
    </component>
    <template v-else>
      <div class="comparison" tabindex="0">
        <del v-if="text.before" :aria-label="t('writing.before')"><b>{{ t("writing.before") }}</b>{{ compactExcerpt(text.before) }}</del>
        <ins v-if="text.after" :aria-label="t('writing.after')"><b>{{ t("writing.after") }}</b>{{ compactExcerpt(text.after) }}</ins>
      </div>
      <div v-if="!readonly" class="actions">
        <n-button :disabled="disabled" @click="emit('reject')">{{ locale.startsWith("zh") ? "拒绝" : "Reject" }}</n-button>
        <n-button :disabled="disabled" type="primary" @click="emit('accept')">{{ locale.startsWith("zh") ? "接受修改" : "Accept changes" }}</n-button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.operation { color:#506684; padding:5px 0; }
@media (pointer:coarse) { .actions :deep(button) { min-height:44px; } }
.review { min-width:0; border-radius:12px; overflow:hidden; }
.comparison { max-height:min(44dvh,28rem); overflow:auto; }
b { display:block; font-size:12px; margin-bottom:3px; }
ins, del { display:block; padding:10px 14px; white-space:pre-wrap; overflow-wrap:anywhere; text-decoration:none; }
del { background:#fff3f2; color:#872e28; }
ins { background:#ecfbf3; color:#125e43; }
.actions { display:flex; gap:8px; padding:10px 0; justify-content:flex-end; }
</style>
