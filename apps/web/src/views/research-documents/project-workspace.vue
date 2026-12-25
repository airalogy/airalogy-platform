<script setup lang="ts">
import { useOrganizationTranslation } from "@/composables/useOrganizationTranslation"
import { projectDocumentPins } from "@/service/api/research-documents"
import { fetchKitShortcuts } from "@/service/api/scenario-kits"
import { useAuthStore } from "@/store/modules/auth"
import { useOrganizationModules } from "@/store/modules/organizationModules"
import WorkSummary from "@/views/project-work/work-summary.vue"
import ResearchActivity from "@/views/research-activity/index.vue"
import { useI18n } from "vue-i18n"
import { useProjectInfoStore } from "../project-protocols/hooks/useProjectInfoStore"
import DocumentList from "./document-list.vue"
import MaterialLibrary from "./material-library.vue"
import MeetingLibrary from "./meeting-library.vue"

const features = useOrganizationModules()
const { projectInfo } = useProjectInfoStore()
const auth = useAuthStore()
const route = useRoute()
const { t } = useOrganizationTranslation()
const scope = computed(() =>
  projectInfo.value
    ? {
        scope_type: "project" as const,
        lab_id: projectInfo.value.lab_id,
        project_id: projectInfo.value.id,
      }
    : null,
)
const overview = computed(() => route.name === "project-overview")
const materials = computed(() => route.name === "project-materials")
const { locale } = useI18n()
const pins = ref<Awaited<ReturnType<typeof projectDocumentPins>>["items"]>([])
watchEffect((cleanup) => {
  let active = true
  cleanup(() => {
    active = false
  })
  pins.value = []
  if (overview.value && auth.isLogin && scope.value?.project_id && !projectInfo.value?.organization_reader) {
    void projectDocumentPins(scope.value.project_id).then(({ items }) => {
      if (active)
        pins.value = items
    }).catch(() => {})
  }
})
const shortcuts = ref<Awaited<ReturnType<typeof fetchKitShortcuts>>>([])
watchEffect(async (onCleanup) => {
  const project = projectInfo.value
  let current = true
  onCleanup(() => {
    current = false
  })
  shortcuts.value = []
  if (!overview.value || !auth.isLogin || !project?.user_lab_role)
    return
  try {
    const result = await fetchKitShortcuts(project.lab_id, project.id)
    if (current)
      shortcuts.value = result
  }
  catch {
    // The overview remains usable when this optional member-only section is unavailable.
  }
})
</script>

<template>
  <div v-if="scope" class="min-w-0 space-y-4" data-testid="project-research-workspace">
    <h1 v-if="overview || materials" class="aira-type-page-title" :class="{ 'sr-only': overview }">
      {{
        t(
          materials
            ? "page.researchDocuments.materials"
            : overview
              ? "page.researchDocuments.overview"
              : "page.documentUx.documents",
        )
      }}
    </h1>
    <template v-if="auth.isLogin">
      <section v-if="overview && projectInfo?.description" class="border border-gray-200 rounded-lg p-4">
        <h2 class="aira-type-section-title">
          {{ t('page.workPlanning.goals') }}
        </h2><p class="whitespace-pre-wrap">
          {{ projectInfo.description }}
        </p>
      </section>
      <nav v-if="overview" class="flex flex-wrap gap-4 text-primary">
        <router-link :to="{ name: 'my-work', query: { view: 'calendar', project: scope.project_id } }">
          {{ t("workCalendar.project") }} →
        </router-link>
        <template v-if="features.enabled('work')">
          <router-link v-for="view in ['plan', 'team']" :key="view" :to="{ name: 'project-work', params: route.params, query: { view } }">
            {{ t(view === 'plan' ? 'page.workPlanning.schedule' : 'page.workPlanning.team') }} →
          </router-link>
        </template>
      </nav>
      <section v-if="overview && pins.length" class="min-w-0 border rounded-lg p-4">
        <h2 class="aira-type-section-title mb-2 flex items-center gap-2"><icon-tabler-pin />{{ t("page.meetingPlan.pinned") }}</h2>
        <router-link v-for="doc in pins" :key="doc.id" class="flex items-center gap-2 py-1 text-primary" :to="{ name: 'research-document-detail', params: { documentId: doc.id } }">
          <icon-tabler-file-text class="shrink-0" /><span class="break-words">{{ doc.title }}</span><small>v{{ doc.revision }}</small>
        </router-link>
      </section>
      <work-summary v-if="overview && features.enabled('work')" :project-id="scope.project_id" />
      <section v-if="overview && shortcuts.length" class="border border-gray-200 rounded-lg p-4" data-testid="project-kit-shortcuts">
        <h2 class="aira-type-section-title mb-2">
          {{ t('page.scenarioKits.workbench') }}
        </h2>
        <div class="flex flex-wrap gap-x-5 gap-y-2">
          <router-link v-for="kit in shortcuts" :key="kit.id" :to="{ name: 'project-scenarios', params: route.params, query: { kit: kit.id } }" class="text-primary hover:underline">
            {{ kit.name[locale] || kit.name['en-US'] }}
          </router-link>
        </div>
      </section>
      <research-activity v-if="overview" :scope="scope" compact />
      <meeting-library v-if="!overview && features.enabled('meetings')" :project="scope.project_id" :files="materials" />
      <material-library v-if="materials" :scope="scope" />
      <document-list v-else :scope="scope" :scope-name="projectInfo?.name" :compact="overview" />
      <router-link v-if="overview" :to="{ name: 'project-documents', params: route.params }" class="inline-block text-primary">
        {{ t('page.researchDocuments.viewDocuments') }}
      </router-link>
    </template>
    <router-link v-else :to="{ name: 'project-protocols', params: route.params }">
      <n-button type="primary">
        {{ t("page.researchDocuments.viewProtocols") }}
      </n-button>
    </router-link>
  </div>
</template>
