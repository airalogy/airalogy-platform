<script setup lang="ts">
import { useI18n } from "vue-i18n"

const props = defineProps<{ body: string, projectUid?: string }>()
const route = useRoute()
const { t } = useI18n()
const uid = computed(() => props.projectUid || route.params.projectUid)
const numbers = computed(() => {
  if (!uid.value)
    return []
  const text = props.body.replace(/https?:\/\/\S+|```[\s\S]*?```|`[^`]*`/g, " ")
  const matches = text.matchAll(/(?<![\w/])([\w-]+)?#([1-9]\d{0,9})\b/g)
  const result = new Set<string>()
  for (const [, project, n] of matches) {
    if ((!project || project === uid.value) && n && Number(n) <= 2147483647)
      result.add(n)
  }
  return [...result]
})
</script>

<template>
  <nav v-if="numbers.length" :aria-label="t('page.meetings.linkedWorkShort')" class="my-2 flex flex-wrap items-center gap-2 text-sm">
    <span class="text-gray-500">{{ t("page.projectWork.title") }}</span>
    <router-link
      v-for="n in numbers" :key="n"
      class="rounded bg-blue-50 px-2 py-1 font-mono text-blue-700 hover:underline"
      :to="{ name: 'project-work', params: { labUid: route.params.labUid, projectUid: uid }, query: { workNumber: n } }"
    >
      #{{ n }}
    </router-link>
  </nav>
</template>
