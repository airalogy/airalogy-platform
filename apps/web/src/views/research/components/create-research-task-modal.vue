<template>
  <n-button type="primary" :disabled="contextLoading" @click="openModal">
    <template #icon>
      <n-icon><icon-tabler-plus /></n-icon>
    </template>
    {{ $t("page.research.createTask") }}
  </n-button>

  <n-modal
    v-model:show="visible"
    style="--aira-dialog-width: 48rem"
    preset="card"
    class="aira-dialog research-task-modal"
    :title="$t('page.research.createTitle')"
    :mask-closable="false"
    :closable="!submitting && !airaDrafting"
    :close-on-esc="!submitting && !airaDrafting"
    @after-enter="focusDraft"
    @after-leave="resetPreview"
  >
    <n-alert v-if="!instanceStore.aiEnabled" type="info" class="mb-5">
      {{ $t("page.research.aiOffHint") }}
    </n-alert>

    <operation-feedback v-if="saveError" class="mb-4" :uncertain="confirmFailed" data-testid="research-task-save-error" />
    <template v-if="!preview">
      <n-form
        class="task-fields"
        label-placement="top"
        :disabled="submitting || airaDrafting"
        @pointerdown.capture="keepDraftFocus"
        @keydown.capture="keepDraftFocus"
      >
        <div class="grid grid-cols-1 gap-x-4" :class="{ 'md:grid-cols-2': instanceStore.aiEnabled }">
          <n-form-item :label="$t('page.research.project')" required>
            <n-select
              v-model:value="form.project_id"
              :options="projectOptions"
              :loading="projectsLoading"
              :disabled="Boolean(props.project) || airaDrafting || submitting"
              filterable
              @update:value="handleProjectChange"
            />
          </n-form-item>
          <n-form-item v-if="instanceStore.aiEnabled" :label="$t('page.research.autonomy')" required>
            <n-select v-model:value="form.autonomy_level" :options="autonomyOptions" />
          </n-form-item>
        </div>

        <section
          v-if="instanceStore.aiEnabled"
          class="aira-task-brief mb-5"
          data-testid="research-task-aira"
        >
          <div class="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <h3 class="aira-type-card-title mb-0 mt-1">
                {{ $t("page.research.airaTaskBrief") }}
              </h3>
              <p class="aira-type-meta aira-text-secondary mb-0 mt-1">
                {{ $t("page.research.airaTaskBriefHint") }}
              </p>
            </div>
            <n-tag type="info" round>
              {{ $t("page.research.editableDraft") }}
            </n-tag>
          </div>
          <n-input
            ref="questionInput"
            v-model:value="airaQuestion"
            class="mt-4"
            data-testid="research-task-aira-question"
            type="textarea"
            :autosize="{ minRows: 3, maxRows: 8 }"
            :placeholder="$t('page.research.airaQuestionPlaceholder')"
          />
          <n-input
            v-model:value="airaConstraints"
            class="mt-3"
            data-testid="research-task-aira-constraints"
            type="textarea"
            :autosize="{ minRows: 2, maxRows: 5 }"
            :placeholder="$t('page.research.airaConstraintsPlaceholder')"
          />
          <div class="mt-3 flex justify-end">
            <aira-action-button
              :disabled="!form.project_id || !airaQuestion.trim()"
              :loading="airaDrafting"
              data-testid="research-task-aira-generate"
              @click="handleAiraDraft"
            >
              {{ airaDrafting ? $t("page.research.airaDrafting") : $t("page.research.generateTaskBrief") }}
            </aira-action-button>
          </div>
          <n-alert v-if="draftError" type="warning" class="mt-3" role="alert" data-testid="research-task-aira-error">
            {{ $t(`page.research.${draftError}`) }}
          </n-alert>
          <n-alert
            v-if="airaGuidance"
            type="info"
            class="mt-4"
            data-testid="research-task-aira-guidance"
            aria-live="polite"
          >
            <div class="aira-type-label">
              {{ $t("page.research.airaDraftReadyWithModel", { model: airaGuidance.model }) }}
            </div>
            <p class="aira-type-body mb-0 mt-2 whitespace-pre-wrap">
              {{ airaGuidance.rationale }}
            </p>
            <div v-if="airaGuidance.assumptions.length" class="mt-3">
              <div class="aira-type-label">
                {{ $t("page.research.assumptionsToVerify") }}
              </div>
              <ul class="aira-type-meta mb-0 mt-1 list-disc pl-5">
                <li v-for="item in airaGuidance.assumptions" :key="item">
                  {{ item }}
                </li>
              </ul>
            </div>
            <div v-if="airaGuidance.warnings.length" class="mt-3">
              <div class="aira-type-label">
                {{ $t("page.research.draftWarnings") }}
              </div>
              <ul class="aira-type-meta mb-0 mt-1 list-disc pl-5">
                <li v-for="item in airaGuidance.warnings" :key="item">
                  {{ item }}
                </li>
              </ul>
            </div>
          </n-alert>
        </section>

        <n-form-item :label="$t('page.research.taskName')" required>
          <n-input
            ref="titleInput"
            v-model:value="form.title"
            data-testid="research-task-title"
            :placeholder="$t('page.research.taskNamePlaceholder')"
          />
        </n-form-item>
        <n-form-item :label="$t('page.research.goal')" required>
          <n-input
            v-model:value="form.goal"
            data-testid="research-task-goal"
            type="textarea"
            :autosize="{ minRows: 3, maxRows: 8 }"
            :placeholder="$t('page.research.goalPlaceholder')"
          />
        </n-form-item>
        <n-form-item :label="$t('page.research.successCriteria')" required>
          <n-input
            v-model:value="criteriaText"
            data-testid="research-task-success-criteria"
            type="textarea"
            :autosize="{ minRows: 3, maxRows: 7 }"
            :placeholder="$t('page.research.criteriaPlaceholder')"
          />
        </n-form-item>
        <details class="research-task-options mb-3" :open="Boolean(stopText.trim() || deadlineAt || form.budget_limit)" data-testid="research-task-limits">
          <summary class="aira-type-label cursor-pointer py-3">
            {{ $t("page.research.optionalLimits") }}
          </summary>
          <p class="aira-type-meta mb-4">
            {{ $t("page.research.optionalLimitsHint") }}
          </p>
          <n-form-item :label="$t('page.research.stopConditions')">
            <n-input
              v-model:value="stopText"
              data-testid="research-task-stop-conditions"
              type="textarea"
              :autosize="{ minRows: 2, maxRows: 6 }"
              :placeholder="$t('page.research.stopPlaceholder')"
            />
          </n-form-item>
          <div class="grid grid-cols-1 gap-x-4 md:grid-cols-2">
            <n-form-item
              :label="$t('page.research.deadline')"
              :validation-status="deadlineInvalid ? 'error' : undefined"
              :feedback="deadlineInvalid ? $t('page.research.deadlineFuture') : undefined"
            >
              <n-date-picker
                v-model:value="deadlineAt"
                type="datetime"
                clearable
                class="w-full"
                :placeholder="$t('page.research.deadlinePlaceholder')"
                :is-date-disabled="isDeadlineDisabled"
              />
            </n-form-item>
            <n-form-item :label="$t('page.research.budgetLimit')">
              <n-input-group>
                <n-input
                  v-model:value="form.budget_limit"
                  data-testid="research-task-budget"
                  inputmode="decimal"
                  :placeholder="$t('page.research.budgetLimitPlaceholder')"
                />
                <n-select
                  v-model:value="form.budget_currency"
                  class="w-28"
                  :options="currencyOptions"
                  filterable
                  tag
                />
              </n-input-group>
            </n-form-item>
          </div>
        </details>
        <details class="research-task-options" :open="Boolean(airaGuidance && hasSelections)" data-testid="research-task-environment">
          <summary class="aira-type-label cursor-pointer py-3">
            {{ $t("page.research.optionalEnvironment") }}
            <span class="aira-type-meta mt-1 block" data-testid="research-task-environment-summary">
              {{ $t("page.research.environmentSelectionSummary", { methods: form.protocol_ids?.length || 0, tools: form.tool_keys?.length || 0, knowledge: form.knowledge_ids?.length || 0, resources: (form.resource_type_ids?.length || 0) + (form.service_offering_ids?.length || 0) + (form.compute_environment_revision_ids?.length || 0) }) }}
            </span>
          </summary>
          <n-form-item :label="$t('page.research.methods')">
            <n-select
              v-model:value="form.protocol_ids"
              data-testid="research-task-protocols"
              :options="protocolOptions"
              :loading="protocolsLoading"
              :disabled="!form.project_id"
              multiple
              filterable
              clearable
              :placeholder="$t('page.research.methodsPlaceholder')"
            />
            <template #feedback>
              {{ $t("page.research.methodsHint") }}
            </template>
          </n-form-item>
          <n-form-item :label="$t('page.research.digitalCapabilities')">
            <n-select
              v-model:value="form.tool_keys"
              :options="toolOptions"
              :loading="capabilitiesLoading"
              :disabled="!form.project_id"
              multiple
              clearable
              :placeholder="$t('page.research.digitalCapabilitiesPlaceholder')"
            />
            <template #feedback>
              {{ $t("page.research.digitalCapabilitiesHint") }}
            </template>
          </n-form-item>
          <n-form-item :label="$t('page.research.resourceRequirements')">
            <n-select
              v-model:value="form.resource_type_ids"
              :options="resourceOptions"
              :loading="capabilitiesLoading"
              :disabled="!form.project_id"
              multiple
              filterable
              clearable
              :placeholder="$t('page.research.resourceRequirementsPlaceholder')"
            />
            <template #feedback>
              {{ $t("page.research.resourceRequirementsHint") }}
            </template>
          </n-form-item>
          <n-form-item :label="$t('page.research.externalServices')">
            <n-select
              v-model:value="form.service_offering_ids"
              :options="serviceOptions"
              :loading="capabilitiesLoading"
              :disabled="!form.project_id"
              multiple
              filterable
              clearable
              :placeholder="$t('page.research.externalServicesPlaceholder')"
            />
            <template #feedback>
              {{ $t("page.research.externalServicesHint") }}
            </template>
          </n-form-item>
          <n-form-item :label="$t('page.research.computeEnvironments')">
            <n-select
              v-model:value="form.compute_environment_revision_ids"
              :options="computeOptions"
              :loading="capabilitiesLoading || computeRevisionsLoading"
              :disabled="!form.project_id"
              multiple
              filterable
              clearable
              :placeholder="$t('page.research.computeEnvironmentsPlaceholder')"
              data-testid="research-task-compute-revisions"
            />
            <template #feedback>
              {{ $t("page.workflowAnalysis.exactEnvironmentHint") }}
            </template>
          </n-form-item>
          <n-alert v-if="computeRevisionError" type="warning" class="mb-3">
            {{ $t('page.workflowAnalysis.computeRevisionError') }}<n-button size="small" :loading="computeRevisionsLoading" @click="loadComputeRevisions(form.project_id)">
              {{ $t('common.retry') }}
            </n-button>
          </n-alert>
          <n-form-item :label="$t('page.research.knowledgeContext')">
            <n-select
              v-model:value="form.knowledge_ids"
              :options="knowledgeOptions"
              :loading="knowledgeLoading"
              :disabled="!form.project_id"
              multiple
              filterable
              clearable
              :placeholder="$t('page.research.knowledgePlaceholder')"
            />
            <template #feedback>
              {{ $t("page.research.knowledgeHint") }}
            </template>
          </n-form-item>
        </details>
      </n-form>
    </template>

    <template v-else>
      <div ref="previewStart" tabindex="-1" class="space-y-4 outline-none" data-testid="research-task-preview">
        <n-alert :type="preview.ai_path_available ? 'success' : 'info'">
          {{
            preview.ai_path_available
              ? $t("page.research.previewAiPath")
              : $t("page.research.previewManualPath")
          }}
        </n-alert>
        <section class="research-preview-card">
          <div class="aira-type-meta">
            {{ $t("page.research.saveDestination") }} · {{ preview.destination.lab.name }} / {{ preview.destination.project.name }}
          </div>
          <h3 class="aira-type-card-title mb-0 mt-2">{{ form.title }}</h3>
          <p class="aira-type-body aira-text-secondary mb-0 mt-2 whitespace-pre-wrap">{{ form.goal }}</p>
          <div class="aira-type-label mt-3">{{ $t("page.research.successCriteria") }}</div>
          <ul class="aira-type-body aira-text-secondary mb-0 mt-1 list-disc pl-5 space-y-1">
            <li v-for="(criterion, i) in lines(criteriaText)" :key="i">{{ criterion }}</li>
          </ul>
          <template v-if="stopText.trim()">
            <div class="aira-type-label mt-3">{{ $t("page.research.stopConditions") }}</div>
            <ul class="aira-type-body aira-text-secondary mb-0 mt-1 list-disc pl-5 space-y-1">
              <li v-for="(condition, i) in lines(stopText)" :key="i">{{ condition }}</li>
            </ul>
          </template>
        </section>
        <section class="research-preview-card">
          <div class="aira-type-eyebrow">
            {{ $t("page.research.operationalLimits") }}
          </div>
          <div class="aira-type-body aira-text-secondary mt-2 space-y-1">
            <div>
              {{ $t("page.research.deadline") }} ·
              {{ preview.operational_limits.deadline_at ? new Date(preview.operational_limits.deadline_at).toLocaleString(appStore.locale) : $t("page.research.noLimit") }}
            </div>
            <div>
              {{ $t("page.research.budgetLimit") }} ·
              <template v-if="preview.operational_limits.budget_limit">
                {{ preview.operational_limits.budget_limit }} {{ preview.operational_limits.budget_currency }}
              </template>
              <template v-else>
                {{ $t("page.research.noLimit") }}
              </template>
            </div>
          </div>
        </section>
        <section v-if="preview.tools.length" class="research-preview-card">
          <div class="aira-type-eyebrow">
            {{ $t("page.research.pinnedDigitalCapabilities") }}
          </div>
          <div class="mt-3 flex flex-wrap gap-2">
            <n-tag v-for="tool in preview.tools" :key="tool.key" round type="info">
              {{ toolLabel(tool.key, tool.name) }} · v{{ tool.version }}
            </n-tag>
          </div>
        </section>
        <section class="research-preview-card">
          <div class="aira-type-eyebrow">{{ $t("page.research.researchEnvironment") }}</div>
          <p class="aira-type-meta mb-3 mt-1">
            {{ $t("page.research.environmentSelectionSummary", { methods: preview.protocols.length, tools: preview.tools.length, knowledge: preview.knowledge.length, resources: preview.resources.length + preview.services.length + preview.compute.length }) }}
          </p>
          <div class="aira-type-label">
            {{ $t("page.research.resolvedExecutors") }}
          </div>
          <div v-if="preview.executor_bindings.length" class="mt-3 space-y-2">
            <div v-for="binding in preview.executor_bindings" :key="binding.capability_key" class="flex flex-wrap items-center justify-between gap-2">
              <span class="aira-type-label break-words" :title="binding.capability_key">{{ bindingLabel(binding.capability_key, preview) }}</span>
              <div class="flex flex-wrap gap-2">
                <n-tag size="small" round>
                  {{ executorBindingLabel(binding) }}
                </n-tag>
                <n-tag size="small" round :type="binding.approval_policy === 'allow_read_only' ? 'success' : 'warning'">
                  {{ executorPolicyLabel(binding.approval_policy) }}
                </n-tag>
              </div>
            </div>
          </div>
          <div class="mt-3 flex flex-wrap items-center justify-between gap-2">
            <span class="aira-type-label">{{ $t("page.research.researchPolicy") }}</span>
            <n-tag size="small" round type="info">
              {{ preview.autonomy_policy.source === "lab_policy" ? $t("page.research.labPolicy") : $t("page.research.platformDefaultPolicy") }}
              · r{{ preview.autonomy_policy.revision }}
            </n-tag>
          </div>
        </section>
        <section v-if="preview.knowledge.length" class="research-preview-card">
          <div class="aira-type-eyebrow">
            {{ $t("page.research.pinnedKnowledge") }}
          </div>
          <div class="mt-3 flex flex-wrap gap-2">
            <n-tag v-for="item in preview.knowledge" :key="item.id" round type="success">
              {{ item.title }} · r{{ item.revision }}
            </n-tag>
          </div>
        </section>
        <section v-if="preview.resources.length" class="research-preview-card">
          <div class="aira-type-eyebrow">
            {{ $t("page.research.resourceRequirements") }}
          </div>
          <div class="mt-3 flex flex-wrap gap-2">
            <n-tag v-for="item in preview.resources" :key="item.key" round type="warning">
              {{ item.name }} · r{{ item.version }}
            </n-tag>
          </div>
        </section>
        <section v-if="preview.services.length" class="research-preview-card">
          <div class="aira-type-eyebrow">
            {{ $t("page.research.externalServices") }}
          </div>
          <div class="mt-3 flex flex-wrap gap-2">
            <n-tag v-for="item in preview.services" :key="item.source_revision_id" round type="info">
              {{ item.metadata.provider.name }} · {{ item.name }} · v{{ item.version }}
            </n-tag>
          </div>
        </section>
        <section v-if="preview.compute.length" class="research-preview-card">
          <div class="aira-type-eyebrow">
            {{ $t("page.research.computeEnvironments") }}
          </div>
          <div class="mt-3 flex flex-wrap gap-2">
            <n-tag v-for="item in preview.compute" :key="item.source_revision_id" round type="warning">
              {{ item.name }} · r{{ item.metadata.environment_revision }} · {{ item.metadata.runtime_version }}
            </n-tag>
          </div>
        </section>
        <section v-if="preview.protocols.length" class="research-preview-card">
          <div class="aira-type-eyebrow">
            {{ $t("page.research.confirmedMethods") }}
          </div>
          <div class="mt-3 flex flex-wrap gap-2">
            <n-tag v-for="protocol in preview.protocols" :key="protocol.id" round>
              {{ protocol.name }} · v{{ protocol.version }}
            </n-tag>
          </div>
        </section>
        <section class="research-preview-card">
          <div class="aira-type-eyebrow">
            {{ $t("page.research.effects") }}
          </div>
          <ul class="aira-type-body aira-text-secondary mb-0 mt-2 list-disc pl-5">
            <li v-for="effect in localizedEffects" :key="effect">
              {{ effect }}
            </li>
          </ul>
        </section>
        <n-alert v-for="warning in localizedWarnings" :key="warning" type="warning">
          {{ warning }}
        </n-alert>
      </div>
    </template>

    <template #footer>
      <div class="flex flex-wrap items-center justify-end gap-2">
        <n-button :disabled="submitting || airaDrafting" @click="preview ? backToEdit() : closeModal()">
          {{ preview ? $t("page.research.backToEdit") : $t("common.cancel") }}
        </n-button>
        <n-button
          v-if="!preview"
          type="primary"
          :disabled="!isValid || airaDrafting"
          :loading="submitting"
          @click="handlePreview"
        >
          {{ $t("page.research.previewTask") }}
        </n-button>
        <n-button v-else type="primary" :loading="submitting" @click="handleCreate">
          {{ $t("page.research.confirmCreate") }}
        </n-button>
      </div>
    </template>
  </n-modal>
</template>

<script setup lang="ts">
import type {
  KnowledgeItem,
} from "@/service/api/knowledge"
import type { ResearchCapabilityDescriptor } from "@/service/api/research-capabilities"
import type { ResearchComputeEnvironment } from "@/service/api/research-compute"
import type {
  AiraResearchTaskDraftResponse,
  ResearchEnvironmentExecutorBinding,
  ResearchTaskDetail,
  ResearchTaskDraft,
  ResearchTaskPreview,
} from "@/service/api/research-tasks"
import type { ProtocolModels } from "@airalogy/shared/types"
import AiraActionButton from "@/components/common/aira-action-button.vue"
import { fetchKnowledgeItems } from "@/service/api/knowledge"
import { fetchProtocols } from "@/service/api/project-protocols"
import { fetchResearchCapabilities } from "@/service/api/research-capabilities"
import {
  createResearchTask,
  draftResearchTaskWithAira,
  fetchTaskComputeEnvironmentRevisions,
  previewResearchTask,
} from "@/service/api/research-tasks"
import { fetchUserProjects } from "@/service/api/users"
import { useAppStore } from "@/store/modules/app"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"
import { resolveResearchComputeSelection } from "@/utils/research-compute-selection"
import { bindingLabel, capabilityLabel, executorPolicyLabel, executorTypeLabel, toolLabel } from "@/views/research/labels"
import { $t } from "@airalogy/shared/locales"
import { isAxiosError } from "axios"

interface ProjectContext {
  id: string | number
  uid: string
  name: string
  lab_uid: string
  lab_id?: string | number
  lab_name?: string
}

const props = defineProps<{ project?: ProjectContext | null, contextLoading?: boolean }>()
const emit = defineEmits<{ created: [task: ResearchTaskDetail] }>()

const appStore = useAppStore()
const authStore = useAuthStore()
const instanceStore = useInstanceStore()
const visible = ref(false)
const projectsLoading = ref(false)
const protocolsLoading = ref(false)
const knowledgeLoading = ref(false)
const capabilitiesLoading = ref(false)
const submitting = ref(false)
const saveError = ref(false)
const confirmFailed = ref(false)
const airaDrafting = ref(false)
const draftError = ref<"airaDraftTimeout" | "airaDraftUnavailable" | "airaDraftForbidden" | null>(null)
const projects = ref<Api.Project.MyProjectInfo[]>([])
const protocols = ref<ProtocolModels.ProjectProtocolInfo[]>([])
const knowledgeItems = ref<KnowledgeItem[]>([])
const toolCapabilities = ref<ResearchCapabilityDescriptor[]>([])
const resourceCapabilities = ref<ResearchCapabilityDescriptor[]>([])
const serviceCapabilities = ref<ResearchCapabilityDescriptor[]>([])
const computeCapabilities = ref<ResearchCapabilityDescriptor[]>([])
const computeRevisions = ref<ResearchComputeEnvironment[]>([])
const computeRevisionsLoading = ref(false)
const computeRevisionError = ref(false)
const preview = ref<ResearchTaskPreview | null>(null)
const previewStart = ref<HTMLElement | null>(null)
const criteriaText = ref("")
const stopText = ref("")
const deadlineAt = ref<number | null>(null)
const airaQuestion = ref("")
const airaConstraints = ref("")
const airaGuidance = ref<Pick<
  AiraResearchTaskDraftResponse,
  "rationale" | "assumptions" | "warnings" | "model"
> | null>(null)
const RESEARCH_CREATOR_PROJECT_ROLES = new Set([1, 20, 30, 35])

function emptyForm(): ResearchTaskDraft {
  return {
    project_id: props.project ? String(props.project.id) : "",
    title: "",
    goal: "",
    success_criteria: [],
    stop_conditions: [],
    autonomy_level: "assisted",
    protocol_ids: [],
    tool_keys: [],
    knowledge_ids: [],
    resource_type_ids: [],
    service_offering_ids: [],
    compute_environment_ids: [],
    compute_environment_revision_ids: [],
    budget_limit: "",
    budget_currency: "USD",
  }
}
const form = reactive<ResearchTaskDraft>(emptyForm())

const hasSelections = computed(() => [
  form.protocol_ids,
  form.tool_keys,
  form.knowledge_ids,
  form.resource_type_ids,
  form.service_offering_ids,
  form.compute_environment_revision_ids,
].some(items => items?.length))
const projectOptions = computed(() => {
  if (props.project) {
    return [{
      label: `${props.project.lab_name || props.project.lab_uid} / ${props.project.name}`,
      value: String(props.project.id),
    }]
  }
  return projects.value.map(project => ({
    label: `${project.lab_name || project.lab_uid} / ${project.name}`,
    value: String(project.id),
  }))
})
const protocolOptions = computed(() => protocols.value.map(protocol => ({
  label: `${protocol.name} · v${protocol.latest_version}`,
  value: String(protocol.id),
})))
const knowledgeOptions = computed(() => knowledgeItems.value.map(item => ({
  label: `${item.scope_type === "lab" ? $t("page.knowledge.scopeLab") : $t("page.knowledge.scopeProject")} · ${item.title} · r${item.revision}`,
  value: item.id,
})))
const toolOptions = computed(() => toolCapabilities.value.map(item => ({
  label: `${capabilityLabel(item.key, item.name)} · v${item.version}`,
  value: String(item.metadata.tool_key || item.source_id),
  disabled: !item.available,
})))
const resourceOptions = computed(() => resourceCapabilities.value.map(item => ({
  label: `${item.name} · r${item.version}`,
  value: item.source_id,
  disabled: !item.available,
})))
const serviceOptions = computed(() => serviceCapabilities.value.map(item => ({
  label: `${String(item.metadata.provider?.name || "")} · ${item.name} · v${item.version}`,
  value: item.source_id,
  disabled: !item.available,
})))
const computeOptions = computed(() => computeRevisions.value.map(item => ({
  label: `${item.name} · r${item.metadata.environment_revision} · ${item.metadata.runtime_version}`,
  value: item.source_revision_id,
  disabled: !item.available || computeRevisions.value.some(other => other.source_id === item.source_id && other.source_revision_id !== item.source_revision_id && form.compute_environment_revision_ids?.includes(other.source_revision_id)),
})))
const autonomyOptions = computed(() => [
  { label: $t("page.research.autonomyAssisted"), value: "assisted" },
  { label: $t("page.research.autonomyBounded"), value: "bounded_autopilot" },
  { label: $t("page.research.autonomyPolicy"), value: "autonomous_within_policy" },
])
const currencyOptions = ["USD", "CNY", "EUR", "GBP", "JPY"].map(value => ({
  label: value,
  value,
}))
const deadlineInvalid = computed(() => Boolean(deadlineAt.value && deadlineAt.value <= Date.now()))
const isValid = computed(() => Boolean(
  form.project_id
  && form.title.trim()
  && form.goal.trim()
  && lines(criteriaText.value).length
  && !deadlineInvalid.value
  && (!form.budget_limit || Number(form.budget_limit) > 0),
))
const localizedEffects = computed(() => preview.value
  ? [
      $t("page.research.effectCreate"),
      $t("page.research.effectPin"),
      preview.value.ai_path_available
        ? $t("page.research.effectAi")
        : $t("page.research.effectManual"),
    ]
  : [])
const localizedWarnings = computed(() => {
  if (!preview.value?.warnings.length)
    return []
  return [
    preview.value.ai_instance_available
      ? $t("page.research.warningNoCapability")
      : $t("page.research.warningManual"),
  ]
})

function executorBindingLabel(binding: ResearchEnvironmentExecutorBinding) {
  if (binding.executor_ref?.type === "task_role")
    return $t("page.research.executorTaskOwner")
  if (binding.executor_ref?.type === "skill_pool")
    return $t("page.research.executorSkillPool")
  return executorTypeLabel(binding.executor_type)
}

function lines(value: string) {
  return value.split("\n").map(item => item.trim()).filter(Boolean)
}

function isDeadlineDisabled(timestamp: number) {
  return timestamp < new Date().setHours(0, 0, 0, 0)
}

function payload(): ResearchTaskDraft {
  return {
    ...form,
    title: form.title.trim(),
    goal: form.goal.trim(),
    success_criteria: lines(criteriaText.value),
    stop_conditions: lines(stopText.value),
    deadline_at: deadlineAt.value ? new Date(deadlineAt.value).toISOString() : undefined,
    budget_limit: form.budget_limit?.trim() || undefined,
    budget_currency: form.budget_limit?.trim() ? form.budget_currency : undefined,
  }
}

async function loadProjects() {
  if (props.project || !authStore.userInfo.id)
    return
  projectsLoading.value = true
  try {
    const result = await fetchUserProjects(authStore.userInfo.id, {
      page: 1,
      pageSize: 100,
      sortedBy: "updated_at",
    })
    projects.value = (result?.projects || []).filter(project =>
      Number(project.user_lab_role) <= 2
      || RESEARCH_CREATOR_PROJECT_ROLES.has(Number(project.user_role)),
    )
    if (projects.value.length === 1) {
      form.project_id = String(projects.value[0].id)
      await Promise.all([
        loadProtocols(form.project_id),
        loadCapabilities(form.project_id),
        loadKnowledge(form.project_id),
      ])
    }
  }
  finally {
    projectsLoading.value = false
  }
}

async function loadCapabilities(projectId: string) {
  toolCapabilities.value = []
  resourceCapabilities.value = []
  serviceCapabilities.value = []
  computeCapabilities.value = []
  computeRevisions.value = []
  computeRevisionsLoading.value = false
  computeRevisionError.value = false
  form.tool_keys = []
  form.resource_type_ids = []
  form.service_offering_ids = []
  form.compute_environment_ids = []
  form.compute_environment_revision_ids = []
  if (!projectId)
    return
  capabilitiesLoading.value = true
  try {
    const catalog = await fetchResearchCapabilities(projectId)
    if (form.project_id !== projectId)
      return
    toolCapabilities.value = catalog.tools
    resourceCapabilities.value = catalog.resources
    serviceCapabilities.value = catalog.services
    computeCapabilities.value = catalog.compute
    if (catalog.compute.length)
      await loadComputeRevisions(projectId)
    const internalSearch = catalog.tools.find(item =>
      item.available && item.source_id === "knowledge.search",
    )
    if (internalSearch)
      form.tool_keys = [internalSearch.source_id]
  }
  finally {
    capabilitiesLoading.value = false
  }
}

async function loadComputeRevisions(projectId: string) {
  if (!projectId)
    return
  computeRevisionsLoading.value = true
  computeRevisionError.value = false
  try {
    const revisions = await fetchTaskComputeEnvironmentRevisions(projectId)
    if (form.project_id === projectId)
      computeRevisions.value = revisions.items
  }
  catch {
    if (form.project_id === projectId)
      computeRevisionError.value = true
  }
  finally {
    if (form.project_id === projectId)
      computeRevisionsLoading.value = false
  }
}

async function loadProtocols(projectId: string) {
  protocols.value = []
  form.protocol_ids = []
  if (!projectId)
    return
  protocolsLoading.value = true
  try {
    const result = await fetchProtocols({ page: 1, pageSize: 100, projectId })
    if (result.error)
      throw result.error
    protocols.value = result.data?.protocols || []
  }
  finally {
    protocolsLoading.value = false
  }
}

async function loadKnowledge(projectId: string) {
  knowledgeItems.value = []
  form.knowledge_ids = []
  if (!projectId)
    return
  const project = props.project && String(props.project.id) === projectId
    ? props.project
    : projects.value.find(item => String(item.id) === projectId)
  if (!project?.lab_id)
    return
  knowledgeLoading.value = true
  try {
    const [projectKnowledge, labKnowledge] = await Promise.all([
      fetchKnowledgeItems({
        scope_type: "project",
        project_id: projectId,
        state: "reviewed",
        page: 1,
        pageSize: 100,
      }),
      fetchKnowledgeItems({
        scope_type: "lab",
        lab_id: String(project.lab_id),
        state: "reviewed",
        page: 1,
        pageSize: 100,
      }),
    ])
    knowledgeItems.value = [...projectKnowledge.items, ...labKnowledge.items]
      .filter(item => item.visibility !== "restricted")
  }
  finally {
    knowledgeLoading.value = false
  }
}

async function handleProjectChange(value: string) {
  resetPreview()
  airaGuidance.value = null
  await Promise.all([loadProtocols(value), loadCapabilities(value), loadKnowledge(value)])
}

async function handleAiraDraft() {
  if (airaDrafting.value || !form.project_id || !airaQuestion.value.trim())
    return
  draftError.value = null
  airaDrafting.value = true
  try {
    const result = await draftResearchTaskWithAira({
      project_id: form.project_id,
      research_question: airaQuestion.value.trim(),
      locale: appStore.locale,
      additional_constraints: airaConstraints.value.trim(),
      autonomy_level: form.autonomy_level,
    })
    let computeRevisionIds: string[]
    try {
      computeRevisionIds = resolveResearchComputeSelection(result.draft.compute_environment_ids ?? [], result.draft.compute_environment_revision_ids ?? [], computeCapabilities.value, computeRevisions.value)
    }
    catch {
      window.$message?.warning($t("page.workflowAnalysis.invalidComputeSelection"))
      return
    }
    Object.assign(form, {
      ...result.draft,
      project_id: form.project_id,
      autonomy_level: form.autonomy_level,
    })
    form.compute_environment_revision_ids = computeRevisionIds
    form.compute_environment_ids = []
    criteriaText.value = result.draft.success_criteria.join("\n")
    stopText.value = result.draft.stop_conditions.join("\n")
    airaGuidance.value = {
      rationale: result.rationale,
      assumptions: result.assumptions,
      warnings: result.warnings,
      model: result.model,
    }
    resetPreview()
    window.$message?.success($t("page.research.airaTaskDraftReady"))
  }
  catch (error) {
    const status = isAxiosError(error) ? error.response?.status : undefined
    if (status === 504 || (isAxiosError(error) && ["ECONNABORTED", "ETIMEDOUT"].includes(error.code || "")))
      draftError.value = "airaDraftTimeout"
    else if (status === 403)
      draftError.value = "airaDraftForbidden"
    else
      draftError.value = "airaDraftUnavailable"
  }
  finally {
    airaDrafting.value = false
  }
}

let interactedDuringOpen = false
async function openModal() {
  if (props.contextLoading)
    return
  interactedDuringOpen = false
  visible.value = true
  if (props.project) {
    form.project_id = String(props.project.id)
    if (!protocols.value.length && !knowledgeItems.value.length) {
      await Promise.all([
        loadProtocols(form.project_id),
        loadCapabilities(form.project_id),
        loadKnowledge(form.project_id),
      ])
    }
  }
  else if (!projects.value.length) {
    await loadProjects()
  }
}

const titleInput = ref<{ focus: () => void } | null>(null)
const questionInput = ref<{ focus: () => void } | null>(null)
let fromAira = false
function keepDraftFocus() {
  interactedDuringOpen = true
}

function focusDraft() {
  // A late focus after the entrance animation would close an open project picker.
  const input = fromAira ? questionInput.value : titleInput.value
  fromAira = false
  if (!interactedDuringOpen)
    input?.focus()
}

function openAiraBrief(question: string) {
  if (props.contextLoading || !instanceStore.aiEnabled)
    return
  fromAira = true
  airaQuestion.value = question
  void openModal()
}
defineExpose({ openAiraBrief })

function closeModal() {
  visible.value = false
}

async function backToEdit() {
  resetPreview()
  await nextTick()
  titleInput.value?.focus()
}

function resetPreview() {
  draftError.value = null
  saveError.value = false
  confirmFailed.value = false
  preview.value = null
}

async function handlePreview() {
  if (submitting.value || airaDrafting.value || !isValid.value)
    return
  saveError.value = false
  confirmFailed.value = false
  submitting.value = true
  try {
    preview.value = await previewResearchTask(payload())
    await nextTick()
    previewStart.value?.focus({ preventScroll: true })
    previewStart.value?.scrollIntoView({ block: "start" })
  }
  catch {
    saveError.value = true
  }
  finally {
    submitting.value = false
  }
}

async function handleCreate() {
  if (submitting.value || !preview.value)
    return
  saveError.value = false
  submitting.value = true
  try {
    const task = await createResearchTask({
      ...payload(),
      preview_digest: preview.value.preview_digest,
    })
    window.$message?.success($t("page.research.created"))
    visible.value = false
    emit("created", task)
  }
  catch {
    saveError.value = true
    confirmFailed.value = true
  }
  finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.task-fields :deep(.n-form-item), .task-fields :deep(.n-select) { min-width: 0; }
.research-task-options {
  padding: 0 16px;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  overflow-wrap: anywhere;
}
.research-task-options[open] { border-color: #b5cdf4; }
.research-task-options[open] summary { margin-bottom: 10px; border-bottom: 1px solid #edf1f7; }
.research-task-options summary { color: #304969; }
.research-task-options summary::marker { color: #5483c3; }
.research-preview-card :deep(.n-tag) {
  max-width: 100%;
  min-height: var(--n-height);
  height: auto;
  white-space: normal;
}
.research-preview-card :deep(.n-tag__content) {
  min-width: 0;
  overflow-wrap: anywhere;
  white-space: normal;
}
.research-preview-card {
  min-width: 0;
  overflow-wrap: anywhere;
  border: 1px solid rgb(229 231 235);
  border-radius: 0.75rem;
  background: rgb(249 250 251);
  padding: 1rem;
}

.aira-task-brief {
  border: 1px solid rgb(191 219 254);
  border-radius: 0.875rem;
  background: linear-gradient(145deg, rgb(239 246 255), rgb(248 250 252));
  padding: 1rem;
}
</style>
