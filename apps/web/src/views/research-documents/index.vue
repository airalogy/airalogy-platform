<script setup lang="ts">
import type { TemplateScope } from "@/service/api/document-templates"
import type { DocumentRange } from "@/service/api/research-documents"
import type { ResearchLogScopeParams } from "@/service/api/research-log"
import LearningLink from "@/components/learning/learning-link.vue"
import { useOrganizationTranslation } from "@/composables/useOrganizationTranslation"
import { scopeKey, templateScopes } from "@/service/api/document-templates"
import { documentBrowseQuery } from "@/utils/documentBrowse"
import LabIcon from "~icons/tabler/building-community"
import ProjectIcon from "~icons/tabler/folder"
import AllIcon from "~icons/tabler/layout-grid"
import PrivateIcon from "~icons/tabler/lock"
import DocumentList from "./document-list.vue"
import DocumentSelect from "./document-select.vue"
import MaterialLibrary from "./material-library.vue"
import TemplateLibrary from "./template-library.vue"

const route = useRoute()
const router = useRouter()
const { t } = useOrganizationTranslation()
const tabs = ["documents", "materials", "templates"] as const
const tab = computed(() => tabs.includes(String(route.query.tab) as typeof tabs[number]) ? String(route.query.tab) : "documents")
const scopes = ref<TemplateScope[]>([])
const contextError = ref(false)
const scopesReady = ref(false)
const labels = { documents: "page.documentUx.documents", materials: "page.researchDocuments.materials", templates: "page.documentTemplates.library" } as const
async function selectTab(value: string) {
  await router.replace({ name: "research-documents", query: { ...route.query, tab: value } })
  void nextTick(() => document.getElementById(`research-${value}-tab`)?.focus())
}
function moveTab(delta: number) {
  const index = tabs.indexOf(tab.value as typeof tabs[number])
  void selectTab(tabs[(index + delta + tabs.length) % tabs.length])
}
const scope = computed<ResearchLogScopeParams>(() => {
  if (route.query.project_id)
    return { scope_type: "project", project_id: String(route.query.project_id) }
  if (route.query.lab_id)
    return { scope_type: "lab", lab_id: String(route.query.lab_id) }
  return { scope_type: "personal" }
})
const scopeOptions = computed(() => scopes.value.map(s => ({ value: scopeKey(s), label: `${t(`page.documentTemplates.${s.scope_type}`)}${s.name ? ` · ${s.name}` : ""}` })))
const range = computed<DocumentRange | undefined>(() => {
  const value = route.query.range
  return tab.value === "documents" && scope.value.scope_type === "personal" && (value === "all" || value === "projects") ? value : undefined
})
const labs = computed(() => scopes.value.filter(s => s.scope_type === "lab"))
const projects = computed(() => scopes.value.filter(s => s.scope_type === "project"))
const selectedProjects = computed(() => {
  if (scope.value.project_id)
    return [scope.value.project_id]
  const ids = route.query.project_ids
  return range.value === "projects" && typeof ids === "string" && ids
    ? [...new Set(ids.split(","))]
    : []
})
const projectOptions = computed(() => projects.value.map((s) => {
  const lab = labs.value.length === 1 ? labs.value[0] : null
  const prefix = lab ? `${lab.name} / ` : ""
  return { label: s.name.startsWith(prefix) ? s.name.slice(prefix.length) : s.name, value: s.project_id! }
}))
function missingProject(value: string) {
  return { value, label: t("documentLocations.missing") }
}
const activeLocation = computed(() => range.value === "projects" ? "project" : range.value || scope.value.scope_type)
const locations = computed(() => [
  { id: "all", label: t("documentLocations.all"), icon: AllIcon },
  { id: "personal", label: t("page.documentTemplates.personal"), icon: PrivateIcon },
  ...(labs.value.length ? [{ id: "lab", label: t("page.documentTemplates.lab"), icon: LabIcon }] : []),
  { id: "project", label: t("page.documentTemplates.project"), icon: ProjectIcon },
])
const writable = computed(() => {
  if (range.value === "all")
    return true
  if (!scopesReady.value)
    return undefined
  return projects.value.some(s =>
    s.can_write && (!selectedProjects.value.length || selectedProjects.value.includes(s.project_id!)),
  )
})
async function changeLocation(target: Record<string, string>) {
  const filters = tab.value === "documents" ? documentBrowseQuery(route.query) : {}
  await router.push({
    name: "research-documents",
    query: { tab: tab.value, ...filters, range: undefined, project_ids: undefined, page: undefined, read: undefined, ...target },
  })
}
function selectProjects(ids: string[]) {
  if (ids.length === 1)
    return changeLocation({ project_id: ids[0] })
  return changeLocation(ids.length ? { range: "projects", project_ids: ids.join(",") } : { range: "projects" })
}
function selectScope(key: string) {
  if (key === activeLocation.value && tab.value === "documents")
    return
  if (key === "all" || key === "project")
    return changeLocation({ range: key === "all" ? "all" : "projects" })
  const selected = key === "lab" ? labs.value[0] : scopes.value.find(s => scopeKey(s) === key)
  if (selected?.project_id)
    return changeLocation({ project_id: selected.project_id })
  return changeLocation(selected?.lab_id ? { lab_id: selected.lab_id } : {})
}
async function loadScopes() {
  try {
    scopes.value = (await templateScopes()).items
    scopesReady.value = true
    contextError.value = false
  }
  catch { contextError.value = true }
}
onMounted(loadScopes)
</script>

<template>
  <main class="document-center">
    <header class="center-header">
      <h1 class="aira-type-page-title m-0">
        {{ t('documentLocations.title') }}
      </h1>
      <div role="tablist" :aria-label="t('page.researchDocuments.title')">
        <button v-for="item in tabs" :id="`research-${item}-tab`" :key="item" type="button" role="tab" :aria-controls="`research-${item}-panel`" :aria-selected="tab === item" :tabindex="tab === item ? 0 : -1" @click="selectTab(item)" @keydown.right.prevent="moveTab(1)" @keydown.left.prevent="moveTab(-1)">
          {{ t(labels[item]) }}
        </button>
      </div>
      <learning-link v-if="tab === 'documents'" class="example-link" lesson="first-document" />
    </header>
    <n-alert v-if="contextError" type="warning" class="my-3">
      {{ t('page.researchDocuments.failed') }} <n-button @click="loadScopes">
        {{ t('common.retry') }}
      </n-button>
    </n-alert>
    <section :id="`research-${tab}-panel`" role="tabpanel" :aria-labelledby="`research-${tab}-tab`" tabindex="0">
      <div v-if="tab === 'documents'" class="locations">
        <span class="scope-label">{{ t('documentLocations.location') }}</span>
        <div role="group" :aria-label="t('documentLocations.location')" class="location-buttons">
          <button v-for="item in locations" :key="item.id" :data-testid="`documents-location-${item.id}`" :aria-pressed="activeLocation === item.id" @click="selectScope(item.id)">
            <component :is="item.icon" aria-hidden="true" />{{ item.label }}
          </button>
        </div>
        <n-select
          v-if="activeLocation === 'project'" multiple filterable clearable class="location-picker" data-testid="documents-scope"
          :value="selectedProjects" :options="projectOptions" :fallback-option="missingProject"
          :aria-label="t('documentLocations.projectPlaceholder')" :placeholder="t('documentLocations.pick')"
          @update:value="selectProjects"
        />
        <n-select
          v-if="activeLocation === 'lab' && labs.length > 1" filterable class="location-picker" data-testid="documents-lab"
          :value="scopeKey(scope)" :options="labs.map(s => ({ value: scopeKey(s), label: s.name }))"
          :aria-label="t('documentLocations.labPlaceholder')" @update:value="selectScope"
        />
      </div>
      <label v-else class="locations">
        <span class="scope-label">{{ t('documentLocations.location') }}</span>
        <document-select :value="scopeKey(scope)" class="w-full sm:max-w-96" :options="scopeOptions" :label="t('documentLocations.location')" data-testid="documents-scope" @update:value="selectScope" />
      </label>
      <document-list v-if="tab === 'documents'" in-center :scope="scope" :range="range" :project-ids="selectedProjects" :allow-create="writable" :scope-name="scopes.find(s => scopeKey(s) === scopeKey(scope))?.name" />
      <material-library v-else-if="tab === 'materials'" :scope="scope" />
      <template-library v-else :scope="scope" />
    </section>
  </main>
</template>

<style scoped>
.document-center { width:100%; min-width:0; max-width:72rem; margin-inline:auto; padding:clamp(1rem,3vw,2rem) clamp(.5rem,2vw,1.5rem); color:var(--aira-text-primary); }
.center-header, .locations, .location-buttons, [role=tablist] { display:flex; align-items:center; }
.center-header { gap:1rem 2rem; border-bottom:1px solid #dfe7f0; flex-wrap:wrap; }
.center-header h1 { padding-bottom:.7rem; }
.example-link { margin-left:auto; padding-bottom:.7rem; }
[role=tablist] { gap:1.4rem; align-self:stretch; }
[role=tab] { font-size:1rem; color:#526480; border-bottom:3px solid transparent; align-self:stretch; padding:0 2px .65rem; }
[role=tab][aria-selected=true] { color:#1262cd; font-weight:600; border-color:#1677ff; }
.locations { gap:.7rem 1rem; margin-block:1.25rem; flex-wrap:wrap; }
.scope-label { color:#596c84; font-size:.875rem; }
.location-buttons { gap:3px; border-radius:10px; padding:4px; background:#f0f4f9; }
.location-buttons button { display:flex; align-items:center; gap:.4rem; justify-content:center; padding:.45rem .85rem; border-radius:7px; color:#4b617d; }
.location-buttons button[aria-pressed=true] { color:#155ec0; background:white; font-weight:600; box-shadow:0 1px 4px #1325441c; }
.location-buttons button:hover, [role=tab]:hover { color:#1262cd; }
.location-picker { flex:1 1 16rem; min-width:0; max-width:32rem; }
button:focus-visible { outline:2px solid #1677ff; outline-offset:1px; }
@media(max-width:700px) {
  .center-header { gap:.4rem; }
  [role=tablist] { width:100%; order:1; gap:1rem; }
  [role=tab] { min-height:42px; font-size:.92rem; }
  .locations { margin-block:1rem; }
  .scope-label { position:absolute; clip-path:inset(50%); height:1px; width:1px; overflow:hidden; }
  .location-buttons, .location-picker { width:100%; max-width:100%; }
  .location-buttons button { flex:1 1 auto; padding:.45rem .15rem; min-height:38px; font-size:clamp(.75rem,3.5vw,.91rem); }
  .location-buttons svg { display:none; }
}
</style>
