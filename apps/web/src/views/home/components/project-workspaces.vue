<script setup lang="ts">
import type { PinnedItem } from "@/service/api/pinned-items"
import type { WorkspaceProject } from "@/service/api/workspace"
import type { ProjectCard } from "@/utils/projectWorkspace"
import type { RouteLocationRaw } from "vue-router"
import { useSingleLabWorkspace } from "@/composables/useSingleLabWorkspace"
import { useUnitWorkspace } from "@/composables/useUnitWorkspace"
import { workspaceShortcutsKey } from "@/composables/useWorkspaceShortcuts"
import { PinnedResourceType } from "@/service/api/pinned-items"
import { useInstanceStore } from "@/store/modules/instance"
import { useOrganizationModules } from "@/store/modules/organizationModules"
import { resumeRecording } from "@/utils/recordDrafts"
import CreateProjectModal from "@/views/projects/modules/create-project-modal.vue"
import PinIcon from "~icons/tabler/pin"
import { useI18n } from "vue-i18n"

const props = defineProps<{ pins: PinnedItem[], pinningKeys: Set<string> }>()
const emit = defineEmits<{ togglePin: [payload: { resourceType: PinnedResourceType, resourceId: string }] }>()
const features = useOrganizationModules()
const scope = useUnitWorkspace()
const instance = useInstanceStore()
const { canManageLab } = useSingleLabWorkspace()
const { t } = useI18n()
const { projects: cards, historyLoading: loading, historyError: error, refresh: load } = inject(workspaceShortcutsKey)!
const expanded = ref(false)
const visibleCards = computed(() => expanded.value ? cards.value : cards.value.slice(0, 3))
const hasHistory = computed(() => cards.value.some(item => item.lastUsed > 0 || item.pinned_id))
function projectRoute(item: WorkspaceProject, section: "overview" | "protocols" | "documents" | "work" = "overview"): RouteLocationRaw {
  return { name: `project-${section}`, params: { labUid: item.lab_uid, projectUid: item.uid } }
}
function resumeRoute(item: ProjectCard): RouteLocationRaw {
  if (item.draft && item.target) {
    return resumeRecording(item.target.route.params, item.draft)
  }
  return item.target?.route || projectRoute(item)
}
function targetTitle(item: ProjectCard) {
  const target = item.target
  if (!target)
    return t("page.home.workspace.noTarget")
  if (target.kind === "project")
    return target.title || t(`page.home.workspace.section.${target.section || "overview"}`)
  if (target.kind === "record")
    return t("page.home.workspace.recordTitle", { name: target.title, number: target.record_number })
  return target.title || item.name
}
function pinKey(item: ProjectCard) {
  return `${PinnedResourceType.Project}:${item.id}`
}
function isPinned(item: ProjectCard) {
  return props.pins.some(pin => pin.resource_type === PinnedResourceType.Project && pin.resource_id === item.id)
}
</script>

<template>
  <section data-testid="home-project-workspaces" :aria-label="t(hasHistory ? 'page.home.desk.frequent' : 'page.home.desk.available')">
    <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
      <h2 class="aira-type-section-title m-0">
        {{ t(hasHistory ? 'page.home.desk.frequent' : 'page.home.desk.available') }}<span v-if="scope.filter" class="aira-type-meta ml-2">{{ scope.label(scope.selected) }}</span>
      </h2>
      <div class="flex flex-wrap items-center gap-x-4 gap-y-1">
        <router-link v-if="canManageLab" :to="{ name: 'projects-research-overview' }" class="text-primary hover:underline">
          {{ t('page.orgResearch.title') }}
        </router-link>
        <router-link :to="{ name: 'project-dashboard' }" class="text-primary hover:underline">
          {{ t('page.home.workspace.allProjects') }} →
        </router-link>
      </div>
    </div>
    <n-alert v-if="error" type="error" :title="t('page.home.workspace.loadError')" data-testid="home-project-error">
      <n-button size="small" @click="load">
        {{ t('common.retry') }}
      </n-button>
    </n-alert>
    <div v-else-if="loading && !cards.length" class="grid gap-3 sm:grid-cols-2" role="status" :aria-label="t('common.loading')">
      <n-skeleton v-for="index in 2" :key="index" height="105px" :sharp="false" />
    </div>
    <template v-else>
      <p v-if="cards.length && !hasHistory && !scope.filter" class="aira-type-meta mb-3" data-testid="home-project-history-hint">
        {{ t('page.home.workspace.firstVisitHint') }}
      </p>
      <div v-if="cards.length" class="project-links">
        <article v-for="item in visibleCards" :key="item.id" class="project-workspace" data-testid="home-project-card" :data-project-id="item.id">
          <div class="flex items-start justify-between gap-3">
            <div class="min-w-0">
              <p v-if="!instance.isSingleLab" class="aira-type-meta m-0 break-words">
                {{ item.lab_name }}
              </p>
              <router-link :to="projectRoute(item)" class="aira-type-card-title mt-1 block break-words hover:text-primary" data-testid="home-open-project">
                {{ item.name }}
              </router-link>
            </div>
            <n-button quaternary size="small" :aria-label="t(isPinned(item) ? 'icon.unpin' : 'icon.pin')" :title="t(isPinned(item) ? 'icon.unpin' : 'icon.pin')" :aria-pressed="isPinned(item)" :loading="pinningKeys.has(pinKey(item))" @click="emit('togglePin', { resourceType: PinnedResourceType.Project, resourceId: item.id })">
              <n-icon :component="PinIcon" :size="18" :class="{ 'text-primary': isPinned(item) }" />
            </n-button>
          </div>
          <p v-if="item.target" class="aira-type-meta mt-1 mb-0 truncate" :title="targetTitle(item)">
            <span>{{ targetTitle(item) }}</span>
            <template v-if="item.lastUsed"> · <n-time :time="item.lastUsed" type="relative" /></template>
          </p>
          <div class="mt-auto flex flex-wrap items-center gap-x-3 pt-2 text-sm">
            <router-link v-if="item.target" :to="resumeRoute(item)" class="project-workspace__resume" data-testid="home-resume-project">
              {{ t(item.draft ? 'page.home.workspace.resumeDraft' : item.target.kind === 'recording' ? 'page.home.workbench.viewProtocolAction' : 'page.home.workspace.resume') }} →
            </router-link>
            <router-link v-else :to="projectRoute(item)" class="project-workspace__resume">
              {{ t('page.home.workbench.openProjectAction') }} →
            </router-link>
            <router-link :to="projectRoute(item, 'protocols')" class="text-primary hover:underline">
              {{ t('page.home.workspace.section.protocols') }}
            </router-link>
            <router-link v-if="features.enabled('work')" :to="projectRoute(item, 'work')" class="text-primary hover:underline" data-testid="home-project-work">
              {{ t('page.projectWork.title') }}
            </router-link>
            <router-link :to="projectRoute(item, 'documents')" class="text-primary hover:underline">
              {{ t('page.home.workspace.section.documents') }}
            </router-link>
          </div>
          <p v-if="item.draft" class="aira-type-meta mb-0 mt-2">
            {{ t(item.draft.revision ? 'page.home.desk.sync' : 'page.home.workbench.savedOnDevice') }}
          </p>
        </article>
      </div>
      <div v-else class="border border-gray-300 rounded-xl border-dashed p-5">
        <p class="aira-type-body mb-4 mt-0">
          {{ t('page.home.workspace.empty') }}
        </p>
        <create-project-modal :button-props="{ type: 'primary' }" :show-icon="false" :trigger="t('page.home.workbench.createProjectAction')" />
      </div>
      <n-button v-if="cards.length > 3" class="mt-3" quaternary @click="expanded = !expanded">
        {{ t(expanded ? 'page.home.workspace.showLess' : 'page.home.workspace.showMore', { count: cards.length }) }}
      </n-button>
    </template>
  </section>
</template>

<style scoped>
.project-links { display:grid; gap:12px; grid-template-columns:repeat(auto-fit,minmax(min(100%, 255px),1fr)); }
.project-workspace { display:flex; flex-direction:column; min-width:0; border:1px solid #dfe6f0; border-radius:12px; padding:12px 16px; background:white; }
.project-workspace__resume { color:#155dc0; font-weight:500; }
.project-workspace a { line-height:1.55; overflow-wrap:anywhere; }
.project-workspace a:hover { text-decoration:underline; }
.project-workspace a:focus-visible { outline:2px solid #1976ed; outline-offset:3px; }
@media(max-width:800px) { .project-workspace a { display:inline-flex; min-height:38px; align-items:center; } }
</style>
