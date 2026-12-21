<template>
  <div v-if="loading && !organizationalUnits.length" class="organization-state" aria-busy="true">
    <n-spin />
  </div>
  <div v-else-if="loadFailed" class="organization-state" role="alert">
    <span>{{ $t("resourceAccess.loadFailed") }}</span>
    <n-button size="small" @click="load">
      {{ $t("common.retry") }}
    </n-button>
  </div>
  <div v-else-if="!organizationalUnits.length" class="organization-state">
    <structure-icon class="empty-teams-icon" aria-hidden="true" />
    <p class="empty-teams-title">
      {{ $t("page.labs.access.noUnits") }}
    </p>
    <n-button v-if="canCreateUnit" type="primary" @click="openUnitModal()">
      {{ $t("page.labs.access.createUnit") }}
    </n-button>
  </div>
  <div v-else class="organization-workspace">
    <aside class="organization-tree-pane" :class="{ 'tree-closed': treeClosed }">
      <div class="pane-header">
        <h3 class="aira-type-card-title">
          {{ $t("page.labs.access.unitTreeTitle") }}
          <span class="aira-type-meta">{{ $t("page.labs.access.unitCount", { count: organizationalUnits.length }) }}</span>
        </h3>
        <div class="header-actions">
          <n-button
            class="tree-toggle" text type="primary" aria-controls="unit-directory" :aria-expanded="!treeClosed"
            @click="treeClosed = !treeClosed"
          >
            {{ $t(treeClosed ? 'page.labs.access.unitExpand' : 'page.labs.access.unitCollapse') }}
          </n-button>
          <n-tooltip v-if="canCreateUnit">
            <template #trigger>
              <n-button quaternary circle type="primary" :aria-label="$t('page.labs.access.createUnit')" @click="openUnitModal()">
                <template #icon>
                  <icon-ion-add-outline />
                </template>
              </n-button>
            </template>
            {{ $t("page.labs.access.createUnit") }}
          </n-tooltip>
        </div>
      </div>
      <div id="unit-directory">
        <n-input
          v-model:value="search" clearable :placeholder="$t('page.labs.access.unitFind')"
          :input-props="{ 'aria-label': $t('page.labs.access.unitFind') }"
        >
          <template #prefix>
            <search-icon aria-hidden="true" />
          </template>
        </n-input>
        <n-spin :show="loading">
          <n-tree
            block-line show-line default-expand-all
            :indent="16" :pattern="search.trim()" :filter="matchUnit" :show-irrelevant-nodes="false"
            :data="treeData" :selected-keys="selectedUnitId ? [selectedUnitId] : []"
            @update:selected-keys="selectUnit"
          />
        </n-spin>
      </div>
    </aside>

    <section class="organization-detail-pane">
      <template v-if="selectedUnit">
        <nav v-if="ancestors.length" class="unit-path aira-type-meta" :aria-label="$t('page.labs.access.unitPath')">
          <template v-for="parent in ancestors" :key="parent.id">
            <button type="button" @click="selectUnit([parent.id])">
              {{ parent.name }}
            </button>
            <chevron-icon aria-hidden="true" />
          </template>
        </nav>
        <header class="detail-header">
          <h3 ref="unitHeading" class="aira-type-section-title" tabindex="-1">
            {{ selectedUnit.name }}
          </h3>
          <div v-if="canManageSelectedUnit" class="header-actions">
            <n-button quaternary circle :aria-label="$t('page.labs.access.editUnit')" :title="$t('page.labs.access.editUnit')" @click="openUnitModal(selectedUnit)">
              <template #icon>
                <icon-ion-pencil-outline />
              </template>
            </n-button>
            <n-popconfirm @positive-click="removeSelectedUnit">
              <template #trigger>
                <n-button quaternary circle type="error" :disabled="saving" :aria-label="$t('common.delete')" :title="$t('common.delete')">
                  <template #icon>
                    <icon-ion-trash-outline />
                  </template>
                </n-button>
              </template>
              {{ $t("page.labs.access.unitDelete") }}
            </n-popconfirm>
          </div>
        </header>
        <div class="unit-meta aira-type-meta">
          <n-tag size="small" :bordered="false" type="info">
            {{ selectedUnit.type_label || unitTypeLabel(selectedUnit.unit_type) }}
          </n-tag>
          <span>{{ selectedUnit.uid }}</span>
        </div>
        <p v-if="selectedUnit.description" class="unit-description aira-type-body">
          {{ selectedUnit.description }}
        </p>
        <div class="unit-actions">
          <router-link v-if="instance.isSingleLab" :to="{ name: 'project-dashboard', query: { unit: selectedUnit.id } }">
            <folder-icon aria-hidden="true" /> {{ $t("page.labs.access.unitOpenProjects") }}
          </router-link>
          <template v-if="canManageSelectedUnit">
            <button v-if="ancestors.length + 1 < maxDepth" type="button" data-testid="add-subunit" @click="openUnitModal(undefined, selectedUnit.id)">
              <icon-ion-add-outline aria-hidden="true" /> {{ $t("page.labs.access.unitChild") }}
            </button>
            <span v-else class="aira-type-meta">{{ $t("page.labs.access.unitLimit", { count: maxDepth }) }}</span>
          </template>
        </div>

        <operation-feedback v-if="actionError" :message="actionError" />
        <div class="member-toolbar">
          <h4 class="aira-type-card-title">
            {{ $t("page.labs.members") }} <span class="aira-type-meta">{{ selectedUnit.members.length }}</span>
          </h4>
          <n-button v-if="canManageSelectedUnit" type="primary" :disabled="saving" @click="openMemberModal">
            <template #icon>
              <icon-local-user-plus />
            </template>
            {{ $t("common.addMember") }}
          </n-button>
        </div>
        <p v-if="!selectedUnit.members.length" class="empty-members aira-type-meta">
          {{ $t("page.labs.access.unitNoMembers") }}
        </p>
        <ul v-else class="unit-members">
          <li v-for="member in selectedUnit.members" :key="member.id">
            <div class="member-identity">
              <span class="member-initial" aria-hidden="true">{{ (member.name || member.username).slice(0, 1) }}</span>
              <div class="min-w-0">
                <strong class="aira-type-item-title">{{ member.name || member.username }}</strong>
                <div class="aira-type-meta">
                  @{{ member.username }}
                </div>
              </div>
            </div>
            <div v-if="canManageSelectedUnit" class="member-actions">
              <n-select
                :value="member.membership_role" :options="membershipRoleOptions" :disabled="saving"
                :aria-label="`${member.name || member.username} · ${$t('common.role')}`"
                @update:value="updateMemberRole(member, $event)"
              />
              <n-popconfirm @positive-click="removeMember(member)">
                <template #trigger>
                  <n-button
                    quaternary circle :disabled="saving" :title="$t('common.remove')"
                    :aria-label="$t('page.labs.access.unitRemoveMember', { name: member.name || member.username })"
                  >
                    <template #icon>
                      <remove-icon />
                    </template>
                  </n-button>
                </template>
                {{ $t("page.labs.access.removeUnitMemberConfirm") }}
              </n-popconfirm>
            </div>
            <n-tag v-else size="small" :bordered="false">
              {{ roleLabel(member.membership_role) }}
            </n-tag>
          </li>
        </ul>
      </template>
      <n-empty v-else :description="$t('page.labs.access.selectUnit')" class="m-auto" />
    </section>
  </div>

  <n-modal
    v-model:show="unitModalVisible" preset="card" class="aira-dialog" style="--aira-dialog-width: 34rem"
    :mask-closable="false" :close-on-esc="!saving" :closable="!saving"
    :title="editingUnit ? $t('page.labs.access.editUnit') : $t('page.labs.access.createUnit')"
  >
    <operation-feedback v-if="formError" class="mb-4" />
    <n-form ref="unitFormRef" :model="unitForm" :rules="unitRules" :disabled="saving" label-placement="top">
      <n-form-item v-if="!editingUnit || canManageLab" :label="$t('page.labs.access.parentUnit')" path="parentUnitId">
        <n-tree-select
          v-model:value="unitForm.parentUnitId" :clearable="canManageLab" filterable :options="parentOptions"
          :placeholder="$t('page.labs.access.rootUnit')" data-testid="unit-parent"
        />
      </n-form-item>
      <n-form-item :label="$t('common.name')" path="name">
        <n-input v-model:value="unitForm.name" maxlength="64" show-count data-testid="unit-name" />
      </n-form-item>
      <n-form-item v-if="!editingUnit" :label="$t('page.labs.access.unitId')" path="uid">
        <n-input v-model:value="unitForm.uid" maxlength="32" placeholder="molecular_biology" data-testid="unit-uid" />
      </n-form-item>
      <div class="unit-types">
        <n-form-item :label="$t('page.labs.access.unitType')" path="unitType">
          <n-select v-model:value="unitForm.unitType" :options="unitTypeOptions" />
        </n-form-item>
        <n-form-item :label="$t('page.labs.access.unitLabel')">
          <n-input v-model:value="unitForm.typeLabel" maxlength="32" :placeholder="$t('page.labs.access.unitExample')" />
        </n-form-item>
      </div>
      <n-form-item :label="$t('common.description')" :show-feedback="false">
        <n-input v-model:value="unitForm.description" type="textarea" :autosize="{ minRows: 2, maxRows: 4 }" maxlength="256" show-count />
      </n-form-item>
      <p class="aira-type-meta mb-0 mt-3">
        {{ $t("page.labs.access.unitDepth", { count: maxDepth }) }}
      </p>
    </n-form>
    <template #footer>
      <div class="flex justify-end gap-3">
        <n-button :disabled="saving" @click="unitModalVisible = false">
          {{ $t("common.cancel") }}
        </n-button>
        <n-button type="primary" :loading="saving" @click="saveUnit">
          {{ $t("common.confirm") }}
        </n-button>
      </div>
    </template>
  </n-modal>

  <n-modal v-model:show="memberModalVisible" preset="card" class="aira-dialog" style="--aira-dialog-width: 28rem" :title="$t('common.addMember')" :mask-closable="false" :closable="!saving" :close-on-esc="!saving">
    <operation-feedback v-if="formError" :message="$t('page.labs.access.unitMemberError')" class="mb-4" />
    <n-form label-placement="top" :disabled="saving">
      <n-form-item :label="$t('page.labs.access.member')">
        <n-select v-model:value="memberForm.userId" filterable :options="availableMemberOptions" />
      </n-form-item>
      <n-form-item :label="$t('common.role')">
        <n-select v-model:value="memberForm.membershipRole" :options="membershipRoleOptions" />
      </n-form-item>
    </n-form>
    <template #footer>
      <div class="flex justify-end gap-3">
        <n-button :disabled="saving" @click="memberModalVisible = false">
          {{ $t("common.cancel") }}
        </n-button>
        <n-button type="primary" :loading="saving" :disabled="!memberForm.userId" @click="saveMember">
          {{ $t("common.confirm") }}
        </n-button>
      </div>
    </template>
  </n-modal>
</template>

<script setup lang="ts">
import type { LabOrganizationalUnit, OrganizationalUnitMember, OrganizationalUnitMembershipRole, OrganizationalUnitType } from "@/service/api/access"
import type { FormInst, FormRules, TreeOption } from "naive-ui"
import { useClosableMessage } from "@/composables"
import { useOrganizationTranslation } from "@/composables/useOrganizationTranslation"
import { useUnitWorkspace } from "@/composables/useUnitWorkspace"
import { LabRole } from "@/enum"
import {
  deleteOrganizationalUnit,
  deleteOrganizationalUnitMember,
  fetchLabOrganizationalUnits,
  postOrganizationalUnit,
  putOrganizationalUnit,
  putOrganizationalUnitMember,
} from "@/service/api/access"
import { fetchLabMemberList } from "@/service/api/labs"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"
import ChevronIcon from "~icons/tabler/chevron-right"
import FolderIcon from "~icons/tabler/folder"
import SearchIcon from "~icons/tabler/search"
import StructureIcon from "~icons/tabler/sitemap"
import RemoveIcon from "~icons/tabler/user-minus"
import { useLabInfoStore } from "./hooks/useLabsInfoStore"

defineOptions({ name: "LabOrganizationalUnits" })

const { t: $t } = useOrganizationTranslation()

const message = useClosableMessage()
const { labInfo, userLabRole } = useLabInfoStore()!
const { userInfo } = useAuthStore()
const canManageLab = computed(() => userLabRole.value === LabRole.OWNER || userLabRole.value === LabRole.MANAGER)
const instance = useInstanceStore()
const scope = useUnitWorkspace()
const loading = ref(true)
const loadFailed = ref(false)
const saving = ref(false)
const maxDepth = ref(10)
const treeClosed = ref(false)
const unitHeading = ref<HTMLElement>()
const search = ref("")
const formError = ref(false)
const actionError = ref("")
const organizationalUnits = ref<LabOrganizationalUnit[]>([])
const labMembers = ref<Api.Lab.MemberListItem[]>([])
const selectedUnitId = ref<number | null>(null)
const byId = computed(() => new Map(organizationalUnits.value.map(unit => [unit.id, unit])))
const selectedUnit = computed(() => byId.value.get(selectedUnitId.value ?? 0) ?? null)
function parentsOf(unit: LabOrganizationalUnit) {
  const result: LabOrganizationalUnit[] = []
  let parent = byId.value.get(unit.parent_unit_id ?? 0)
  while (parent && result.length < 32) {
    result.unshift(parent)
    parent = byId.value.get(parent.parent_unit_id ?? 0)
  }
  return result
}
const ancestors = computed(() => selectedUnit.value ? parentsOf(selectedUnit.value) : [])
const editingUnit = ref<LabOrganizationalUnit | null>(null)
const membershipRoleOptions = computed(() => [
  { label: $t("page.labs.access.unitManager"), value: "manager" },
  { label: $t("page.labs.access.unitMember"), value: "member" },
])
const unitTypeOptions = computed(() => ([
  "department",
  "research_group",
  "core_facility",
  "project_team",
  "committee",
  "other",
] as OrganizationalUnitType[]).map(value => ({ label: unitTypeLabel(value), value })))

function unitTypeLabel(type: OrganizationalUnitType) {
  return $t(`page.labs.access.unitTypes.${type}`)
}

function canManageUnit(unit: LabOrganizationalUnit | null) {
  if (!unit)
    return false
  if (canManageLab.value)
    return true
  return [unit, ...parentsOf(unit)].some(item =>
    item.members.some(member => member.id === String(userInfo.id) && member.membership_role === "manager"))
}

const canManageSelectedUnit = computed(() => canManageUnit(selectedUnit.value))
const manageableUnits = computed(() => organizationalUnits.value.filter(unit => canManageUnit(unit)))

const branches = computed(() => {
  const children = new Map<number | null, LabOrganizationalUnit[]>()
  for (const unit of organizationalUnits.value) {
    const siblings = children.get(unit.parent_unit_id) ?? []
    siblings.push(unit)
    children.set(unit.parent_unit_id, siblings)
  }
  return children
})

function buildTree(parentId: number | null = null, excludedId?: number, remaining?: number): TreeOption[] {
  return (branches.value.get(parentId) ?? [])
    .filter(unit => unit.id !== excludedId)
    .map((unit) => {
      const type = unit.type_label || unitTypeLabel(unit.unit_type)
      const children = buildTree(unit.id, excludedId, remaining === undefined ? undefined : remaining - 1)
      return {
        key: unit.id,
        label: unit.name.endsWith(type) ? unit.name : `${unit.name} · ${type}`,
        disabled: remaining !== undefined && remaining < 1,
        children: children.length ? children : undefined,
      }
    })
}

function matchUnit(pattern: string, node: TreeOption) {
  return `${node.label} ${byId.value.get(Number(node.key))?.uid ?? ""}`.toLowerCase().includes(pattern.toLowerCase())
}

function subtreeHeight(id: number): number {
  return 1 + Math.max(0, ...(branches.value.get(id) ?? []).map(child => subtreeHeight(child.id)))
}

const treeData = computed(() => buildTree())
const eligibleParents = computed(() => manageableUnits.value.filter(unit => parentsOf(unit).length + 1 < maxDepth.value))
const canCreateUnit = computed(() => canManageLab.value || eligibleParents.value.length > 0)
const parentOptions = computed(() => canManageLab.value
  ? buildTree(null, editingUnit.value?.id, maxDepth.value - (editingUnit.value ? subtreeHeight(editingUnit.value.id) : 1))
  : eligibleParents.value.map(unit => ({ key: unit.id, label: [...parentsOf(unit), unit].map(item => item.name).join(" / ") })))

async function load() {
  if (!labInfo.value?.id)
    return
  loading.value = true
  loadFailed.value = false
  try {
    const [unitResult, memberResult] = await Promise.all([
      fetchLabOrganizationalUnits(String(labInfo.value.id)),
      fetchLabMemberList(String(labInfo.value.id), { page: 1, pageSize: 1000 }),
    ])
    if (!unitResult.data) {
      loadFailed.value = true
      return
    }
    maxDepth.value = unitResult.data.max_depth ?? 10
    organizationalUnits.value = unitResult.data.organizational_units
    void scope.reload()
    labMembers.value = memberResult?.users || []
    if (!selectedUnitId.value || !organizationalUnits.value.some(unit => unit.id === selectedUnitId.value)) {
      selectedUnitId.value = branches.value.get(null)?.[0]?.id ?? organizationalUnits.value[0]?.id ?? null
    }
  }
  catch {
    loadFailed.value = true
  }
  finally {
    loading.value = false
  }
}

function selectUnit(keys: Array<string | number>) {
  // A second tap opens the current unit too, without clearing its selection.
  if (keys.length)
    selectedUnitId.value = Number(keys[0])
  actionError.value = ""
  if (window.matchMedia("(max-width: 760px)").matches) {
    treeClosed.value = true
    nextTick(() => unitHeading.value?.focus({ preventScroll: true }))
  }
}

const unitModalVisible = ref(false)
const unitFormRef = ref<FormInst | null>(null)
const unitForm = reactive({
  typeLabel: "",
  name: "",
  uid: "",
  description: "",
  unitType: "research_group" as OrganizationalUnitType,
  parentUnitId: null as number | null,
})
const unitRules: FormRules = {
  parentUnitId: { validator: (_, value) => canManageLab.value || !!editingUnit.value || !!value, message: $t("page.labs.access.unitParentRequired"), trigger: "change" },
  name: { required: true, message: $t("page.labs.access.unitNameRequired"), trigger: ["input", "blur"] },
  uid: { required: true, pattern: /^[a-z][a-z0-9_]{2,31}$/, message: $t("page.labs.access.unitIdHint"), trigger: ["input", "blur"] },
}

function openUnitModal(unit?: LabOrganizationalUnit, parentId?: number) {
  formError.value = false
  const defaultParent = eligibleParents.value.find(parent => parent.id === selectedUnitId.value) ?? eligibleParents.value[0]
  editingUnit.value = unit || null
  Object.assign(unitForm, {
    name: unit?.name || "",
    uid: unit?.uid || "",
    description: unit?.description || "",
    typeLabel: unit?.type_label || "",
    unitType: unit?.unit_type || "research_group",
    parentUnitId: unit ? unit.parent_unit_id : parentId ?? (canManageLab.value ? null : defaultParent?.id ?? null),
  })
  unitModalVisible.value = true
}

async function saveUnit() {
  if (saving.value || !labInfo.value?.id)
    return
  const valid = await unitFormRef.value?.validate().then(() => true, () => false)
  if (!valid || saving.value)
    return
  saving.value = true
  formError.value = false
  try {
    if (editingUnit.value) {
      const result = await putOrganizationalUnit(editingUnit.value.id, {
        name: unitForm.name,
        description: unitForm.description,
        typeLabel: unitForm.typeLabel.trim() || null,
        unitType: unitForm.unitType,
        parentUnitId: unitForm.parentUnitId,
        updateParent: canManageLab.value,
      })
      if (result.error) {
        formError.value = true
        return
      }
    }
    else {
      const result = await postOrganizationalUnit({
        labId: String(labInfo.value.id),
        uid: unitForm.uid,
        name: unitForm.name,
        description: unitForm.description,
        typeLabel: unitForm.typeLabel.trim() || null,
        unitType: unitForm.unitType,
        parentUnitId: unitForm.parentUnitId,
      })
      if (!result.data) {
        formError.value = true
        return
      }
      selectedUnitId.value = result.data.id
    }
    search.value = ""
    actionError.value = ""
    treeClosed.value = window.matchMedia("(max-width: 760px)").matches
    unitModalVisible.value = false
    message.success($t("page.labs.access.saved"))
    await load()
  }
  catch {
    formError.value = true
  }
  finally {
    saving.value = false
  }
}

const memberModalVisible = ref(false)
async function applyChange(write: () => Promise<{ error?: unknown }>, errorMessage: string) {
  if (saving.value)
    return
  saving.value = true
  actionError.value = ""
  formError.value = false
  try {
    const result = await write()
    if (result.error)
      throw result.error
    memberModalVisible.value = false
    message.success($t("page.labs.access.saved"))
    await load()
  }
  catch {
    if (memberModalVisible.value)
      formError.value = true
    else
      actionError.value = errorMessage
  }
  finally {
    saving.value = false
  }
}

function removeSelectedUnit() {
  const unit = selectedUnit.value
  if (unit)
    return applyChange(() => deleteOrganizationalUnit(unit.id), $t("page.labs.access.unitDeleteBlocked"))
}

const memberForm = reactive({ userId: null as string | null, membershipRole: "member" as OrganizationalUnitMembershipRole })
const availableMemberOptions = computed(() => {
  const currentIds = new Set(selectedUnit.value?.members.map(member => member.id) || [])
  return labMembers.value
    .filter(member => !currentIds.has(String(member.id)))
    .map(member => ({ label: `${member.name || member.username} (@${member.username})`, value: String(member.id) }))
})

function roleLabel(role: OrganizationalUnitMembershipRole) {
  return role === "manager" ? $t("page.labs.access.unitManager") : $t("page.labs.access.unitMember")
}

function openMemberModal() {
  formError.value = false
  memberForm.userId = null
  memberForm.membershipRole = "member"
  memberModalVisible.value = true
}

function saveMember() {
  const unit = selectedUnit.value
  const { userId, membershipRole } = memberForm
  if (unit && userId)
    return applyChange(() => putOrganizationalUnitMember(unit.id, { userId, membershipRole }), $t("page.labs.access.unitMemberError"))
}

function updateMemberRole(member: OrganizationalUnitMember, membershipRole: OrganizationalUnitMembershipRole) {
  const unit = selectedUnit.value
  if (unit)
    return applyChange(() => putOrganizationalUnitMember(unit.id, { userId: member.id, membershipRole }), $t("page.labs.access.unitMemberError"))
}

function removeMember(member: OrganizationalUnitMember) {
  const unit = selectedUnit.value
  if (unit)
    return applyChange(() => deleteOrganizationalUnitMember(unit.id, member.id), $t("page.labs.access.unitMemberError"))
}

watch(() => labInfo.value?.id, load, { immediate: true })
</script>

<style scoped>
.empty-teams-icon { width: 24px; height: 24px; color: #627790; }
.empty-teams-title { margin: 0; font-weight: 500; color: #40536b; }
.organization-state { display: grid; justify-items: center; align-content: center; gap: 12px; min-height: 160px; border: 1px solid #e5e7eb; border-radius: 8px; padding: 20px; }
.organization-workspace {
  --unit-rule: #e1e8f1;
  display: grid;
  grid-template-columns: clamp(248px, 27vw, 332px) minmax(0, 1fr);
  border: 1px solid var(--unit-rule);
  border-radius: 12px;
  min-height: 468px;
}
.organization-tree-pane { min-width: 0; padding: 14px; border-right: 1px solid var(--unit-rule); border-radius: 12px 0 0 12px; background: #f8fafd; }
.organization-detail-pane { min-width: 0; padding: 18px 22px; container-type: inline-size; overflow-wrap: anywhere; }
.pane-header, .detail-header, .member-toolbar, .unit-members li { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.header-actions, .member-identity, .member-actions, .unit-meta, .unit-actions, .unit-path { display: flex; align-items: center; gap: 8px; }
.header-actions, .member-actions { flex: none; }
.pane-header h3, .detail-header h3, .member-toolbar h4 { margin: 0; }
.detail-header h3:focus-visible { outline: 2px solid #236cc5; outline-offset: 2px; }
.pane-header span, .member-toolbar span { margin-inline-start: 6px; white-space: nowrap; }
.tree-toggle { display: none; }
#unit-directory { margin-top: 10px; }
#unit-directory :deep(.n-tree) { margin-top: 12px; max-height: max(300px, 54dvh); overflow: auto; }
#unit-directory :deep(.n-tree-node-indent) { align-self: stretch; --n-line-color: #d7e1f0; }
#unit-directory :deep(.n-tree-node) { min-height: 36px; align-items: center; border-radius: 6px; }
#unit-directory :deep(.n-tree-node-content) { min-width: 0; padding-block: 6px; overflow-wrap: anywhere; }
#unit-directory :deep(.n-tree-node--selected) { color: #125aba; font-weight: 600; }
#unit-directory :deep(.n-tree-node-indent:nth-of-type(n+8):not(.n-tree-node-indent--is-leaf)) { display: none; }
.unit-path { flex-wrap: wrap; gap: 2px; margin-bottom: 4px; }
.unit-path button { text-align: start; min-height: 28px; }
.unit-path button:hover { color: #165bb7; text-decoration: underline; }
.unit-path svg { width: 14px; height: 14px; }
.unit-meta { flex-wrap: wrap; margin-top: 4px; }
.unit-meta :deep(.n-tag) { height: auto; padding-block: 3px; white-space: normal; }
.unit-description { margin: 10px 0 0; white-space: pre-line; }
.unit-actions { flex-wrap: wrap; gap: 4px 8px; margin: 16px 0 24px; }
.unit-actions a, .unit-actions button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 36px;
  gap: 6px;
  padding: 6px 12px;
  color: #1759b1;
  background: #edf4ff;
  border-radius: 7px;
  font-weight: 500;
  text-decoration: none;
}
.unit-actions svg { width: 17px; height: 17px; }
.unit-actions a:hover, .unit-actions button:hover { background: #dfeeff; }
.member-toolbar { padding: 18px 0 8px; border-top: 1px solid var(--unit-rule); }
.unit-members { padding: 0; margin: 0; list-style: none; }
.unit-members li { flex-wrap: wrap; padding: 12px 0; }
.unit-members li + li { border-top: 1px solid var(--unit-rule); }
.member-initial { display: grid; flex: none; width: 36px; height: 36px; place-items: center; color: #205eaa; background: #eaf2ff; border-radius: 50%; font-weight: 600; }
.member-identity { flex: 1 1 148px; min-width: 0; gap: 10px; }
.member-actions .n-select { width: 132px; }
.member-actions .n-button { color: #526683; }
.member-actions .n-button:hover { color: #ae2727; }
.empty-members { margin: 8px 0; }
.unit-types { display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 3fr); gap: 14px; }
@container (max-width: 460px) {
  .member-actions .n-select { width: 116px; }
  .member-actions { gap: 2px; }
  .member-initial { display: none; }
}
@container (max-width: 326px) {
  .member-actions { width: 100%; justify-content: space-between; }
  .member-actions .n-select { flex: 1; }
}
@media (max-width: 760px) {
  .organization-workspace { grid-template-columns: minmax(0, 1fr); min-height: auto; }
  .organization-tree-pane { padding: 10px 12px; border-right: none; border-bottom: 1px solid var(--unit-rule); border-radius: 12px 12px 0 0; }
  .organization-detail-pane { padding: 12px; }
  .tree-toggle { display: inline-flex; min-height: 44px; }
  .tree-closed #unit-directory { display: none; }
  #unit-directory :deep(.n-tree) { max-height: 40dvh; }
  #unit-directory :deep(.n-tree-node), .unit-actions a, .unit-actions button, .unit-path button { min-height: 44px; }
  .header-actions { gap: 0; }
  .pane-header, .member-toolbar { flex-wrap: wrap; }
  .header-actions :deep(.n-button--circle-type), .member-actions :deep(.n-button) { width: 44px; height: 44px; }
  .unit-actions { margin: 12px 0 16px; }
}
@media (max-width: 539px) {
  .unit-types { grid-template-columns: 1fr; gap: 0; }
}
</style>
