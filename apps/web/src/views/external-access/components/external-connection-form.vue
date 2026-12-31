<script setup lang="ts">
import type { ExternalDashboard } from "@/service/api/external-access"
import type { ProjectTarget } from "./project-coverage"
import { createExternalGrant } from "@/service/api/external-access"
import { useAuthStore } from "@/store/modules/auth"
import { useClosableMessage } from "@airalogy/composables"
import { $t } from "@airalogy/shared/locales"
import { copyToClip } from "@airalogy/shared/utils"
import DocumentCreationOption from "./document-creation-option.vue"
import ExternalGuideLink from "./external-guide-link.vue"
import GrantDuration from "./grant-duration.vue"
import MeetingUploadMode from "./meeting-upload-mode.vue"
import { canRegisterAndLink, contractReceiptScopes, coveredProjects, directDocumentScope, directDocumentScopes, directDocumentUpdateScope, directMeetingScope, directProtocolScope, eligibleScope, externalScopes, isDirectScope, projectMeetingScopes, projectTarget, protocolAuthorScopes, scopeForTarget, scopeLabel } from "./project-coverage"
import ProjectCoveragePicker from "./project-coverage-picker.vue"
import ProtocolPublishMode from "./protocol-publish-mode.vue"

const props = defineProps<{ projects: ExternalDashboard["projects"], organizations?: ExternalDashboard["organizations"], projectId?: string, failed: boolean }>()
const emit = defineEmits<{ created: [] }>()
const message = useClosableMessage()
const auth = useAuthStore()
const route = useRoute()
const name = ref("")
const projectId = ref<string | null>(props.projectId || null)
const target = ref<ProjectTarget>({ mode: "single", organization: null, ids: [] })
const destinations = computed(() => coveredProjects(target.value, projectId.value, props.projects))
const days = ref<number | null>(7)
const preset = ref("read")
const selectedScopes = ref(["protocols:read", "records:read"])
const token = ref("")
const issuedProject = ref("")
const busy = ref(false)
const checking = ref(false)
const connectionStatus = ref("")
const connectionFailed = ref(false)
const endpoint = `${window.location.origin}/api/mcp`
const connectionRef = ref("")
const tokenVariable = computed(() => `AIRALOGY_PLATFORM_TOKEN_${connectionRef.value.toUpperCase()}`)
const command = computed(() => `codex mcp add airalogy-${connectionRef.value} --url ${JSON.stringify(endpoint)} --bearer-token-env-var ${tokenVariable.value}`)
const organizationMode = ref(false)
const organizationId = ref<string | null>(null)
const organization = computed(() => props.organizations?.find(org => org.id === organizationId.value))
const organizationOptions = computed(() => (props.organizations || []).map(org => ({ value: org.id, label: org.name, disabled: !org.enabled })))
function allowed(scope: string) {
  if (isDirectScope(scope) && (organizationMode.value || target.value.mode !== "single"))
    return false
  if (organizationMode.value)
    return scope === "meetings:upload" || organization.value?.can_register === true
  return eligibleScope(scope, destinations.value, target.value.mode === "accessible")
}
function changeTarget(value: boolean) {
  organizationMode.value = value
  if (value && !organizationId.value && organizationOptions.value.filter(o => !o.disabled).length === 1)
    organizationId.value = organizationOptions.value.find(o => !o.disabled)!.value
  applyPreset(value ? (organization.value?.can_register ? "register" : "meetingUpload") : "read")
}
const selectedProject = computed(() => props.projects.find(item => item.id === projectId.value))
const projectOptions = computed(() => props.projects.map(p => ({ value: p.id, label: `${p.name}${p.enabled ? "" : ` — ${$t("externalAccess.labDisabled")}`}`, disabled: !p.enabled })))
const presets: Record<string, string[]> = {
  projectMeetings: projectMeetingScopes,
  meetingUpload: ["meetings:upload"],
  register: ["projects:find", "projects:create"],
  cash: ["cash:read"],
  contractReceipt: contractReceiptScopes,
  documents: ["documents:read"],
  writing: ["collaboration:read", "review:read", "writing:assist"],
  collaborate: ["collaboration:read", "collaboration:write"],
  read: ["protocols:read", "records:read"],
  analyze: ["protocols:read", "records:read", "records:export", "analysis:read", "analysis:write"],
  author: protocolAuthorScopes,
}
const scopeOptions = computed(() => externalScopes.filter(scope => !isDirectScope(scope) && scopeForTarget(scope, organizationMode.value))
  .map(scope => ({ label: scopeLabel(scope), value: scope })))
const firstTask = computed(() => {
  const scopes = selectedScopes.value
  if (scopes.includes(directDocumentUpdateScope))
    return $t("externalAccess.firstDocumentUpdate")
  if (scopes.includes(directDocumentScope))
    return $t("externalAccess.firstProjectDocument")
  if (scopes.includes(directProtocolScope))
    return $t("externalResearch.directTask")
  if (scopes.includes(directMeetingScope))
    return $t("externalAccess.firstDirectUpload")
  if (scopes.includes("writing:assist") && scopes.includes("review:read"))
    return $t("externalWriting.first")
  if (projectMeetingScopes.every(scope => scopes.includes(scope)))
    return $t("externalAccess.firstProjectMeeting")
  if (scopes.includes("meetings:upload"))
    return $t("externalAccess.firstMeetingUpload")
  if (organizationMode.value)
    return $t("externalAccess.firstOrganizationTask")
  if (scopes.some(scope => scope.startsWith("cash:")))
    return $t("externalAccess.firstCashTask")
  if (scopes.includes("documents:read"))
    return $t("externalAccess.firstDocumentRead")
  return $t("externalOnboarding.firstTask")
})
const permissionUnavailable = computed(() => (organizationMode.value ? organization.value : destinations.value.length > 0) && selectedScopes.value.some(scope => !allowed(scope)))
const canCreate = computed(() => Boolean(name.value.trim() && selectedScopes.value.length && (organizationMode.value ? organization.value?.enabled : destinations.value.length)
  && days.value && !busy.value && !props.failed && !permissionUnavailable.value))
function setDirectUpload(direct: boolean) {
  selectedScopes.value = selectedScopes.value.filter(s => s !== directMeetingScope)
  if (direct && allowed(directMeetingScope))
    selectedScopes.value = [...selectedScopes.value, directMeetingScope]
}
function setDirectProtocol(direct: boolean) {
  const scopes = selectedScopes.value.filter(s => s !== directProtocolScope)
  if (direct && allowed(directProtocolScope) && protocolAuthorScopes.every(s => scopes.includes(s)))
    scopes.push(directProtocolScope)
  selectedScopes.value = scopes
}
watch([projectId, () => target.value.mode], () => {
  selectedScopes.value = selectedScopes.value.filter(s => !isDirectScope(s))
}, { flush: "sync" })
function allEligible() {
  preset.value = "custom"
  selectedScopes.value = scopeOptions.value.map(option => option.value).filter(allowed)
}
watch(() => props.projects, () => {
  const requested = props.projectId || (typeof route.query.project_id === "string" ? route.query.project_id : null)
  if (requested && props.projects.some(p => p.id === requested))
    projectId.value = requested
  else if (!projectId.value && props.projects.filter(p => p.enabled).length === 1)
    projectId.value = props.projects.find(p => p.enabled)!.id
}, { immediate: true })
function applyPreset(value: string) {
  preset.value = value
  selectedScopes.value = [...presets[value]]
}
watch(selectedScopes, (scopes) => {
  const required = new Set(scopes)
  if (!protocolAuthorScopes.every(s => scopes.includes(s)))
    required.delete(directProtocolScope)
  if (!scopes.includes("documents:read"))
    directDocumentScopes.forEach(scope => required.delete(scope))
  if (!scopes.includes("meetings:upload"))
    required.delete(directMeetingScope)
  if (scopes.includes("collaboration:write") || scopes.includes("transcripts:search"))
    required.add("collaboration:read")
  if (scopes.some(s => ["records:export", "analysis:read", "analysis:write"].includes(s))) {
    required.add("records:export")
    required.add("records:read")
  }
  if (scopes.some(s => ["records:revise", "records:complex"].includes(s)))
    required.add("records:read")
  if (scopes.some(s => ["protocols:candidate", "protocols:publish"].includes(s))) {
    required.add("protocols:source")
    required.add("protocols:candidate")
  }
  if (required.size !== scopes.length || scopes.some(s => !required.has(s)))
    selectedScopes.value = [...required]
})
async function create() {
  if (!canCreate.value)
    return
  busy.value = true
  try {
    const result = await createExternalGrant({ name: name.value.trim(), ...(organizationMode.value ? { organization_id: organizationId.value! } : projectTarget(target.value, projectId.value)), scopes: selectedScopes.value, expires_in_days: days.value! })
    issuedProject.value = organizationMode.value ? organization.value!.name : target.value.mode === "accessible" ? $t("accountSettings.ongoingProjects") : destinations.value.map(p => p.name).join(", ")
    connectionRef.value = result.grant.id.slice(0, 8)
    token.value = result.token
    emit("created")
  }
  catch { message.error($t("externalAccess.failed")) }
  finally { busy.value = false }
}
async function copy(value: string) {
  try {
    await copyToClip(value)
    message.success($t("externalAccess.copied"))
  }
  catch { message.error($t("externalAccess.failed")) }
}
async function testConnection() {
  checking.value = true
  connectionFailed.value = false
  connectionStatus.value = ""
  try {
    const version = "2025-11-25"
    const headers = { "Authorization": `Bearer ${token.value}`, "Content-Type": "application/json", "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": version }
    async function send(method: string, params: Record<string, unknown>, id?: number) {
      const response = await fetch(endpoint, {
        method: "POST",
        headers,
        body: JSON.stringify({ jsonrpc: "2.0", id, method, params }),
      })
      if (!response.ok)
        throw new Error("MCP connection unavailable")
      if (id === undefined)
        return
      const { result, error } = await response.json()
      if (error || !result || result.isError)
        throw new Error("MCP request failed")
      return result
    }
    const initialized = await send("initialize", { protocolVersion: version, capabilities: {}, clientInfo: { name: "Airalogy Platform", version: "1" } }, 1)
    headers["MCP-Protocol-Version"] = initialized.protocolVersion
    await send("notifications/initialized", {})
    const result = await send("tools/call", { name: "access_context", arguments: {} }, 2)
    const context = result.structuredContent
    connectionStatus.value = `${(context.organization || context.project).name} · ${context.user.username} · ${context.scopes.map(scopeLabel).join(" · ")}`
  }
  catch { connectionFailed.value = true }
  finally { checking.value = false }
}
function dismiss() {
  token.value = ""
  connectionStatus.value = ""
  connectionFailed.value = false
}
onBeforeUnmount(dismiss)
</script>

<template>
  <div class="min-w-0 space-y-4" data-testid="external-connection-setup">
    <div class="min-w-0">
      <p class="break-words font-medium">
        {{ $t("externalAccess.grantAccount", { user: auth.userInfo.username }) }}
      </p>
      <p class="mt-1 text-sm color-text-secondary">
        {{ $t("externalAccess.personalConnection") }}
      </p>
    </div>
    <p class="text-sm color-text-secondary">
      {{ $t("externalOnboarding.steps") }} <external-guide-link v-if="props.projectId" />
    </p>
    <n-form v-if="!token" label-placement="top" @submit.prevent="create">
      <n-radio-group v-if="!props.projectId && organizationOptions.length" :value="organizationMode" class="mb-4" :aria-label="$t('externalAccess.target')" @update:value="changeTarget">
        <n-radio-button :value="false">
          {{ $t("externalAccess.project") }}
        </n-radio-button>
        <n-radio-button :value="true">
          {{ $t("externalAccess.organization") }}
        </n-radio-button>
      </n-radio-group>
      <div class="grid gap-x-4 sm:grid-cols-2">
        <n-form-item :label="organizationMode ? $t('externalAccess.organization') : $t('externalAccess.project')">
          <n-select v-if="organizationMode" v-model:value="organizationId" :options="organizationOptions" :placeholder="$t('externalAccess.organization')" />
          <div v-else-if="props.projectId" class="break-words font-medium" data-testid="external-fixed-project">
            {{ selectedProject?.name }}
          </div>
          <project-coverage-picker v-else v-model="target" :projects="projects" :organizations="organizations">
            <n-select v-model:value="projectId" data-testid="external-grant-project" :options="projectOptions" filterable :placeholder="$t('externalAccess.projectHint')" />
          </project-coverage-picker>
        </n-form-item>
        <n-form-item :label="$t('externalAccess.name')">
          <n-input v-model:value="name" data-testid="external-grant-name" :maxlength="100" :placeholder="$t('externalAccess.nameHint')" />
        </n-form-item>
      </div>
      <n-alert v-if="!organizationMode && selectedProject && !selectedProject.enabled" type="warning" class="mb-4">
        {{ $t("externalOnboarding.disabledHint") }}
      </n-alert>
      <n-form-item v-if="organizationMode" :label="$t('externalOnboarding.purpose')">
        <div class="flex flex-wrap gap-2">
          <n-button :aria-pressed="preset === 'meetingUpload'" @click="applyPreset('meetingUpload')">
            {{ $t("externalAccess.meetingUpload") }}
          </n-button>
          <n-button v-if="organization?.can_register" :aria-pressed="preset === 'register'" @click="applyPreset('register')">
            {{ $t("externalAccess.organizationProjects") }}
          </n-button>
        </div>
      </n-form-item>
      <n-form-item v-else :label="$t('externalOnboarding.purpose')">
        <div class="grant-presets grid w-full min-w-0 grid-cols-1 gap-2 sm:grid-cols-2">
          <n-button data-testid="external-preset-documents" :disabled="!allowed('documents:read')" :aria-pressed="preset === 'documents'" :type="preset === 'documents' ? 'primary' : 'default'" :secondary="preset === 'documents'" @click="applyPreset('documents')">
            {{ $t("externalAccess.documentPreset") }}
          </n-button>
          <n-button data-testid="external-preset-writing" :disabled="!presets.writing.every(allowed)" :aria-pressed="preset === 'writing'" :type="preset === 'writing' ? 'primary' : 'default'" @click="applyPreset('writing')">
            {{ $t("externalWriting.preset") }}
          </n-button>
          <n-button data-testid="external-preset-project-meetings" :disabled="!projectMeetingScopes.every(allowed)" :aria-pressed="preset === 'projectMeetings'" :type="preset === 'projectMeetings' ? 'primary' : 'default'" @click="applyPreset('projectMeetings')">
            {{ $t("externalAccess.projectMeetingsPreset") }}
          </n-button>
          <n-button :disabled="!allowed('meetings:upload')" :aria-pressed="preset === 'meetingUpload'" :type="preset === 'meetingUpload' ? 'primary' : 'default'" @click="applyPreset('meetingUpload')">
            {{ $t("externalAccess.meetingUpload") }}
          </n-button>
          <n-button v-if="canRegisterAndLink(destinations, target.mode === 'accessible')" data-testid="external-preset-contract-receipt" :aria-pressed="preset === 'contractReceipt'" :type="preset === 'contractReceipt' ? 'primary' : 'default'" :secondary="preset === 'contractReceipt'" @click="applyPreset('contractReceipt')">
            {{ $t("externalAccess.contractReceiptPreset") }}
          </n-button>
          <n-button v-for="kind in ['collaborate', 'read', 'analyze', 'author', ...(allowed('cash:read') ? ['cash'] : [])]" :key="kind" :data-testid="`external-preset-${kind}`" :aria-pressed="preset === kind" :type="preset === kind ? 'primary' : 'default'" :secondary="preset === kind" :disabled="(kind === 'analyze' && !allowed('records:export')) || (kind === 'author' && !allowed('protocols:candidate'))" @click="applyPreset(kind)">
            {{ $t(kind === 'cash' ? 'externalAccess.readCash' : kind === 'collaborate' ? 'externalOnboarding.collaborate' : kind === 'read' ? 'externalOnboarding.read' : kind === 'analyze' ? 'externalOnboarding.analyze' : 'externalOnboarding.author') }}
          </n-button>
        </div>
      </n-form-item>
      <p class="mb-3 text-sm color-text-secondary">
        {{ $t("externalOnboarding.scopeHint") }}
      </p>
      <document-creation-option
        v-if="selectedScopes.includes('documents:read')" v-model="selectedScopes"
        :available="allowed(directDocumentScope)"
      />
      <protocol-publish-mode v-if="protocolAuthorScopes.every(s => selectedScopes.includes(s))" :direct="selectedScopes.includes(directProtocolScope)" :available="allowed(directProtocolScope)" @change="setDirectProtocol" />
      <meeting-upload-mode v-if="selectedScopes.includes('meetings:upload')" :direct="selectedScopes.includes(directMeetingScope)" :available="allowed(directMeetingScope)" @change="setDirectUpload" />
      <p class="mb-3 break-words" data-testid="external-selected-scopes">
        {{ selectedScopes.map(scopeLabel).join(' · ') }}
      </p>
      <p v-if="selectedScopes.includes('collaboration:write')" class="mb-3 text-sm color-text-secondary">
        {{ $t("externalAccess.collaborationWriteHint") }}
      </p>
      <n-collapse class="mb-4">
        <n-collapse-item :title="$t('externalOnboarding.customScopes')" name="scopes">
          <div class="mb-2 flex gap-3">
            <n-button text type="primary" @click="allEligible">
              {{ $t("accountSettings.allScopes") }}
            </n-button>
            <n-button text @click="selectedScopes = []; preset = 'custom'">
              {{ $t("accountSettings.clear") }}
            </n-button>
          </div>
          <n-checkbox-group v-model:value="selectedScopes" class="flex flex-wrap gap-3" @update:value="preset = 'custom'">
            <n-checkbox v-for="option in scopeOptions" :key="option.value" :value="option.value" :disabled="!allowed(option.value)">
              {{ option.label }}
            </n-checkbox>
          </n-checkbox-group>
        </n-collapse-item>
      </n-collapse>
      <n-alert v-if="permissionUnavailable" type="warning" class="mb-4">
        {{ $t("externalOnboarding.permissionUnavailable") }}
      </n-alert>
      <n-form-item :label="$t('externalAccess.days')">
        <grant-duration v-model="days" :max="90" />
      </n-form-item>
      <p class="mb-4 text-sm color-text-secondary">
        {{ $t("externalAccess.policyHint") }}
      </p>
      <n-button data-testid="external-grant-create" type="primary" :disabled="!canCreate" :loading="busy" attr-type="submit">
        {{ $t("externalAccess.create") }}
      </n-button>
    </n-form>
    <template v-else>
      <h3 class="text-base font-semibold">
        {{ $t("externalOnboarding.configure") }} · {{ issuedProject }}
      </h3>
      <n-alert type="warning">
        <p class="mb-2">
          {{ $t("externalAccess.oneTime") }}
        </p>
        <n-input data-testid="external-grant-token" :value="token" type="password" show-password-on="click" readonly :input-props="{ autocomplete: 'off' }" />
        <n-button class="mt-2" @click="copy(token)">
          {{ $t("externalAccess.copyToken") }}
        </n-button>
      </n-alert>
      <p class="break-words">{{ $t("externalOnboarding.environmentHint", { variable: tokenVariable }) }}</p>
      <pre class="overflow-auto whitespace-pre-wrap break-all rounded bg-gray-100 p-3 text-sm dark:bg-gray-800">{{ command }}</pre>
      <div class="flex flex-wrap gap-3">
        <n-button @click="copy(command)">
          {{ $t("externalAccess.copyCommand") }}
        </n-button>
      </div>
      <details class="border rounded p-3">
        <summary class="cursor-pointer">
          {{ $t("externalOnboarding.otherClients") }}
        </summary>
        <p class="mt-2 break-all">
          {{ endpoint }}
        </p><p>{{ $t("externalOnboarding.otherClientsHint") }}</p>
      </details>
      <n-button data-testid="external-test-connection" :loading="checking" @click="testConnection">
        {{ $t("externalResearch.testConnection") }}
      </n-button>
      <p class="text-sm color-text-secondary">
        {{ $t("externalOnboarding.clientProof") }}
      </p>
      <n-alert v-if="connectionStatus" type="success" data-testid="external-connection-result">
        {{ $t("externalOnboarding.tokenVerified") }} {{ connectionStatus }}
      </n-alert>
      <n-alert v-if="connectionFailed" type="error">
        {{ $t("externalAccess.noLongerAvailable") }}
      </n-alert>
      <h3 class="text-base font-semibold">
        {{ $t("externalOnboarding.startTask") }}
      </h3>
      <p>{{ firstTask }}</p>
      <n-button @click="copy(firstTask)">
        {{ $t("externalResearch.copyTask") }}
      </n-button>
      <p class="text-sm color-text-secondary">
        {{ $t("externalOnboarding.resultsHint") }}
      </p>
      <n-button @click="dismiss">
        {{ $t("externalAccess.dismissToken") }}
      </n-button>
    </template>
  </div>
</template>

<style scoped>
.grant-presets :deep(.n-button) {
  min-width: 0;
  min-height: 44px;
  height: auto;
  padding: 8px 10px;
  white-space: normal;
  overflow-wrap: anywhere;
  line-height: 1.45;
}
</style>
