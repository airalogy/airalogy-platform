<script setup lang="ts">
import { useId } from "vue"
import { useI18n } from "vue-i18n"
import { monday } from "./action-plan"

defineProps<{ disabled?: boolean }>()
const week = defineModel<string | null>("week")
const longTerm = defineModel<boolean>("longTerm")
const { t, locale } = useI18n()
const groupName = useId()
const custom = ref(false)
const value = computed(() => {
  if (custom.value)
    return "pick"
  if (longTerm.value)
    return "long"
  if (!week.value)
    return "auto"
  return week.value === monday() ? "this" : week.value === monday(undefined, 1) ? "next" : "pick"
})
function pickDay(event: Event) {
  const day = (event.target as HTMLInputElement).value
  if (day)
    week.value = monday(day)
  else
    choose("auto")
}
function choose(mode: string) {
  custom.value = mode === "pick"
  longTerm.value = mode === "long"
  week.value = mode === "this"
    ? monday()
    : mode === "next"
      ? monday(undefined, 1)
      : mode === "pick" ? week.value || monday(undefined, 2) : null
}
</script>

<template>
  <div class="plan-picker" :lang="locale">
    <div class="plan-options" role="radiogroup" :aria-label="t('page.actions.plan')">
      <label v-for="key in ['this', 'next', 'pick', 'long', 'auto']" :key="key" class="plan-choice">
        <input
          type="radio" :name="groupName" :value="key" :checked="value === key"
          :disabled="disabled" :data-testid="`plan-${key}`" @change="choose(key)"
        >
        <span>{{ t(`page.actions.${key}`) }}</span>
      </label>
    </div>
    <label v-if="value === 'pick'" class="plan-week">
      {{ t("page.actions.startWeek") }}
      <input type="date" :disabled="disabled" :value="week" @change="pickDay">
    </label>
  </div>
</template>

<style scoped>
.plan-picker {
  min-width: 0;
  container-type: inline-size;
}
.plan-options {
  display: flex;
  flex-wrap: wrap;
  gap: 3px;
  padding: 4px;
  border-radius: 10px;
  background: #f1f4f8;
}
.plan-choice {
  position: relative;
  display: flex;
  flex: 1 0 0;
  min-width: max-content;
}
.plan-choice input {
  position: absolute;
  inset: 0;
  height: 100%;
  width: 100%;
  margin: 0;
  opacity: 0;
  cursor: pointer;
}
.plan-choice span {
  display: grid;
  place-items: center;
  flex: 1;
  min-height: 36px;
  padding-inline: 6px;
  border-radius: 7px;
  color: var(--aira-text-secondary);
  font-size: .875rem;
  line-height: 1.4;
}
.plan-choice input:enabled:hover + span { background: #e5ebf3; }
.plan-choice input:checked + span,
.plan-choice input:checked:hover + span {
  background: white;
  color: #095bc6;
  font-weight: 600;
  box-shadow: 0 1px 3px #152f531a, inset 0 0 0 1px #b3cef4;
}
.plan-choice input:focus-visible + span,
.plan-week input:focus-visible {
  outline: 2px solid #1677ff;
  outline-offset: 1px;
}
.plan-choice input:disabled { cursor: not-allowed; }
.plan-choice input:disabled + span { opacity: .65; }
.plan-week {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 12px;
  margin-top: 10px;
  color: var(--aira-text-secondary);
  font-size: .875rem;
}
.plan-week input {
  max-width: 100%;
  padding: 7px 10px;
  border: 1px solid #d1d9e3;
  border-radius: 7px;
  background: white;
  color: var(--aira-text-primary);
}
@container (max-width: 31rem) {
  .plan-choice:lang(en) { flex-basis: 28%; }
  .plan-choice span { min-height: 40px; }
}
@container (max-width: 16.5rem) {
  .plan-choice { flex-basis: 28%; }
}
</style>
