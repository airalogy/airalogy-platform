<script setup lang="ts">
import type { ResearchLogScopeParams } from "@/service/api/research-log"
import { scopeParams } from "@/service/api/document-templates"
import { fetchPapers } from "@/service/api/knowledge"
import { useI18n } from "vue-i18n"

const props = defineProps<{ scope?: ResearchLogScopeParams, locked: boolean, initial?: string[], initialPapers?: string[], excerptsOnly?: boolean }>()
const { t, locale } = useI18n()
const references = ref((props.initial || []).join("\n"))
const addingSources = ref(Boolean(props.initial?.length))
const query = ref("")
const paperIds = ref<string[]>([...(props.initialPapers || [])])
const paperOptions = ref<{ value: string, label: string }[]>([])
const catalogError = ref(false)
const requery = ref(0)
const referenceLines = computed(() => references.value.split(/\r?\n/).map(line => line.trim()).filter(Boolean))
const sourceLimit = computed(() => paperIds.value.length > 12 || referenceLines.value.length > 24
  || referenceLines.value.some(line => line.length > 3000) || referenceLines.value.join("").length > 24000)

defineExpose({ paperIds, referenceLines, sourceLimit, expand: () => {
  addingSources.value = true
}, collapse: () => {
  addingSources.value = false
} })
watch([() => props.scope, addingSources, query, requery], ([current], _, cleanup) => {
  let valid = true
  catalogError.value = false
  const timer = setTimeout(async () => {
    if (!current || !addingSources.value || props.excerptsOnly)
      return
    try {
      const result = await fetchPapers({ ...scopeParams(current), q: query.value, pageSize: 25 })
      if (!valid)
        return
      const retained = paperOptions.value.filter(p => paperIds.value.includes(p.value))
      const options = result.items.filter(p => p.visibility !== "restricted").map(p => ({ value: p.id, label: p.paper.title }))
      paperOptions.value = [...new Map([...retained, ...options].map(p => [p.value, p])).values()]
    }
    catch {
      if (valid)
        catalogError.value = true
    }
  }, 180)
  cleanup(() => {
    valid = false
    clearTimeout(timer)
  })
}, { immediate: true })
</script>

<template>
  <details :open="addingSources" @toggle="addingSources = ($event.target as HTMLDetailsElement).open">
    <summary data-testid="add-references" class="flex items-center gap-1 text-primary">
      <icon-tabler-chevron-down v-if="addingSources" /><icon-tabler-paperclip v-else />
      {{ excerptsOnly ? (locale.startsWith("zh") ? "补充摘录" : "Add excerpts") : t("page.survey.addSources") }}
      <span v-if="paperIds.length || referenceLines.length">({{ paperIds.length + referenceLines.length }})</span>
    </summary>
    <label v-if="!excerptsOnly" class="block">{{ t("page.survey.papers") }}
      <n-select v-model:value="paperIds" multiple filterable remote clearable :max-tag-count="3" :options="paperOptions" :disabled="locked" :placeholder="t('page.survey.paperHint')" @search="q => query = q" />
    </label>
    <n-button v-if="catalogError" text @click="requery++">
      {{ t("page.survey.retryPapers") }}
    </n-button>
    <label class="block">{{ t("page.survey.references") }}
      <n-input v-model:value="references" type="textarea" :disabled="locked" :autosize="{ minRows: 2, maxRows: 6 }" :placeholder="t('page.survey.refHint')" data-testid="survey-references" />
    </label>
  </details>
  <p v-if="sourceLimit" role="alert">
    {{ t("page.survey.sourceLimit") }}
  </p>
</template>

<style scoped>
details { min-width: 0; }
label { display: grid; grid-template-columns: minmax(0, 1fr); gap: 6px; margin-block: 8px; }
summary { cursor: pointer; padding-block: 5px; font-size: 13px; }
</style>
