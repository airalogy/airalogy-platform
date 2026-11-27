<script setup lang="ts">
import type { GuestRole } from "@/service/api/project-guests"
import { useI18n } from "vue-i18n"

withDefaults(defineProps<{ showPreset?: boolean }>(), { showPreset: true })
const role = defineModel<GuestRole>({ required: true })
const { t } = useI18n()
const presets: GuestRole[] = ["reader", "recorder", "author", "editor"]
const choices = computed(() => presets.map(value => ({ value, label: t(`page.guests.${value}`) })))
const edits = computed(() => role.value === "author" || role.value === "editor")
const records = computed(() => role.value === "recorder" || role.value === "editor")
function select(edit: boolean, record: boolean) {
  if (edit)
    role.value = record ? "editor" : "author"
  else
    role.value = record ? "recorder" : "reader"
}
</script>

<template>
  <fieldset class="grid min-w-0 gap-2 border-0 p-0">
    <legend>{{ t("page.guests.access") }}</legend>
    <n-select v-if="showPreset" v-model:value="role" :aria-label="t('page.guests.preset')" :options="choices" />
    <div class="flex flex-wrap gap-x-4 gap-y-2">
      <n-checkbox checked disabled>{{ t("page.guests.reader") }}</n-checkbox>
      <n-checkbox :checked="edits" @update:checked="select($event, records)">{{ t("page.guests.revise") }}</n-checkbox>
      <n-checkbox :checked="records" @update:checked="select(edits, $event)">{{ t("page.guests.submitRecord") }}</n-checkbox>
    </div>
  </fieldset>
</template>
