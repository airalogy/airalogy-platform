<template>
  <section class="people-workspace">
    <div class="people-toolbar">
      <nav class="people-views" :aria-label="$t('page.labs.access.peopleAndTeams')">
        <router-link
          :to="{ name: 'lab-members', params: { labUid: route.params.labUid } }"
          :aria-current="route.name === 'lab-members' ? 'page' : undefined"
        >
          {{ $t("page.labs.access.peopleDirectory") }}
        </router-link>
        <router-link
          :to="{ name: teamsRoute, params: { labUid: route.params.labUid } }"
          :aria-current="route.name === teamsRoute ? 'page' : undefined"
        >
          {{ instance.isStructuredLab ? $t("page.labs.access.organizationalUnits") : $t("page.labs.groups") }}
        </router-link>
      </nav>
      <template v-if="isManager && labInfo && route.name === 'lab-members'">
        <single-lab-invite-modal v-if="instance.isSingleLab && userLabRole" :current-role="userLabRole" />
        <global-add-member-table-modal
          v-else :id="labInfo.id" show-icon :trigger="$t('common.addMember')"
          type="lab" @modal:new-member="app.reloadPage(500)"
        />
      </template>
      <div v-if="isManager && labInfo && route.name === 'lab-groups'" class="flex flex-wrap gap-2">
        <add-project-to-group-modal :id="labInfo.id" :lab-info="labInfo" :trigger="$t('page.group.addProjectToGroup')" />
        <create-group-modal
          :lab-info="labInfo" :show-select="false" :project-list="projectList"
          @modal:new-group="openGroup"
        />
      </div>
    </div>

    <lab-members v-if="route.name === 'lab-members'" />
    <lab-groups v-else-if="route.name === 'lab-groups'" />
    <organizational-units v-else />
  </section>
</template>

<script setup lang="ts">
import { useAppStore } from "@/store/modules/app"
import { useInstanceStore } from "@/store/modules/instance"
import { defineAsyncComponent } from "vue"
import AddProjectToGroupModal from "../group/modules/add-project-to-group-modal.vue"
import { useLabInfoStore } from "./hooks/useLabsInfoStore"
import CreateGroupModal from "./modules/group/create-group-modal.vue"
import SingleLabInviteModal from "./modules/lab/single-lab-invite-modal.vue"

const LabMembers = defineAsyncComponent(() => import("./members.vue"))
const LabGroups = defineAsyncComponent(() => import("./groups.vue"))
const OrganizationalUnits = defineAsyncComponent(() => import("./organization.vue"))
const route = useRoute()
const router = useRouter()
const instance = useInstanceStore()
const teamsRoute = computed(() => instance.isStructuredLab ? "lab-organization" : "lab-groups")
const app = useAppStore()
const { labInfo, isManager, userLabRole } = useLabInfoStore()
const projectList = ref<Api.Project.MyProjectInfo[]>([])
provide("lab-project-list", projectList)

function openGroup(group: Api.Groups.MyGroupsInfo) {
  return router.push({ name: "lab-group-projects", params: { labUid: group.lab_uid, groupId: String(group.id) } })
}
</script>

<style scoped>
.people-workspace { min-width: 0; }
.people-toolbar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 18px; }
.people-views { display: inline-flex; flex-wrap: wrap; align-items: center; max-width: 100%; gap: 2px; padding: 3px; border-radius: 8px; background: #f1f4f8; }
.people-views a { display: inline-flex; align-items: center; min-height: 36px; padding: 0 12px; color: #44546a; border-radius: 6px; text-decoration: none; }
.people-views a[aria-current="page"] { background: white; color: #165bb7; font-weight: 600; box-shadow: 0 1px 3px #253a571f; }
.people-views a:focus-visible { outline: 2px solid #165bb7; outline-offset: 1px; }
</style>
