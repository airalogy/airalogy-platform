<template>
  <project-tree-list v-slot="{ item, parent, summary }" :nodes="nodes">
    <lab-project-item
      :type="props.type" :item="item" :is-compact="false" class="min-w-0 flex-1"
      :fetch-count="props.fetchCount" :group-id="groupInfo?.id" :nested="!!parent" :summary="summary"
    >
      <global-role-tag
        v-if="type === 'group'" :item="item" :is-compact="false" type="group" :project-type="item.type"
      />
    </lab-project-item>
    <div class="project-edits ml-2 flex shrink-0 items-center">
      <template v-if="!item.organization_reader && checkPermission(item)">
        <n-button
          v-if="props.type === 'group'" class="mr-3" size="small"
          @click="showRoleChangeDialog(item as unknown as Api.Groups.GroupProjectItem)"
        >
          {{ $t("common.changeRole") }}
        </n-button>
        <edit-button :item="item" type="project" class="w-10!" :aria-label="`${$t('common.edit')} · ${item.name}`" />
      </template>
    </div>
  </project-tree-list>
</template>

<script setup lang="tsx">
import ProjectTreeList from "@/components/common/project-tree-list.vue"
import RoleChangeDialog from "@/components/common/role-change-dialog.vue"
import { getProjectRoleInfo, PROJECT_OWNER_AND_MANAGER, useClosableMessage } from "@/composables"
import { LAB_OWNER_AND_MANAGER } from "@/composables/useLabPermissions"
import { ProjectRole } from "@/enum"
import { putGroupsProjectRole } from "@/service/api/groups"
import { buildProjectTree } from "@/utils/project-tree"
import { $t } from "@airalogy/shared/locales"
import { useDialog } from "naive-ui"
import { useOrProvideLabInfoStore } from "../../hooks/useLabsInfoStore"
import LabProjectItem from "./lab-project-item.vue"

defineOptions({ name: "LabOrGroupProjectList" })
const props = withDefaults(defineProps<IProps>(), {
  list: () => [],
  type: "lab",
  groupInfo: null,
  fetchCount: true,
})

const emit = defineEmits<IEmits>()

interface IProps {
  list: (Api.Project.MyProjectInfo | Api.Groups.GroupProjectItem)[]
  type?: "lab" | "group"
  groupInfo?: Api.Groups.MyGroupsInfo | null
  labInfo?: Api.Lab.LabInfo | null
  fetchCount?: boolean
}

interface IEmits {
  (e: "update:role", data: { project_id: string, role: ProjectRole }): void
}

const { isManager } = useOrProvideLabInfoStore(null)

function checkPermission(item: Api.Project.MyProjectInfo | Api.Groups.GroupProjectItem) {
  if (isManager.value) {
    return true
  }

  const { type } = props

  if (type === "lab") {
    const { user_role, user_lab_role } = item as Api.Project.MyProjectInfo
    return LAB_OWNER_AND_MANAGER.includes(user_lab_role) || PROJECT_OWNER_AND_MANAGER.includes(user_role)
  }

  return false
}

const projectList = computed<Api.Project.MyProjectInfo[]>(() => {
  const { list, type, labInfo } = props
  if (type === "lab") {
    return list as Api.Project.MyProjectInfo[]
  }

  if (!labInfo) {
    return []
  }

  const { uid: labUid } = labInfo

  return list.map((item) => {
    const { group_role, ...rest } = item as Api.Groups.GroupProjectItem

    return {
      ...rest,
      lab_uid: labUid,
      user_role: group_role,
      group_role,
    } as any as Api.Project.MyProjectInfo
  })
})

const nodes = computed(() => buildProjectTree(projectList.value, props.type === "group"))

const message = useClosableMessage()
const dialog = useDialog()
// const roleRef = computed(() => (props.groupInfo?.user_role))
// const { projectRoleOptions } = useRoleDescription(roleRef, "group")

function showRoleChangeDialog(item: Api.Groups.GroupProjectItem) {
  const currentRole = item.group_role
  const newRole = ref<ProjectRole >(currentRole)
  const handleUpdateRole = (value: ProjectRole) => {
    newRole.value = value
  }

  const options = getProjectRoleInfo(ProjectRole.COLLABORATOR, item.type)

  dialog.info({
    title: `Change the ${props.type} role of ${item.name}?`,
    content: () =>
      (
        <RoleChangeDialog
          availableRoles={options}
          currentRole={currentRole}
          role={newRole.value}
          onUpdate:role={handleUpdateRole}
        />
      ),
    positiveText: "Confirm",
    negativeText: "Cancel",
    showIcon: false,
    class: "!w-fit",
    contentClass: "w-40vw",
    onPositiveClick: () => {
      if (newRole.value !== currentRole) {
        handleChangeRole(item, newRole.value)
      }
    },
  })
}

async function handleChangeRole(
  item: Api.Groups.GroupProjectItem,
  val: ProjectRole,
) {
  const { id, name } = item
  const groupId = props.groupInfo?.id

  if (!groupId) {
    message.error("Invalid group id.")
    return
  }

  const { data } = await putGroupsProjectRole(groupId, {
    projectId: id,
    role: val,
  })

  if (data) {
    message.success(`Successfully changed project "${name}" group role to "${ProjectRole[val]}". `)
    emit("update:role", data)
  }
  else {
    message.error(`Failed changing project "${name}" group role to "${ProjectRole[val]}". `)
  }
}
</script>

<style scoped>
.project-edits { min-width: 40px; }
@container (max-width: 540px) {
  .project-edits:empty { display: none; }
}
</style>
