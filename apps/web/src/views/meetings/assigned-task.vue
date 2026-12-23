<script setup lang="ts">
import { type Task, workspaceGet } from "@/service/api/meeting-workspace"
import ActionPanel from "@/views/project-work/action-panel.vue"
import ActionStatus from "@/views/project-work/action-status.vue"
import { onDetachedUndo } from "@/views/project-work/completion"
import { useI18n } from "vue-i18n"

const props = defineProps<{ id?: string }>()
const { t } = useI18n()
const rows = ref<Task[]>([])
const failed = ref(false)
const active = ref("")
async function load() {
  failed.value = false
  try {
    rows.value = props.id
      ? [await workspaceGet<Task>(`/meeting-workspace/tasks/${props.id}`)]
      : await workspaceGet<Task[]>("/meeting-workspace/tasks")
  }
  catch {
    failed.value = true
  }
}
onMounted(load)
onDetachedUndo(load)
</script>

<template>
  <section class="space-y-3">
    <p v-if="failed" role="alert">
      {{ t("page.actions.loadError") }} <n-button text @click="load">{{ t("common.retry") }}</n-button>
    </p>
    <article v-for="task in rows" :key="task.id" class="border rounded-lg p-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h3 class="m-0 font-semibold [overflow-wrap:anywhere]">{{ task.title }}</h3>
        <n-button type="primary" secondary @click="active = task.id">{{ t("page.actions.follow") }}</n-button>
      </div>
      <div class="aira-type-meta mt-2 flex flex-wrap items-center gap-3">
        <action-status :state="task.state" />
        <span v-if="task.assignee_name">{{ task.assignee_name }}</span>
        <span v-if="task.long_term">{{ t("page.actions.long") }}</span>
        <span v-if="task.plan_week">{{ t("page.actions.weekOf", { date: task.plan_week }) }}</span>
        <time v-if="task.due">{{ t("page.myWork.due", { day: task.due }) }}</time>
      </div>
      <p v-if="task.description" class="whitespace-pre-line [overflow-wrap:anywhere]">{{ task.description }}</p>
    </article>
    <action-panel v-if="active" :id="active" :key="active" restricted @close="active = ''" @saved="load" />
  </section>
</template>
