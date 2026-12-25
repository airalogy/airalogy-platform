<script setup lang="ts">
import type { ProjectDirectory } from "@/service/api/project-people"
import PersonAvatar from "@/components/common/person-avatar.vue"
import { ambiguousName, nameKey } from "@/components/project/people"
import ProjectPersonDialog from "@/components/project/project-person-dialog.vue"
import { listProjectPeople } from "@/service/api/project-people"
import { useOrganizationModules } from "@/store/modules/organizationModules"
import { useI18n } from "vue-i18n"

const props = defineProps<{ projectId: string, canInvite: boolean }>()
defineEmits<{ invite: [name: string] }>()
const { t } = useI18n()
const route = useRoute()
const features = useOrganizationModules()
const directory = ref<ProjectDirectory>()
const editor = ref<InstanceType<typeof ProjectPersonDialog>>()
const filter = ref("")
const linked = ref(false)
const failed = ref(false)
const revision = ref(0)
watch([() => props.projectId, revision], async ([id], previous, cleanup) => {
  let active = true
  cleanup(() => {
    active = false
  })
  if (previous?.[0] !== id) {
    directory.value = undefined
    filter.value = ""
    linked.value = false
  }
  failed.value = false
  try {
    const result = await listProjectPeople(id)
    if (!active)
      return
    directory.value = result
    if (!previous?.length && result.people.length && result.people.every(p => p.user_id))
      linked.value = true
  }
  catch {
    if (active)
      failed.value = true
  }
}, { immediate: true })
const people = computed(() => directory.value?.people || [])
const bound = computed(() => people.value.filter(p => p.user_id).length)
const rows = computed(() => people.value.filter(p => Boolean(p.user_id) === linked.value
  && nameKey([p.name, p.display_name, p.organization].join(" ")).includes(nameKey(filter.value))))
function saved(person: { user_id: string | null }) {
  linked.value = !!person.user_id
  filter.value = ""
  revision.value++
  window.$message?.success(t("page.projectPeople.saved"))
}
</script>

<template>
  <section aria-labelledby="project-team-names" class="directory" data-testid="team-participants">
    <header>
      <h2 id="project-team-names" class="aira-type-section-title m-0">
        {{ t("page.projectPeople.directory") }}
      </h2>
      <n-button v-if="directory?.can_write" size="small" secondary type="primary" data-testid="team-add-person" @click="editor?.open()">
        <template #icon>
          <icon-tabler-user-plus />
        </template>
        {{ t("page.projectPeople.create") }}
      </n-button>
    </header>
    <p class="aira-type-meta m-0">
      {{ t("page.projectPeople.hint") }}
    </p>
    <n-alert v-if="failed" type="error">
      {{ t("page.projectTeam.loadFailed") }}
      <n-button text @click="revision++">
        {{ t("common.retry") }}
      </n-button>
    </n-alert>
    <p v-else-if="!directory" role="status">
      {{ t("page.projectTeam.loading") }}
    </p>
    <template v-else>
      <div v-if="people.length" class="filters">
        <div class="segment" role="group" :aria-label="t('page.projectPeople.account')">
          <button v-for="state in [false, true]" :key="String(state)" type="button" :aria-pressed="linked === state" @click="linked = state">
            {{ t(state ? "page.projectPeople.linked" : "page.projectPeople.unlinked") }}
            <span>{{ state ? bound : people.length - bound }}</span>
          </button>
        </div>
        <n-input v-if="people.length > 5 || filter" v-model:value="filter" clearable size="small" :placeholder="t('page.projectPeople.filter')" :aria-label="t('page.projectPeople.filter')">
          <template #prefix>
            <icon-tabler-search aria-hidden="true" />
          </template>
        </n-input>
      </div>
      <ul v-if="rows.length" class="people">
        <li v-for="p in rows" :key="p.id" data-testid="directory-row">
          <person-avatar :name="p.name" />
          <div class="identity">
            <strong>{{ p.name }}</strong>
            <span v-if="ambiguousName(p, people)" class="aira-type-meta"> #{{ p.id.slice(-6) }}</span>
            <p v-if="p.organization || p.user_id" class="aira-type-meta m-0">
              {{ [p.organization, p.user_id && p.display_name].filter(Boolean).join(" · ") }}
            </p>
          </div>
          <div class="work">
            <router-link v-if="features.enabled('work') && p.work_count" :to="{ name: 'project-work', params: route.params, query: { who: p.user_id ? `user:${p.user_id}` : `person:${p.id}`, scope: 'assigned', view: 'list' } }">
              <icon-tabler-checklist aria-hidden="true" />{{ t("page.projectPeople.work", { count: p.work_count }) }}
            </router-link>
            <router-link v-if="features.enabled('work') && p.collaboration_count" :to="{ name: 'project-work', params: route.params, query: { view: 'team', focusPerson: p.id } }">
              <icon-tabler-users aria-hidden="true" />{{ t("page.projectPeople.collaboration", { count: p.collaboration_count }) }}
            </router-link>
            <span v-if="features.enabled('work') && !p.work_count && !p.collaboration_count" class="aira-type-meta">{{ t("page.projectPeople.none") }}</span>
          </div>
          <div v-if="p.can_edit || (!p.user_id && canInvite)" class="actions">
            <n-button v-if="!p.user_id && canInvite" text @click="$emit('invite', p.name)">
              {{ t("page.projectPeople.invite") }}
            </n-button>
            <n-button v-if="p.can_edit" text type="primary" data-testid="team-person-edit" @click="editor?.open(p)">
              {{ t(!p.user_id && directory.can_manage_accounts ? "page.projectPeople.manage" : "page.projectPeople.edit") }}
            </n-button>
          </div>
        </li>
      </ul>
      <p v-else class="aira-type-meta m-0">
        {{ t(filter ? "page.projectPeople.noMatch" : linked ? "page.projectPeople.noLinked" : "page.projectPeople.noUnlinked") }}
      </p>
      <project-person-dialog ref="editor" :project-id="projectId" :people="people" :can-manage="directory.can_manage_accounts" @saved="saved" />
    </template>
  </section>
</template>

<style scoped>
.directory { min-width:0; display:grid; grid-template-columns:minmax(0,1fr); gap:12px; border-top:1px solid #e4eaf3; padding:20px 0; container-type:inline-size; }
header, .filters, .actions, .work, a { display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
header, .filters { justify-content:space-between; }
.filters .n-input { width:min(100%,16rem); }
.segment { display:flex; flex-wrap:wrap; gap:2px; padding:3px; border-radius:9px; background:#f1f5fa; }
.segment button { padding:6px 10px; display:inline-flex; align-items:center; gap:6px; font-size:.84rem; color:#51647e; border-radius:6px; }
.segment button[aria-pressed=true] { background:white; color:#155ec6; font-weight:600; box-shadow:0 1px 3px #23384e22; }
.people { list-style:none; margin:0; padding:0 14px; border:1px solid #e0e7f1; border-radius:12px; }
li { display:grid; grid-template-columns:auto minmax(0,1fr) auto auto; gap:12px; align-items:center; padding:12px 0; }
li + li { border-top:1px solid #edf1f7; }
.identity { overflow-wrap:anywhere; line-height:1.6; }
a { gap:4px; color:#175db8; font-size:.875rem; min-height:32px; }
a:hover { text-decoration:underline; }
.actions { gap:16px; padding-inline-start:8px; justify-content:end; }
.actions .n-button { min-height:32px; }
@container (max-width: 34rem) {
  li { grid-template-columns:auto minmax(0,1fr) auto; gap:4px 9px; padding:10px 0; }
  .actions { grid-column:1 / -1; padding:0; }
  .work { justify-content:end; gap:6px; max-width:9rem; }
  .actions .n-button, a, .segment button { min-height:40px; }
  .segment button { padding-inline:6px; }
  .filters .n-input { width:100%; }
}
</style>
