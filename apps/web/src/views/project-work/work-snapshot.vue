<script setup lang="ts">
import type { ProjectPerson } from "@/service/api/project-people"
import type { ProjectWork } from "@/service/api/project-work"
import DocumentMarkdown from "@/components/common/document-markdown.vue"
import PersonAvatar from "@/components/common/person-avatar.vue"
import DependencyStatus from "@/views/project-work/dependency-status.vue"
import { useI18n } from "vue-i18n"
import ActionStatus from "./action-status.vue"
import EvidenceLinks from "./evidence-links.vue"

const props = defineProps<{
  item: ProjectWork
  people?: ProjectPerson[]
  members: { id: string, name: string, avatar_url?: string | null }[]
  items: ProjectWork[]
  projectId: string
  hideEvidence?: boolean
}>()
const { t } = useI18n()
function person(id: string | null) {
  return props.members.find(member => member.id === id)?.name
    || t(id ? "page.projectWork.formerMember" : "page.projectWork.unassigned")
}
function personName(id: string | null, currentName?: string | null) {
  return props.people?.find(p => p.id === id)?.display_name
    || currentName
    || props.item.people_snapshot?.find(p => p.id === id)?.name
}
const ownerAvatar = computed(() => {
  const uid = props.item.assignee_user_id || props.people?.find(p => p.id === props.item.assignee_person_id)?.user_id
  return props.members.find(member => member.id === uid)?.avatar_url
})
const fields = computed(() => [
  ["priority", t(`page.projectWork.priorities.${props.item.priority}`)],
  ["assignee", personName(props.item.assignee_person_id, props.item.assignee_name) || person(props.item.assignee_user_id)],
  ["collaborators", [...props.item.collaborator_ids.map(person), ...(props.item.collaborator_person_ids || []).map(id => personName(id) || "")].join(" · ")],
  ["planProtocol", props.item.planned_protocol?.label],
  ["goal", props.item.goal],
  ["acceptance", props.item.acceptance],
  ["start", props.item.planned_start],
  ["end", props.item.planned_end],
  ["timing", [props.item.plan_week ? t("page.actions.weekOf", { date: props.item.plan_week }) : props.item.long_term ? t("page.actions.long") : "", props.item.deadline_note].filter(Boolean).join(" · ")],
  ["blocker", props.item.blocker],
  ["nextStep", props.item.next_step],
  ["dependencies", props.item.prerequisites ? "" : props.item.dependency_ids.map(id => props.items.find(item => item.id === id)?.title || t("page.projectWork.linkedWork")).join(" · ")],
])
</script>

<template>
  <section class="snapshot">
    <div class="flex flex-wrap items-center gap-2 text-sm text-gray-500">
      <action-status :state="item.state" />
      {{ t(`page.projectWork.kinds.${item.kind}`) }}
      <span v-if="item.work_number" class="ml-auto select-all font-mono text-sm">{{ item.project_uid }}#{{ item.work_number }}</span>
    </div>
    <h2 class="my-3 text-xl font-semibold">{{ item.title }}</h2>
    <slot />
    <dl class="m-0">
      <template v-for="[key, value] in fields" :key="key!">
        <div v-if="value" class="row">
          <dt class="text-sm text-gray-500">{{ t(key === "planProtocol" ? "page.workPlanning.planProtocol" : `page.projectWork.${key}`) }}</dt>
          <dd v-if="key === 'goal'" class="m-0 min-w-0">
            <document-markdown :body="value" format="aimd" />
          </dd>
          <dd v-else class="m-0 whitespace-pre-wrap break-words"><person-avatar v-if="key === 'assignee'" class="mr-2 align-middle" :src="ownerAvatar" :name="value" :unassigned="!item.assignee_user_id && !item.assignee_person_id" />{{ value }}</dd>
        </div>
      </template>
    </dl>
    <dependency-status detail :items="item.prerequisites" />
    <dependency-status detail reverse :items="item.dependents" />
    <evidence-links v-if="!hideEvidence && item.evidence.length" class="mt-3" :model-value="item.evidence" :project-id="projectId" />
  </section>
</template>

<style scoped>
.snapshot { min-width:0; overflow-wrap:anywhere; }
.row { display:grid; grid-template-columns:minmax(6rem, 23%) minmax(0,1fr); gap:.75rem; border-top:1px solid var(--n-border-color, #e8eef5); padding:.72rem 0; line-height:1.55; }
@media (max-width:480px) { .row { grid-template-columns:minmax(0,1fr); gap:.2rem; } }
</style>
