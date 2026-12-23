<script setup lang="ts">
import type { ReviewSource } from "@/service/api/activity-review"
import ActivitySourceRow from "@/components/common/activity-source-row.vue"
import { workActivityKey } from "@/utils/workActivity"
import { useI18n } from "vue-i18n"

defineProps<{ sources: ReviewSource[], showDate?: boolean, showMember?: boolean }>()
const { t } = useI18n()
const categories = {
  record: ["project-records", "page.researchActivity.types.record"],
  meeting: ["project-meetings", "page.researchActivity.types.meeting"],
  organization_meeting: ["project-meetings", "page.researchActivity.types.meeting"],
  work: ["project-work", "page.projectWork.title"],
} as const
function category(kind: string) {
  return categories[kind as keyof typeof categories]
}
</script>

<template>
  <ul class="review-sources">
    <li v-for="source in sources" :key="[source.kind, source.identity, source.member_id, source.relation].join('/')">
      <activity-source-row :title="source.title" :to="source.href" :icon="category(source.kind)?.[0]" :category="source.work_event ? t(workActivityKey(source.work_event, source.state, source.previous_state)) : category(source.kind) && t(category(source.kind)[1])">
        <time v-if="showDate" :datetime="source.day">{{ source.day }}</time>
        <span v-if="showMember && source.member">{{ source.member }}</span>
        <span>{{ source.project }}</span>
        <span v-if="source.relation">{{ t(`page.activityReview.${source.relation}`) }}</span>
      </activity-source-row>
    </li>
  </ul>
</template>

<style scoped>
.review-sources { list-style: none; margin: 0; padding: .15rem; border: 1px solid #e0e7ef; border-radius: .65rem; background: white; }
.review-sources li + li { border-top: 1px solid #e8edf3; }
</style>
