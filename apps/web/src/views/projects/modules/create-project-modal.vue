<template>
  <div>
    <n-button
      :ghost="props.buttonType === 'ghost'"
      :text="props.buttonType === 'text'"
      v-bind="props.buttonProps"
      @click.stop="showModal"
    >
      <template v-if="props.showIcon" #icon>
        <add-circle-outline />
      </template>
      {{ triggerText }}
    </n-button>
    <n-modal
      :show="isShown"
      preset="card"
      class="project-create"
      content-class="project-create__content"
      :aria-label="$t('page.project.createProjectModal.title')"
      :mask-closable="false"
      :closable="!loadingState.submit"
      :close-on-esc="!loadingState.submit"
      @update:show="setModalStatus"
    >
      <template #header>
        <div class="project-create__header">
          <span class="project-create__icon" aria-hidden="true"><folder-plus /></span>
          <div>
            <h2>{{ $t("page.project.createProjectModal.title") }}</h2>
            <p v-if="instanceStore.isSingleLab && instanceStore.lab?.name">
              {{ $t('page.singleLabWorkspace.saveLocation', { name: instanceStore.lab.name }) }}
            </p>
          </div>
        </div>
      </template>
      <n-form ref="formRef" :model="model" :rules="rules" label-placement="top" @submit.prevent="handleConfirm">
        <n-form-item v-if="!instanceStore.isSingleLab" :label="$t('page.project.createProjectModal.labLabel')" path="labId">
          <n-select
            v-model:value="model.labId"
            :options="options"
            :loading="loadingState.labs"
            required
            remote
            clearable
            placement="bottom-start"
            :disabled="!props.showSelect"
            @update-show="fetchLabs"
          >
            <template v-if="labList.length > 0 && !instanceStore.isSingleLab" #action>
              <create-lab-modal
                show-icon
                :button-props="{ size: 'small' }"
                @modal:new-lab="handleAddLab"
              />
            </template>
          </n-select>
        </n-form-item>
        <n-form-item :label="$t('page.project.createProjectModal.displayNameLabel')" :label-props="{ for: nameInputId }" path="displayName">
          <n-input
            v-model:value="model.displayName"
            :input-props="{ 'id': nameInputId, 'aria-required': 'true' }"
            :maxlength="30"
            show-count
            :placeholder="$t('page.project.createProjectModal.displayNamePlaceholder')"
            @update:value="handleUpdateDisplayName"
          />
        </n-form-item>
        <n-form-item ref="uidItem" :label="$t('page.project.createProjectModal.projectIdLabel')" :label-props="{ for: uidInputId }" path="uid">
          <div class="project-create__field">
            <div class="project-create__id-row">
              <n-input
                v-model:value="model.uid"
                :input-props="{ 'id': uidInputId, 'aria-describedby': uidHintId, 'aria-required': 'true', 'autocapitalize': 'none', 'spellcheck': false }"
                :maxlength="40"
                placeholder="project_id"
                @update:value="handleUpdateName"
                @keydown.enter.prevent="handleValidateUid"
              />
              <n-button :disabled="!model.uid || !selectedLabUid" :loading="checkLoading" @click="handleValidateUid">
                {{ $t("common.idInput.check") }}
              </n-button>
            </div>
            <p :id="uidHintId" class="project-create__hint">
              {{ $t("page.project.createProjectModal.idHint") }}
            </p>
            <code v-if="projectLink" class="project-create__link">{{ projectLink }}</code>
          </div>
        </n-form-item>
        <n-form-item :label="$t('common.description')" path="description">
          <n-input
            v-model:value="model.description"
            :maxlength="128"
            show-count
            :placeholder="$t('page.project.createProjectModal.descriptionPlaceholder')"
          />
        </n-form-item>

        <unit-field v-model:value="model.responsibleUnitId" :lab-id="model.labId" />
        <n-form-item v-if="instanceStore.isSingleLab" :label="$t('sharing.audience')">
          <n-radio-group v-model:value="model.readAudience" class="project-create__choices">
            <n-radio value="members">
              {{ $t('sharing.members') }}
            </n-radio>
            <n-radio value="organization">
              {{ $t('sharing.organization') }}
            </n-radio>
          </n-radio-group>
        </n-form-item>
        <n-form-item v-else :label="$t('page.project.settingsPage.visibilityLabel')" path="type" required :show-feedback="false">
          <div class="project-create__field">
            <n-radio-group v-model:value="model.type" class="project-create__choices">
              <n-radio
                v-for="item in labTypeList"
                :key="item.value"
                :value="item.value"
                size="small"
                class="capitalize"
                :disabled="Boolean(model.parentProjectId)"
              >
                {{ item.label }}
              </n-radio>
            </n-radio-group>
            <div v-if="model.parentProjectId" class="mt-2 text-sm text-gray-500">
              {{ $t("page.project.createProjectModal.subprojectVisibilityHint") }}
            </div>
          </div>
        </n-form-item>

        <details class="project-create__options" :open="isParentProjectFixed">
          <summary>
            <chevron-right aria-hidden="true" />
            {{ $t("page.project.createProjectModal.advanced") }}
          </summary>
          <div class="project-create__options-body">
            <n-form-item :label="$t('page.project.createProjectModal.parentProjectLabel')" path="parentProjectId">
              <div class="w-full">
                <n-select
                  v-model:value="model.parentProjectId"
                  :options="parentProjectOptions"
                  :loading="loadingState.parentProjects"
                  clearable
                  filterable
                  :disabled="!selectedLabUid || isParentProjectFixed"
                  :placeholder="$t('page.project.createProjectModal.parentProjectPlaceholder')"
                />
                <div class="mt-2 text-sm text-gray-500">
                  {{ isParentProjectFixed ? $t("page.project.createProjectModal.parentProjectFixedHint") : $t("page.labs.access.subprojectHint") }}
                </div>
              </div>
            </n-form-item>
            <n-form-item v-if="model.parentProjectId" :label="$t('page.project.createProjectModal.accessSetupLabel')" label-placement="top" :show-feedback="false">
              <div class="w-full">
                <n-checkbox v-model:checked="model.copyMembers">
                  {{ $t("page.project.createProjectModal.copyMembersOption") }}
                </n-checkbox>
                <div class="mt-2 text-sm text-gray-500">
                  {{ $t("page.project.createProjectModal.copyMembersHint") }}
                </div>
              </div>
            </n-form-item>
            <n-checkbox v-model:checked="openScenarioWorkbench">
              {{ $t("page.scenarioKits.openAfterCreate") }}
            </n-checkbox>
            <n-form-item v-if="openScenarioWorkbench && model.labId" :label="$t('page.scenarioKits.title')">
              <n-select v-model:value="chosenKitId" data-testid="create-project-scenario-kit" :aria-label="$t('page.scenarioKits.title')" :options="kitOptions" :loading="loadingKits" clearable :placeholder="$t('page.scenarioKits.chooseLater')" />
            </n-form-item>
            <n-alert v-if="openScenarioWorkbench && kitLoadFailed" type="warning" class="mb-3">
              {{ $t("page.scenarioKits.directoryUnavailable") }}
            </n-alert>
          </div>
        </details>
      </n-form>
      <template #action>
        <div class="project-create__actions">
          <n-button :disabled="loadingState.submit" @click="handleCancel">
            {{ $t("common.cancel") }}
          </n-button>
          <n-button type="primary" :disabled="loadingKeys.length !== 0" :loading="loadingState.submit" @click="handleConfirm">
            {{ $t("page.project.createProjectModal.submit") }}
          </n-button>
        </div>
      </template>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import type { FormItemInst } from "naive-ui"
import type { SelectOption } from "naive-ui/es/select"
import { createDisplayNameValidator, useBoolean, useFormRules, useLoading, useNaiveForm, useShowModal } from "@/composables"
import { createUidValidator } from "@/composables/useForm"
import { useUnitWorkspace } from "@/composables/useUnitWorkspace"
import { projectBrowserPath } from "@/router/organization-routing"
import { checkProjectUid, fetchProjectList, postNewProject } from "@/service/api/projects"
import { fetchKitDirectory, type ScenarioKit } from "@/service/api/scenario-kits"
import { fetchUserLabs } from "@/service/api/users"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"
import { convertDisplayname } from "@/utils/convertDisplayname"
import CreateLabModal from "@/views/labs/modules/lab/create-lab-modal.vue"
import { useClosableMessage } from "@airalogy/composables"
import { $t } from "@airalogy/shared/locales"
import AddCircleOutline from "~icons/ion/add-circle-outline"
import ChevronRight from "~icons/tabler/chevron-right"
import FolderPlus from "~icons/tabler/folder-plus"
import { isAxiosError } from "axios"
import { type ButtonProps, NButton } from "naive-ui/es/button"
import { useId } from "vue"
import { useI18n } from "vue-i18n"
import UnitField from "./unit-field.vue"

const props = withDefaults(defineProps<IProps>(), {
  buttonType: "ghost",
  showIcon: true,
  trigger: "",
  buttonProps: () => ({}),
  showSelect: true,
  labInfo: null,
  parentProject: null,
  afterCreateRoute: "project-overview",
})
const emits = defineEmits<IEmits>()
const openScenarioWorkbench = ref(false)
const { locale } = useI18n()
const enabledKits = ref<ScenarioKit[]>([])
const chosenKitId = ref<string | null>(null)
const loadingKits = ref(false)
const kitLoadFailed = ref(false)
const kitOptions = computed(() => enabledKits.value.map(kit => ({
  value: kit.id,
  label: `${kit.name[locale.value] || kit.name["en-US"]} · v${kit.version}`,
})))
const scenarioRouter = useRouter()

const { isShown, showModal, hideModal, setModalStatus } = useShowModal()
const triggerText = computed(() => props.trigger || $t("common.newProject"))

interface IProps {
  buttonType?: "text" | "ghost"
  showIcon?: boolean
  buttonProps?: ButtonProps & { class?: string }
  trigger?: string
  showSelect?: boolean
  labInfo?: Api.Lab.LabInfo | null
  parentProject?: Api.Project.MyProjectInfo | null
  afterCreateRoute?: "project-overview" | "project-protocols"
}

interface FormModel {
  uid: string | null
  displayName: string | null
  description: string | null
  labId: string | null
  responsibleUnitId: number | null
  parentProjectId: string | null
  readAudience: "members" | "organization"
  type: 1 | 2
  copyMembers: boolean
}

interface IEmits {
  (e: "modal:new-project", val: Api.Project.MyProjectInfo): void
  (e: "modal:close"): void
  (e: "modal:open"): void
}

const { defaultRequiredRule } = useFormRules()
const { formRef, validate } = useNaiveForm()
const message = useClosableMessage()
const instanceStore = useInstanceStore()

const { loadingState, loadingKeys, startTargetLoading, endTargetLoading } = useLoading(false, ["labs", "submit", "parentProjects"])
const labList = ref<Api.Lab.LabInfo[]>([])
const parentProjectList = ref<Api.Project.MyProjectInfo[]>([])

const scope = useUnitWorkspace()
const model = ref<FormModel>({
  responsibleUnitId: null,
  uid: null,
  description: null,
  displayName: null,
  labId: props.labInfo?.id ?? null,
  parentProjectId: props.parentProject?.id ?? null,
  readAudience: "members",
  type: 1,
  copyMembers: true,
})

watch(() => isShown.value && openScenarioWorkbench.value && model.value.labId, async (labId, _, onCleanup) => {
  let current = true
  onCleanup(() => {
    current = false
  })
  chosenKitId.value = null
  enabledKits.value = []
  loadingKits.value = Boolean(labId)
  kitLoadFailed.value = false
  if (!labId)
    return
  try {
    const directory = await fetchKitDirectory(labId)
    if (current)
      enabledKits.value = directory.kits.filter(kit => kit.installation?.enabled && kit.installation.version === kit.version && !kit.unavailable_reasons.length)
  }
  catch {
    if (current)
      kitLoadFailed.value = true
  }
  finally {
    if (current)
      loadingKits.value = false
  }
})

const selectedLabUid = computed(() => {
  const selectedLab = labList.value.find(lab => lab.id === model.value.labId)
  return selectedLab?.uid || props.labInfo?.uid || ""
})

const isParentProjectFixed = computed(() => Boolean(props.parentProject?.id))
const parentProjectOptions = computed((): SelectOption[] => {
  return parentProjectList.value.map(project => ({
    label: `${project.parent_project_name ? `${project.parent_project_name} / ` : ""}${project.name} (${project.uid})`,
    value: project.id,
  }))
})
const selectedParentProject = computed(() => {
  return parentProjectList.value.find(project => project.id === model.value.parentProjectId) || props.parentProject || null
})

const {
  loading: checkLoading,
  startLoading: startCheckLoading,
  endLoading: endCheckLoading,
} = useLoading()

const rules: Partial<Record<keyof FormModel, App.Global.FormRule[]>> = {
  displayName: createDisplayNameValidator($t("page.project.createProjectModal.displayNameLabel")),
  uid: createUidValidator({
    fieldName: () => $t("page.project.createProjectModal.projectIdLabel"),
    duplicateCheckArgs: () => ({ labUid: selectedLabUid.value }),
    checkDuplicate: async (payload: { labUid: string, uid: string }) => {
      if (!payload.labUid)
        return {}
      try {
        return await checkProjectUid(payload)
      }
      catch (error) {
        if (isAxiosError(error) && error.response?.data?.detail === "Project UID already exists in this lab")
          return { data: { valid: false, message: $t("page.project.createProjectModal.projectIdTaken") } }
        throw error
      }
    },
  }),
  labId: [defaultRequiredRule],
}

const labTypeList = computed(() => [
  { label: $t("page.project.settingsPage.visibility.privateLabel"), value: 1 },
  { label: $t("page.project.settingsPage.visibility.publicLabel"), value: 2 },
])

const options = computed((): SelectOption[] => {
  const list = labList.value

  if (list.length > 0) {
    return list.map((it) => {
      const { name, uid, id } = it

      return {
        label: `${name}  (${uid})`,
        value: id,
        disabled: false,
      }
    })
  }
  else if (props.labInfo) {
    const { name, uid, id } = props.labInfo

    return [
      {
        label: `${name}  (${uid})`,
        value: id,
        disabled: false,
      },
    ]
  }

  if (instanceStore.isSingleLab) {
    return [{
      label: $t("page.project.createProjectModal.labEmptyLabel"),
      value: -1,
      disabled: true,
    }]
  }

  return [
    {
      label: $t("page.project.createProjectModal.labEmptyLabel"),
      value: -1,
      disabled: true,
      render: ({ node, option, selected }) => {
        return h("div", { class: "p-4 flex items-center justify-between text-3.5 text-gray" }, [
          h("span", null, { default: () => option.label }),
          h(CreateLabModal, {
            "showIcon": false,
            "trigger": $t("page.project.createProjectModal.labEmptyAction"),
            "buttonProps": { size: "small" },
            "onModal:new-lab": handleAddLab,
          }),
        ])
      },
    },
  ]
})

watch(
  () => props.labInfo?.id,
  (id) => {
    if (id) {
      model.value.labId = id
    }
  },
  { immediate: true },
)

watch(
  () => props.parentProject,
  (project) => {
    if (!project) {
      return
    }
    model.value.parentProjectId = project.id
    model.value.labId = project.lab_id
    model.value.type = project.type
    parentProjectList.value = [project]
  },
  { immediate: true },
)

watch(
  () => selectedParentProject.value,
  (project) => {
    if (project) {
      model.value.type = project.type
    }
  },
  { immediate: true },
)

const uidItem = ref<FormItemInst | null>(null)
const nameInputId = useId()
const uidInputId = useId()
const uidHintId = useId()
const projectLink = computed(() => model.value.uid && selectedLabUid.value
  ? `${projectBrowserPath(selectedLabUid.value, model.value.uid)}/overview`
  : "")

function handleAddLab(info: Api.Lab.LabInfo) {
  const { id, name } = info
  model.value.labId = id
  message.success($t("page.project.createProjectModal.labCreateSuccess", { name }))
  labList.value.push(info)
}

function handleCancel() {
  hideModal()
}

async function loadParentProjects() {
  if (!model.value.labId) {
    parentProjectList.value = props.parentProject ? [props.parentProject] : []
    return
  }
  if (props.parentProject) {
    parentProjectList.value = [props.parentProject]
    return
  }

  startTargetLoading("parentProjects")
  try {
    const data = await fetchProjectList({
      labId: model.value.labId,
      rootOnly: false,
      page: 1,
      pageSize: 999,
    })
    parentProjectList.value = (data?.projects || []).filter(project => (project.depth ?? 0) < 2 && !project.organization_reader && project.can_have_subprojects !== false)
  }
  catch (e) {
    message.error((e as Error).message)
  }
  finally {
    endTargetLoading("parentProjects")
  }
}

const { bool: syncUid, setTrue: startSyncUid, setFalse: endSyncUid } = useBoolean(true)

async function handleConfirm() {
  if (loadingState.value.submit)
    return
  startTargetLoading("submit")
  try {
    if (syncUid.value)
      await handleUpdateDisplayName(model.value.displayName || "")
    try {
      await validate()
    }
    catch {
      return
    }

    const { uid: rawUid, displayName, labId, description, parentProjectId, copyMembers, type } = model.value
    if (!labId) {
      message.error($t("page.project.createProjectModal.labRequired"))
      return
    }
    if (!rawUid) {
      message.error($t("page.project.createProjectModal.projectIdRequired"))
      return
    }
    if (!displayName) {
      message.error($t("page.project.createProjectModal.displayNameRequired"))
      return
    }

    const { data } = await postNewProject({
      labId,
      parentProjectId: parentProjectId || undefined,
      responsibleUnitId: model.value.responsibleUnitId || undefined,
      organizationReadable: instanceStore.isSingleLab && model.value.readAudience === "organization",
      copyMembers: parentProjectId ? copyMembers : undefined,
      uid: rawUid,
      displayName,
      description: description || undefined,
      type,
    })
    if (!data) {
      return
    }
    const opensWorkbench = openScenarioWorkbench.value
    const chosen = enabledKits.value.find(kit => kit.id === chosenKitId.value)
    emits("modal:new-project", data)
    message.success($t("page.project.createProjectModal.createSuccess", { name: displayName }))
    hideModal()
    await scenarioRouter.push({
      name: opensWorkbench ? "project-scenarios" : props.afterCreateRoute,
      params: { labUid: data.lab_uid || selectedLabUid.value, projectUid: data.uid || rawUid },
      query: opensWorkbench && chosen ? { setupKit: chosen.id, kitVersion: chosen.version } : {},
    })
  }
  catch (e) {
    message.error((e as Error).message)
  }
  finally {
    endTargetLoading("submit")
  }
}

let nameGeneration = 0
async function handleUpdateDisplayName(displayName: string) {
  const generation = ++nameGeneration
  if (!syncUid.value) {
    return
  }

  const uid = await convertDisplayname(displayName)

  if (generation !== nameGeneration || !syncUid.value)
    return
  const normalized = uid.toLowerCase().replace(/[^a-z0-9_]+/g, "_").replace(/_+/g, "_").replace(/^_+|_+$/g, "")
  model.value.uid = displayName.trim() ? (/^[a-z]/.test(normalized) && normalized.length >= 3 ? normalized : `project_${normalized || "new"}`).slice(0, 40).replace(/_+$/, "") : ""
}

const authStore = useAuthStore()
async function fetchLabs(show: boolean) {
  if (!show) {
    return
  }

  try {
    const data = await fetchUserLabs(authStore.userInfo.id)
    if (data) {
      labList.value = data.labs
      if (instanceStore.isSingleLab && !props.labInfo) {
        const configuredLab = data.labs.find(lab => lab.uid === instanceStore.lab?.uid)
        model.value.labId = configuredLab?.id ?? null
      }
    }
  }
  catch (e) {
    message.error((e as Error).message)
  }
}

watch(
  () => isShown.value,
  async (shown) => {
    if (shown) {
      model.value.responsibleUnitId = scope.selected && scope.directory.get(scope.selected)?.assignable ? scope.selected : null
      model.value.readAudience = "members"
      emits("modal:open")
      if (instanceStore.isSingleLab) {
        await fetchLabs(true)
      }
      await loadParentProjects()
    }
    else {
      openScenarioWorkbench.value = false
      emits("modal:close")
    }
  },
)

watch(
  () => model.value.labId,
  async (labId, prevLabId) => {
    if (!labId || !isShown.value) {
      return
    }
    if (!isParentProjectFixed.value && prevLabId && prevLabId !== labId) {
      model.value.parentProjectId = null
    }
    await loadParentProjects()
  },
)

async function handleValidateUid() {
  const { uid } = model.value
  const labUid = selectedLabUid.value
  if (!uid || !labUid || checkLoading.value || !uidItem.value)
    return

  startCheckLoading()
  try {
    await uidItem.value.validate()
    if (uid === model.value.uid && labUid === selectedLabUid.value)
      message.success($t("page.project.createProjectModal.projectIdAvailable"))
  }
  catch {
    // The field displays its format or availability error inline.
  }
  finally {
    endCheckLoading()
  }
}

function handleUpdateName(val: string) {
  if (val) {
    endSyncUid()
  }
  else {
    startSyncUid()
  }
}
</script>

<style>
.project-create.n-card {
  --n-padding-left: clamp(16px, 4vw, 28px);
  --n-padding-bottom: 18px;
  width: min(570px, calc(100% - 24px));
  max-height: calc(100dvh - 32px);
  border-radius: 14px;
  overflow: hidden;
}
.project-create .n-card-header {
  flex: none;
  align-items: flex-start;
  padding-block: 20px 16px;
  border-bottom: 1px solid var(--n-border-color);
}
.project-create__header { display: flex; align-items: center; gap: 12px; }
.project-create__header h2 { margin: 0; font-size: 20px; line-height: 1.4; font-weight: 600; }
.project-create__header p, .project-create__hint {
  margin: 0; font-size: 13px; line-height: 1.5; color: var(--aira-text-secondary, #59677a);
}
.project-create__header p { margin-top: 2px; font-weight: 400; }
.project-create__icon {
  display: grid; place-items: center; flex: none; width: 40px; height: 40px;
  border-radius: 10px; background: var(--aira-surface-subtle, #edf4ff); color: var(--primary-color, #2865ae);
}
.project-create__icon svg { width: 22px; height: 22px; }
.project-create.n-card > .project-create__content {
  min-height: 0; overflow-y: auto; padding-block: 19px;
  overscroll-behavior: contain;
}
.project-create__field { width: 100%; min-width: 0; }
.project-create__id-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 8px; }
.project-create__id-row input, .project-create__link { font-family: var(--n-font-family-mono, ui-monospace, monospace); }
.project-create__hint { margin-top: 6px; }
.project-create__link { display: block; overflow-wrap: anywhere; margin-top: 4px; font-size: 12px; color: var(--aira-text-secondary, #59677a); }
.project-create__choices { display: flex; flex-wrap: wrap; gap: 8px 24px; }
.project-create__options { margin-top: 6px; border: 1px solid var(--n-border-color); border-radius: 8px; }
.project-create__options summary { display: flex; align-items: center; gap: 8px; padding: 11px 13px; cursor: pointer; font-weight: 500; list-style: none; }
.project-create__options summary::-webkit-details-marker { display: none; }
.project-create__options summary:focus-visible { outline: 2px solid var(--primary-color, #2865ae); outline-offset: -2px; border-radius: 7px; }
.project-create__options summary svg { width: 16px; height: 16px; }
.project-create__options[open] summary svg { transform: rotate(90deg); }
.project-create__options-body { display: grid; gap: 8px; padding: 4px 14px 14px; }
.project-create.n-card > .n-card__action { flex: none; padding-block: 12px; border-top: 1px solid var(--n-border-color); }
.project-create__actions { display: flex; justify-content: flex-end; gap: 8px; }
@media (max-width: 600px) {
  .project-create.n-card { max-height: calc(100dvh - 16px); }
  .project-create .n-card-header { padding-block: 14px; }
  .project-create.n-card > .project-create__content { padding-block: 14px; }
  .project-create .n-form-item-feedback-wrapper { min-height: 14px; }
}
</style>
