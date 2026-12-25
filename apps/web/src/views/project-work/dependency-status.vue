<script setup lang="ts">
import type { WorkReference } from "@/service/api/project-work"
import CheckIcon from "~icons/tabler/circle-check"
import LinkIcon from "~icons/tabler/git-branch"
import WaitIcon from "~icons/tabler/hourglass"
import { useI18n } from "vue-i18n"

const props = defineProps<{
  items?: (WorkReference | null)[]
  detail?: boolean
  reverse?: boolean
  compact?: boolean
}>()
const { t } = useI18n()
const pending = computed(() => (props.items || []).filter(item => item?.state !== "done" && (!props.reverse || item?.state !== "cancelled")))
const expanded = ref(false)
const visible = computed(() => props.detail ? props.items : expanded.value ? pending.value : pending.value.slice(0, 1))
const heading = computed(() => {
  if (props.reverse)
    return props.detail ? t("page.projectWork.dependsNext") : t("page.projectWork.graphImpact", { count: pending.value.length })
  return pending.value.length
    ? t("page.projectWork.dependsWaiting", { count: pending.value.length })
    : t("page.projectWork.dependsReady")
})
</script>

<template>
  <span v-if="items?.length && (detail || !reverse || pending.length)" class="dependencies" :class="{ detail, reverse, ready: !pending.length }" :data-testid="reverse ? 'dependents' : 'prerequisites'">
    <span class="summary">
      <link-icon v-if="reverse" aria-hidden="true" />
      <wait-icon v-else-if="pending.length" aria-hidden="true" />
      <check-icon v-else aria-hidden="true" />
      {{ heading }}
    </span>
    <template v-if="!compact">
      <template v-for="(refItem, index) in visible" :key="refItem?.id || index">
        <router-link v-if="refItem" class="reference" :to="refItem.href">
          <span v-if="refItem.work_number" class="number">#{{ refItem.work_number }}</span>
          <span class="subject">{{ refItem.title }}</span>
          <span v-if="refItem.assignee_name">{{ refItem.assignee_name }}</span>
          <span v-if="detail || refItem.state === 'cancelled'">{{ t(`page.projectWork.states.${refItem.state}`) }}</span>
        </router-link>
        <span v-else>{{ t("page.projectWork.dependsMissing") }}</span>
      </template>
      <button v-if="!detail && pending.length > 1" type="button" :aria-expanded="expanded" @click="expanded = !expanded">
        {{ expanded ? t("page.projectWork.graphCollapse") : t("page.projectWork.dependsMore", { count: pending.length - 1 }) }}
      </button>
      <span v-if="detail && !reverse && pending.length" class="hint">{{ t("page.projectWork.dependsHint") }}</span>
    </template>
  </span>
</template>

<style scoped>
.dependencies, .reference, .summary { display:inline-flex; min-width:0; max-width:100%; align-items:center; flex-wrap:wrap; gap:4px 8px; overflow-wrap:anywhere; }
.dependencies { font-size:13px; line-height:1.55; color:#606d80; margin:4px 0; }
.summary { color:#96530a; font-weight:500; gap:5px; }
.summary svg { flex:none; width:15px; height:15px; }
.ready .summary { color:#137354; }
.reverse .summary { color:#465677; }
.detail { display:flex; align-items:flex-start; flex-direction:column; margin:12px 0; gap:6px; }
.detail .reference { width:100%; }
.reference { color:inherit; text-decoration:none; }
.dependencies button { color:#175bba; font-size:inherit; border:0; padding:3px 2px; background:none; }
.reference:hover .subject, .reference:focus-visible .subject { text-decoration:underline; }
.subject, .number { color:#175bba; }
.number { font-variant-numeric:tabular-nums; }
.subject { min-width:0; }
.hint { font-size:12px; }
</style>
