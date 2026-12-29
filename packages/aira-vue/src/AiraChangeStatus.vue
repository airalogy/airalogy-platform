<script setup lang="ts">
import type { AppliedChangeSet } from '@airalogy/aira-client'
import type { AiraMessageOverrides } from './i18n.js'
import { computed, toRef } from 'vue'
import { useAiraI18n } from './i18n.js'

const props = withDefaults(defineProps<{
  applied: AppliedChangeSet
  undoing?: boolean
  locale?: string | null
  messages?: AiraMessageOverrides | null
  changedLabel?: string
  viewLabel?: string
  undoLabel?: string
  undoingLabel?: string
}>(), {
  undoing: false,
})

defineEmits<{
  view: []
  undo: []
}>()
const i18n = useAiraI18n({
  locale: toRef(props, 'locale'),
  messages: toRef(props, 'messages'),
})
const labels = computed(() => ({
  changed: props.changedLabel ?? i18n.t('changeStatus.applied'),
  view: props.viewLabel ?? i18n.t('changeStatus.viewChanges'),
  undo: props.undoLabel ?? i18n.t('changeStatus.undo'),
  undoing: props.undoingLabel ?? i18n.t('changeStatus.undoing'),
}))
</script>

<template>
  <div class="aira-change-status" role="status">
    <span class="aira-change-status__dot" aria-hidden="true" />
    <span class="aira-change-status__text">
      {{ labels.changed }} · {{ props.applied.response.changed_files.length }}
    </span>
    <button type="button" class="aira-change-status__button" @click="$emit('view')">
      {{ labels.view }}
    </button>
    <button
      type="button"
      class="aira-change-status__button aira-change-status__button--primary"
      :disabled="props.undoing"
      @click="$emit('undo')"
    >
      {{ props.undoing ? labels.undoing : labels.undo }}
    </button>
  </div>
</template>

<style scoped>
.aira-change-status { display: flex; align-items: center; gap: .5rem; padding: .625rem .75rem; border: 1px solid var(--aira-safe-border, #a7f3d0); border-radius: .75rem; background: var(--aira-safe-surface, #ecfdf5); color: var(--aira-safe-strong, #065f46); font: 500 .875rem/1.25rem system-ui, sans-serif; }
.aira-change-status__dot { width: .5rem; height: .5rem; flex: 0 0 auto; border-radius: 999px; background: var(--aira-safe-dot, #10b981); }
.aira-change-status__text { min-width: 0; flex: 1; }
.aira-change-status__button { border: 0; background: transparent; color: var(--aira-safe-text, #047857); cursor: pointer; font: inherit; }
.aira-change-status__button--primary { padding: .25rem .625rem; border-radius: .5rem; background: var(--aira-safe-bg, #d1fae5); }
.aira-change-status__button:disabled { cursor: wait; opacity: .6; }
</style>
