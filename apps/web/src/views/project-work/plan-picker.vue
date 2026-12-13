<script setup lang="ts">
import { useI18n } from "vue-i18n"
import { monday } from "./action-plan"

defineProps<{ disabled?: boolean }>()
const week = defineModel<string | null>("week")
const longTerm = defineModel<boolean>("longTerm")
const { t } = useI18n()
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
  <div class="plan-picker" role="group" :aria-label="t('page.actions.plan')">
    <button v-for="key in ['this', 'next', 'long', 'auto', 'pick']" :key="key" type="button"
            :disabled="disabled" :aria-pressed="value === key" :data-testid="`plan-${key}`" @click="choose(key)">
      {{ t(`page.actions.${key}`) }}
    </button>
    <label v-if="value === 'pick'">{{ t('page.actions.startWeek') }}
      <input type="date" :disabled="disabled" :value="week" @change="pickDay">
    </label>
  </div>
</template>

<style scoped>
.plan-picker { display:flex; flex-wrap:wrap; align-items:center; gap:6px; }
button, input { color:var(--aira-text-secondary); font-size:.85rem; line-height:1.4; min-height:34px; border-radius:7px; padding:5px 11px; background:var(--n-color, #f6f8fb); border:1px solid #dae3ed; }
button[aria-pressed=true] { color:#125bb6; background:#edf5ff; border-color:#83b6f6; font-weight:600; }
button:focus-visible { outline:2px solid #2877e1; outline-offset:2px; }
label { display:flex; align-items:center; gap:.5rem; flex-wrap:wrap; font-size:.86rem; }
@media(max-width:600px) { button { min-height:40px; } }
</style>
