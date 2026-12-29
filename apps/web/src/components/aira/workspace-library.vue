<script setup lang="ts">
import { useAiraSceneSkills } from "@/composables/useAiraSceneSkills"
import { useProjectLabels } from "@/composables/useProjectLabels"
import { fetchUserProjects } from "@/service/api/users"
import { organizationUid } from "@/service/request/organization"
import { useAuthStore } from "@/store/modules/auth"
import ProjectPanel from "@/views/meetings/aira-panel.vue"
import { useI18n } from "vue-i18n"

defineProps<{ question: string }>()
const emit = defineEmits<{ close: [] }>()
const { locale, t } = useI18n()
const zh = computed(() => locale.value.startsWith("zh"))
const auth = useAuthStore()
const { projectChoices } = useProjectLabels()
const query = ref("")
const busy = ref(false)
const error = ref(false)
const retry = ref(0)
const selected = shallowRef<Api.Project.MyProjectInfo>()
const projects = shallowRef<Api.Project.MyProjectInfo[]>([])
const skills = useAiraSceneSkills("project", () => ({ project: selected.value?.id }))
watch([query, retry, selected], ([value], _, onCleanup) => {
  if (selected.value)
    return
  busy.value = true
  error.value = false
  projects.value = []
  let current = true
  const timer = setTimeout(async () => {
    try {
      const result = await fetchUserProjects(auth.userInfo.id, {
        labUid: organizationUid.value || undefined,
        nameContains: value.trim(),
        sortedBy: "updated_at",
        page: 1,
        pageSize: 24,
      })
      if (current)
        projects.value = result?.projects || []
    }
    catch {
      if (current)
        error.value = true
    }
    finally {
      if (current)
        busy.value = false
    }
  }, value ? 220 : 0)
  onCleanup(() => {
    current = false
    clearTimeout(timer)
  })
}, { immediate: true })
</script>

<template>
  <div class="mx-auto h-full min-h-0 max-w-3xl w-full" data-testid="workspace-library">
    <project-panel v-if="selected" :skills="skills" :project-id="String(selected.id)" :project-name="selected.name"
                   :meeting-id="null" meeting-name="" initial-chat="" :can-send="skills.canAnswerProject.value" :can-draft="false"
                   :workspace-question="question" @close="emit('close')" />
    <section v-else class="h-full overflow-auto p-4 text-sm">
      <div class="flex items-center justify-between gap-2">
        <strong>{{ zh ? '在哪个项目中查找？' : 'Which project should I search?' }}</strong>
        <n-button size="small" quaternary :aria-label="t('common.close')" @click="emit('close')"><icon-tabler-x /></n-button>
      </div>
      <p v-if="question" class="break-words rounded-lg bg-[#edf4ff] p-3">{{ question }}</p>
      <p class="color-text-secondary">{{ zh ? '仅使用你有权查看的资料。选择项目后，可确认问题并添加引用。' : 'Only accessible sources are used. Choose a project to review the question and add references.' }}</p>
      <n-input v-model:value="query" clearable :placeholder="zh ? '按项目名称搜索' : 'Search by project name'" />
      <p v-if="busy" role="status"><n-spin :size="16" /></p>
      <n-button v-else-if="error" text @click="retry++">{{ t("common.retry") }}</n-button>
      <p v-else-if="!projects.length" role="status">{{ zh ? '没有找到可用项目' : 'No matching projects' }}</p>
      <div v-else class="mt-2 grid gap-1">
        <button v-for="(option, i) in projectChoices(projects)" :key="option.value" type="button" class="min-h-11 flex items-center justify-between gap-2 rounded-lg px-2 text-left hover:bg-[#edf4ff]" @click="selected = projects[i]">
          <span class="min-w-0 break-words">{{ option.label }}</span><icon-tabler-chevron-right class="shrink-0" />
        </button>
      </div>
    </section>
  </div>
</template>
