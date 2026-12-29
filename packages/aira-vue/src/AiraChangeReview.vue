<script setup lang="ts">
import type { CodeEditChangedFile, CodeEditResponse } from '@airalogy/aira-client'
import type { AiraMessageOverrides } from './i18n.js'
import { computed, toRef } from 'vue'
import { useAiraI18n } from './i18n.js'

const props = withDefaults(defineProps<{
  result: CodeEditResponse
  applying?: boolean
  showApply?: boolean
  showHeader?: boolean
  showFooter?: boolean
  locale?: string | null
  messages?: AiraMessageOverrides | null
  title?: string
  ariaLabel?: string
  summaryLabel?: string
  detailsLabel?: string
  closeLabel?: string
  applyLabel?: string
  applyingLabel?: string
  safeHint?: string
  reviewHint?: string
  fileCountLabel?: string
  safeLabel?: string
  warningLabel?: string
  destructiveLabel?: string
  createdLabel?: string
  modifiedLabel?: string
  deletedLabel?: string
}>(), {
  applying: false,
  showApply: true,
  showHeader: true,
  showFooter: true,
})

defineEmits<{
  close: []
  apply: []
}>()
const i18n = useAiraI18n({
  locale: toRef(props, 'locale'),
  messages: toRef(props, 'messages'),
})
const labels = computed(() => {
  const title = props.title ?? i18n.t('changeReview.title')
  return {
    title,
    ariaLabel: props.ariaLabel ?? title,
    summary: props.summaryLabel ?? i18n.t('changeReview.summary'),
    details: props.detailsLabel ?? i18n.t('changeReview.technicalDiff'),
    close: props.closeLabel ?? i18n.t('changeReview.close'),
    apply: props.applyLabel ?? i18n.t('changeReview.applyChanges'),
    applying: props.applyingLabel ?? i18n.t('changeReview.applying'),
    safeHint: props.safeHint ?? i18n.t('changeReview.safeHint'),
    reviewHint: props.reviewHint ?? i18n.t('changeReview.reviewHint'),
    safe: props.safeLabel ?? i18n.t('changeReview.safe'),
    warning: props.warningLabel ?? i18n.t('changeReview.warning'),
    destructive: props.destructiveLabel ?? i18n.t('changeReview.destructive'),
    created: props.createdLabel ?? i18n.t('changeReview.created'),
    modified: props.modifiedLabel ?? i18n.t('changeReview.modified'),
    deleted: props.deletedLabel ?? i18n.t('changeReview.deleted'),
  }
})

function statusLabel(change: CodeEditChangedFile) {
  if (change.status === 'created')
    return labels.value.created
  if (change.status === 'modified')
    return labels.value.modified
  return labels.value.deleted
}

function riskLabel() {
  if (props.result.risk.level === 'safe')
    return labels.value.safe
  if (props.result.risk.level === 'warning')
    return labels.value.warning
  return labels.value.destructive
}

function fileCountText() {
  return props.fileCountLabel
    ? `${props.result.changed_files.length} ${props.fileCountLabel}`
    : i18n.t('changeReview.fileCount', { count: props.result.changed_files.length })
}
</script>

<template>
  <section class="aira-change-review" :aria-label="labels.ariaLabel">
    <slot name="header" :risk-label="riskLabel()">
      <header v-if="props.showHeader" class="aira-change-review__header">
        <div>
          <h2 class="aira-change-review__title">{{ labels.title }}</h2>
          <p class="aira-change-review__hint">
            {{ props.result.risk.level === 'safe' ? labels.safeHint : labels.reviewHint }}
          </p>
        </div>
        <span class="aira-change-review__risk" :class="[`aira-change-review__risk--${props.result.risk.level}`]">
          {{ riskLabel() }}
        </span>
      </header>
    </slot>

    <slot name="summary">
      <div class="aira-change-review__summary">
        <strong>{{ labels.summary }}</strong>
        <span>{{ fileCountText() }}</span>
        <p>{{ props.result.message }}</p>
      </div>
    </slot>

    <slot name="warnings" :reasons="props.result.risk.reasons">
      <ul v-if="props.result.risk.reasons.length" class="aira-change-review__warnings">
        <li v-for="reason in props.result.risk.reasons" :key="reason">{{ reason }}</li>
      </ul>
    </slot>

    <article v-for="change in props.result.changed_files" :key="change.path" class="aira-change-review__file">
      <slot name="file-header" :change="change" :status-label="statusLabel(change)">
        <header class="aira-change-review__file-header">
          <span class="aira-change-review__status">{{ statusLabel(change) }}</span>
          <strong>{{ change.name }}</strong>
          <code>{{ change.path }}</code>
        </header>
      </slot>
      <slot name="diff" :change="change">
        <details>
          <summary>{{ labels.details }}</summary>
          <pre class="aira-change-review__diff">{{ change.diff }}</pre>
        </details>
      </slot>
    </article>

    <slot name="footer">
      <footer v-if="props.showFooter" class="aira-change-review__footer">
        <button type="button" class="aira-change-review__button" @click="$emit('close')">{{ labels.close }}</button>
        <button
          v-if="props.showApply && props.result.risk.recommended_action !== 'block'"
          type="button"
          class="aira-change-review__button aira-change-review__button--primary"
          :disabled="props.applying"
          @click="$emit('apply')"
        >
          {{ props.applying ? labels.applying : labels.apply }}
        </button>
      </footer>
    </slot>
  </section>
</template>

<style scoped>
.aira-change-review { display: grid; gap: 1rem; color: var(--aira-text, #1f2937); font: 400 .875rem/1.5 system-ui, sans-serif; }
.aira-change-review__header, .aira-change-review__file-header, .aira-change-review__footer { display: flex; align-items: center; gap: .75rem; }
.aira-change-review__header { align-items: flex-start; justify-content: space-between; }
.aira-change-review__title { margin: 0; font-size: 1.125rem; }
.aira-change-review__hint { margin: .25rem 0 0; color: var(--aira-muted, #6b7280); }
.aira-change-review__risk, .aira-change-review__status { border-radius: 999px; padding: .125rem .5rem; background: var(--aira-badge-bg, #e5e7eb); font-size: .75rem; text-transform: capitalize; }
.aira-change-review__risk--safe { background: var(--aira-safe-bg, #d1fae5); color: var(--aira-safe-text, #047857); }
.aira-change-review__risk--warning { background: var(--aira-warning-bg, #fef3c7); color: var(--aira-warning-text, #92400e); }
.aira-change-review__risk--destructive { background: var(--aira-danger-bg, #fee2e2); color: var(--aira-danger-text, #b91c1c); }
.aira-change-review__summary { display: grid; grid-template-columns: 1fr auto; gap: .25rem 1rem; border: 1px solid var(--aira-accent-border, #bfdbfe); border-radius: .75rem; background: var(--aira-accent-bg, #eff6ff); padding: .75rem; color: var(--aira-accent-text, #1e40af); }
.aira-change-review__summary p { grid-column: 1 / -1; margin: .25rem 0 0; white-space: pre-wrap; }
.aira-change-review__warnings { margin: 0; border-radius: .75rem; background: var(--aira-warning-surface, #fffbeb); padding: .75rem .75rem .75rem 2rem; color: var(--aira-warning-text, #92400e); }
.aira-change-review__file { overflow: hidden; border: 1px solid var(--aira-border, #e5e7eb); border-radius: .75rem; }
.aira-change-review__file-header { padding: .75rem; }
.aira-change-review__file-header code { min-width: 0; margin-left: auto; overflow: hidden; color: var(--aira-muted, #6b7280); text-overflow: ellipsis; white-space: nowrap; }
.aira-change-review__file details { border-top: 1px solid var(--aira-border, #e5e7eb); padding: .75rem; }
.aira-change-review__diff { max-height: 22rem; overflow: auto; margin: .75rem 0 0; border-radius: .5rem; background: #111827; padding: .75rem; color: #e5e7eb; font: 400 .75rem/1.5 ui-monospace, monospace; white-space: pre; }
.aira-change-review__footer { justify-content: flex-end; }
.aira-change-review__button { border: 1px solid var(--aira-button-border, #d1d5db); border-radius: .5rem; background: var(--aira-button-bg, white); padding: .5rem .75rem; color: var(--aira-text, #1f2937); cursor: pointer; }
.aira-change-review__button--primary { border-color: var(--aira-primary, #2563eb); background: var(--aira-primary, #2563eb); color: var(--aira-primary-text, white); }
.aira-change-review__button:disabled { cursor: wait; opacity: .6; }
</style>
