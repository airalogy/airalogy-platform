<script setup lang="ts">
import type { ProjectPerson } from "@/service/api/project-people"
import type { ProjectWork, WorkContent, WorkEvent } from "@/service/api/project-work"
import AimdWriting from "@/components/common/aimd-writing.vue"
import DocumentMarkdown from "@/components/common/document-markdown.vue"
import PeoplePicker from "@/components/project/people-picker.vue"
import { workspaceShortcutsKey } from "@/composables/useWorkspaceShortcuts"
import { templateError } from "@/service/api/document-templates"
import { PinnedResourceType } from "@/service/api/pinned-items"
import {
  addWorkActivity,
  blankWork,
  getProjectWork,
  listProjectWork,
  moveProjectWork,
  projectWorkHistory,
  projectWorkMembers,
  projectWorkSources,
  saveProjectWork,
  workContent,
  workKinds,
  workProtocolSnapshot,
  workStates,
} from "@/service/api/project-work"
import { createResearchDocument } from "@/service/api/research-documents"
import { useAuthStore } from "@/store/modules/auth"
import { useOrganizationModules } from "@/store/modules/organizationModules"
import { workActivityKey } from "@/utils/workActivity"
import CodexHandoff from "@/views/external-access/components/codex-handoff.vue"
import WorkReferences from "@/views/project-work/work-references.vue"
import { useDialog } from "naive-ui"
import { useI18n } from "vue-i18n"
import ActionPanel from "./action-panel.vue"
import { useCompletionUndo } from "./completion"
import EvidenceLinks from "./evidence-links.vue"
import PlanPicker from "./plan-picker.vue"
import WorkReply from "./work-reply.vue"
import WorkSnapshot from "./work-snapshot.vue"

const props = defineProps<{
  itemId?: string
  followOnOpen?: boolean
  projectId: string
  projectName: string
  labId: string
  people?: ProjectPerson[]
  items: ProjectWork[]
}>()
const emit = defineEmits<{ close: [], saved: [id: string] }>()
const features = useOrganizationModules()
const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const follow = ref<{ follow_from: string, source_revision: number }>()
const auth = useAuthStore()
const shortcuts = inject(workspaceShortcutsKey, null)
const workPin = computed(() => shortcuts?.pinned.value.find(item => item.kind === PinnedResourceType.Work && item.id === props.itemId))
function toggleWorkPin() {
  if (workPin.value)
    void shortcuts?.unpin(workPin.value)
  else if (props.itemId)
    void shortcuts?.pin({ kind: PinnedResourceType.Work, id: props.itemId })
}
function notifySaved(itemId: string) {
  window.dispatchEvent(new Event("workspace-work-changed"))
  emit("saved", itemId)
}
const dialog = useDialog()
const comparison = ref<ProjectWork>()
const form = ref<WorkContent>(blankWork())
const currentItem = ref<ProjectWork>()
const editing = ref(!props.itemId)
const offerUndo = useCompletionUndo()
const composer = ref<InstanceType<typeof ActionPanel>>()

const id = ref(props.itemId || crypto.randomUUID())
const revision = ref(0)
const canWrite = ref(false)
const canApprove = ref(false)
const busy = ref(false)
const loading = ref(true)
const error = ref("")
const notice = ref("")
type Panel = "details" | "activity" | "follow" | "links"
const panel = ref<Panel>(props.followOnOpen ? "follow" : "details")
const editorElement = ref<HTMLElement>()
async function switchPanel(next: Panel) {
  if (busy.value || next === panel.value || (composer.value && !await composer.value.leave()))
    return
  panel.value = next
  await nextTick()
  editorElement.value?.scrollIntoView({ block: "start" })
}
const reason = ref("")
const members = ref<{ id: string, name: string, username: string, avatar_url?: string | null }[]>([])
const events = ref<WorkEvent[]>([])
const descriptionEditor = ref<InstanceType<typeof AimdWriting>>()
const replyEditor = ref<InstanceType<typeof AimdWriting>>()
const eventPage = ref(1)
const eventTotal = ref(0)
const recovered = ref<string>()
const savedContent = ref("")
const dirty = computed(
  () => !loading.value && canWrite.value && JSON.stringify(form.value) !== savedContent.value,
)
const draftKey = computed(
  () => `project-work-draft:${auth.userInfo.id}:${props.projectId}:${props.itemId || route.query.from || route.query.copy || route.query.protocol || "new"}`,
)
const activity = reactive({
  kind: "comment",
  body: "",
  rationale: "",
  scope: "",
  outcome: null as string | null,
  occurred: "",
  supersedes: null as string | null,
  replyTo: null as string | null,
  evidence: [] as WorkContent["evidence"],
})
const activityDirty = computed(() => Boolean(
  activity.body.trim() || activity.rationale.trim() || activity.scope.trim()
  || activity.outcome || activity.occurred || activity.supersedes || activity.evidence.length,
))
const pendingActivityKey = computed(() => `${draftKey.value}:activity`)
const unsaved = computed(() => dirty.value || activityDirty.value)
const assignee = computed({
  get: () => form.value.assignee_person_id ? `person:${form.value.assignee_person_id}` : form.value.assignee_user_id ? `user:${form.value.assignee_user_id}` : null,
  set: (value: string | string[] | null) => {
    const selected = typeof value === "string" ? value : ""
    form.value.assignee_person_id = selected.startsWith("person:") ? selected.slice(7) : null
    form.value.assignee_user_id = selected.startsWith("user:") ? selected.slice(5) : null
  },
})
const collaborators = computed({
  get: () => [...form.value.collaborator_ids.map(id => `user:${id}`), ...form.value.collaborator_person_ids.map(id => `person:${id}`)],
  set: (value: string | string[] | null) => {
    const selected = Array.isArray(value) ? value : []
    form.value.collaborator_ids = selected.filter(v => v.startsWith("user:")).map(v => v.slice(5))
    form.value.collaborator_person_ids = selected.filter(v => v.startsWith("person:")).map(v => v.slice(7))
  },
})

const dependencyMatches = ref<ProjectWork[]>([])
let dependencySearch = 0
async function searchDependencies(q = "") {
  const ticket = ++dependencySearch
  try {
    const result = await listProjectWork({ project_id: props.projectId, q, page_size: 100 })
    if (ticket === dependencySearch)
      dependencyMatches.value = result.items
  }
  catch {
    error.value = t("page.projectWork.failed")
  }
}
const dependencyOptions = computed(() =>
  [...new Map([...(currentItem.value?.prerequisites || []).filter(item => !!item), ...props.items, ...dependencyMatches.value].map(item => [item.id, item])).values()]
    .filter(item => item.id !== id.value)
    .map(item => ({
      value: item.id,
      label: `${item.work_number ? `#${item.work_number} ` : ""}${item.title} · ${t(`page.projectWork.states.${item.state}`)}`,
    })),
)
const protocolChoices = ref<WorkContent["evidence"]>([])
let protocolSearch = 0
async function searchProtocols(q = "") {
  const ticket = ++protocolSearch
  try {
    const result = await projectWorkSources(props.projectId, "protocol", q)
    if (ticket === protocolSearch)
      protocolChoices.value = result.items
  }
  catch (err) { error.value = templateError(err, t("page.projectWork.failed")) }
}
const protocols = computed(() => [...new Map([...protocolChoices.value, ...(form.value.planned_protocol?.id ? [form.value.planned_protocol] : [])].map(p => [`${p.id}@${p.version}`, p])).values()])
const plannedKey = computed({
  get: () => form.value.planned_protocol?.id ? `${form.value.planned_protocol.id}@${form.value.planned_protocol.version}` : null,
  set: (key) => { form.value.planned_protocol = protocols.value.find(p => `${p.id}@${p.version}` === key) || null },
})
const nextOptions = computed(() => [...new Map([...(currentItem.value?.next_work_id && currentItem.value.next_work_title ? [{ id: currentItem.value.next_work_id, title: currentItem.value.next_work_title, state: "pending" }] : []), ...props.items, ...dependencyMatches.value].map(i => [i.id, i])).values()]
  .filter(i => i.id !== id.value && (i.state === "pending" || i.id === form.value.next_work_id))
  .map(i => ({ value: i.id, label: i.title })))
function options<T extends readonly string[]>(values: T, key: string) {
  return values.map(value => ({ value, label: t(`${key}.${value}`) }))
}
const outcomes = computed(() =>
  activity.kind === "decision"
    ? ["proposed", ...(canApprove.value ? ["adopted"] : [])]
    : activity.kind === "test"
      ? ["passed", "failed", "inconclusive"]
      : activity.kind === "acceptance"
        ? ["accepted", "rejected"]
        : [],
)
let saveRequest: { signature: string, id: string } | undefined
let activityRequest: { signature: string, id: string } | undefined
let documentId: string | undefined
const showDocument = ref(false)
const documentTitle = ref("")

function cancelEdit() {
  if (busy.value || !currentItem.value)
    return
  form.value = workContent(currentItem.value)
  revision.value = currentItem.value.revision
  savedContent.value = JSON.stringify(form.value)
  reason.value = error.value = notice.value = ""
  editing.value = false
  storeDraft()
}

async function followed(item: ProjectWork | { id: string }) {
  if (!("project_id" in item) || item.id !== id.value)
    return
  currentItem.value = item
  revision.value = item.revision
  form.value = workContent(item)
  savedContent.value = JSON.stringify(form.value)
  canWrite.value = !!item.can_write
  canApprove.value = !!item.can_approve
  notifySaved(item.id)
  try {
    await history(true)
  }
  catch {
    error.value = t("page.projectWork.failed")
  }
}

function storeDraft() {
  if (loading.value || !canWrite.value)
    return
  try {
    if (dirty.value) {
      localStorage.setItem(
        draftKey.value,
        JSON.stringify({
          id: id.value,
          revision: revision.value,
          form: form.value,
          reason: reason.value,
        }),
      )
    }
    else if (!recovered.value) {
      localStorage.removeItem(draftKey.value)
    }
    if (activityDirty.value)
      localStorage.setItem(pendingActivityKey.value, JSON.stringify(activity))
    else localStorage.removeItem(pendingActivityKey.value)
  }
  catch {
    /* Storage can be unavailable; keep the in-memory form and navigation guard. */
  }
}
function restoreDraft() {
  try {
    const draft = JSON.parse(recovered.value!)
    editing.value = true
    panel.value = "details"
    form.value = { ...blankWork(), ...draft.form }
    revision.value = draft.revision
    id.value = draft.id
    reason.value = draft.reason || ""
    recovered.value = undefined
    notice.value = t("page.projectWork.restored")
  }
  catch {
    error.value = t("page.projectWork.failed")
  }
}
async function history(reset = false) {
  if (!revision.value)
    return
  if (reset)
    eventPage.value = 1
  const result = await projectWorkHistory(id.value, eventPage.value)
  events.value = reset ? result.events : [...events.value, ...result.events]
  eventTotal.value = result.total
}
async function moreHistory() {
  eventPage.value++
  try {
    await history()
  }
  catch {
    eventPage.value--
    error.value = t("page.projectWork.failed")
  }
}
async function load() {
  loading.value = true
  error.value = ""
  try {
    members.value = (await projectWorkMembers(props.projectId)).members
    if (props.itemId) {
      const item = await getProjectWork(props.itemId)
      if (item.project_id !== props.projectId)
        throw new Error(t("page.projectWork.wrongProject"))
      currentItem.value = item
      form.value = workContent(item)
      revision.value = item.revision
      canWrite.value = Boolean(item.can_write)
      canApprove.value = Boolean(item.can_approve)
      await history(true)
    }
    else {
      if (typeof route.query.from === "string" || typeof route.query.copy === "string") {
        const source = await getProjectWork(String(route.query.from || route.query.copy))
        if (source.project_id !== props.projectId || !source.can_write)
          throw new Error(t("page.projectWork.wrongProject"))
        if (route.query.from)
          follow.value = { follow_from: source.id, source_revision: source.revision }
        else Object.assign(form.value, { title: source.title, goal: source.goal, acceptance: source.acceptance, kind: source.kind, priority: source.priority, planned_protocol: source.planned_protocol?.available ? source.planned_protocol : null })
      }
      if (typeof route.query.protocol === "string" && typeof route.query.version === "string") {
        const { snapshot } = await workProtocolSnapshot(props.projectId, route.query.protocol, route.query.version)
        form.value.planned_protocol = { kind: "protocol", id: route.query.protocol, version: route.query.version, label: String(snapshot.title) }
        form.value.title = String(snapshot.title)
      }
      canWrite.value = true
      const now = new Date()
      form.value.planned_start = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
    }
    savedContent.value = JSON.stringify(form.value)
    if (canWrite.value) {
      try {
        recovered.value = localStorage.getItem(draftKey.value) || undefined
        const cached = localStorage.getItem(pendingActivityKey.value)
        if (cached)
          Object.assign(activity, JSON.parse(cached))
      }
      catch {
        /* Optional local recovery. */
      }
    }
  }
  catch (err) {
    error.value = templateError(err, t("page.projectWork.failed"))
  }
  finally {
    loading.value = false
  }
}
const optionalChange = computed(() => {
  const before = currentItem.value
  if (!before || before.state === form.value.state || !["pending", "on_hold", "in_progress", "done"].includes(form.value.state))
    return false
  return JSON.stringify({ ...form.value, state: before.state }) === savedContent.value
})
async function save() {
  descriptionEditor.value?.flush()
  if (!editing.value || busy.value || !canWrite.value)
    return
  error.value = ""
  notice.value = ""
  const missing = !form.value.title.trim()
    ? ["titleRequired", "work-title"]
    : form.value.state === "blocked" && !form.value.blocker.trim()
      ? ["blockerRequired", "work-blocker"]
      : form.value.state === "done" && !form.value.acceptance.trim()
        ? ["acceptanceRequired", "work-acceptance"]
        : revision.value && !optionalChange.value && !reason.value.trim()
          ? ["reasonRequired", "work-change-reason"]
          : null
  if (missing) {
    error.value = t(`page.projectWork.${missing[0]}`)
    panel.value = "details"
    await nextTick()
    const field = editorElement.value?.querySelector<HTMLInputElement | HTMLTextAreaElement>(`[data-testid="${missing[1]}"] input, [data-testid="${missing[1]}"] textarea`)
    field?.focus()
    field?.scrollIntoView({ block: "center", behavior: "smooth" })
    return
  }
  if (form.value.evidence.some(item => item.available === false)) {
    error.value = t("page.projectWork.unavailableSave")
    return
  }
  const signature = JSON.stringify([form.value, revision.value, reason.value])
  if (saveRequest?.signature !== signature)
    saveRequest = { signature, id: crypto.randomUUID() }
  busy.value = true
  try {
    const result = optionalChange.value
      ? await moveProjectWork(id.value, {
        state: form.value.state,
        expected_revision: revision.value,
        request_id: saveRequest.id,
        change_reason: reason.value.trim(),
      })
      : await saveProjectWork(
        form.value,
        id.value,
        props.projectId,
        revision.value,
        saveRequest.id,
        reason.value,
        follow.value,
      )
    if (result.state === "done" && currentItem.value) {
      offerUndo(currentItem.value, async () => {
        if (dirty.value || editing.value) {
          notifySaved(id.value)
          return
        }
        try {
          await followed(await getProjectWork(id.value))
        }
        catch {
          error.value = t("page.projectWork.failed")
        }
      })
    }
    form.value = workContent(result)
    revision.value = result.revision
    savedContent.value = JSON.stringify(form.value)
    reason.value = ""
    storeDraft()
    const current = await getProjectWork(id.value)
    currentItem.value = current
    revision.value = current.revision
    form.value = workContent(current)
    savedContent.value = JSON.stringify(form.value)
    canWrite.value = Boolean(current.can_write)
    canApprove.value = Boolean(current.can_approve)
    try {
      await history(true)
    }
    finally {
      // Expose the reader and its close action together once the save has settled.
      editing.value = false
      notice.value = t("page.projectWork.saved", { name: props.projectName })
      notifySaved(id.value)
    }
  }
  catch (err) {
    error.value = templateError(err, t("page.projectWork.failed"))
  }
  finally {
    busy.value = false
  }
}
const replyPreview = computed(() => {
  const parent = events.value.find(event => event.id === activity.replyTo)
  return parent && { actor: parent.actor, body: parent.payload.body || "" }
})
async function replyTo(event: WorkEvent) {
  activity.replyTo = event.id
  await nextTick()
  replyEditor.value?.$el.scrollIntoView({ block: "center" })
  replyEditor.value?.focus()
}

async function postActivity() {
  replyEditor.value?.flush()
  if (busy.value || dirty.value || !canWrite.value || !revision.value || !activity.body.trim() || activity.body.length > 20000)
    return
  if (activity.evidence.some(item => item.available === false)) {
    error.value = t("page.projectWork.unavailableSave")
    return
  }
  const signature = JSON.stringify([activity, revision.value])
  if (activityRequest?.signature !== signature)
    activityRequest = { signature, id: crypto.randomUUID() }
  busy.value = true
  error.value = ""
  try {
    const result = await addWorkActivity(id.value, {
      request_id: activityRequest.id,
      expected_revision: revision.value,
      kind: activity.kind,
      body: activity.body,
      rationale: activity.rationale,
      scope: activity.scope,
      outcome: activity.outcome,
      occurred_at: activity.occurred ? new Date(activity.occurred).toISOString() : null,
      supersedes: activity.supersedes,
      reply_to: activity.replyTo,
      evidence: activity.evidence,
    })
    revision.value = result.revision
    if (currentItem.value)
      currentItem.value.revision = result.revision
    Object.assign(activity, {
      body: "",
      rationale: "",
      scope: "",
      outcome: null,
      occurred: "",
      supersedes: null,
      replyTo: null,
      evidence: [],
    })
    storeDraft()
    await history(true)
    notice.value = t("page.projectWork.activitySaved")
    notifySaved(id.value)
  }
  catch (err) {
    error.value = templateError(err, t("page.projectWork.failed"))
  }
  finally {
    busy.value = false
  }
}
async function reloadRevision() {
  try {
    const latest = await getProjectWork(id.value)
    // Keep local content and show server content for an explicit comparison.
    comparison.value = latest
  }
  catch (err) {
    error.value = templateError(err, t("page.projectWork.failed"))
  }
}
function acceptComparison() {
  currentItem.value = comparison.value
  revision.value = comparison.value!.revision
  comparison.value = undefined
  notice.value = t("page.projectWork.compareAccepted")
}
function confirmLeave(): Promise<boolean> {
  return new Promise((resolve) => {
    dialog.warning({
      title: t("page.projectWork.unsaved"),
      content: t("page.projectWork.leave"),
      positiveText: t("common.confirm"),
      negativeText: t("common.cancel"),
      onPositiveClick: () => resolve(true),
      onNegativeClick: () => resolve(false),
      onClose: () => resolve(false),
      onMaskClick: () => resolve(false),
      onEsc: () => resolve(false),
    })
  })
}
let leavePrompt: Promise<boolean> | undefined
function canLeave() {
  if (busy.value)
    return false
  storeDraft()
  if (!unsaved.value)
    return true
  leavePrompt ??= confirmLeave().finally(() => {
    leavePrompt = undefined
  })
  return leavePrompt
}
async function requestClose() {
  // Existing issues close by removing ?item. Let that navigation prompt once.
  // A new issue can be open without a route change, so guard it here.
  if (!busy.value && (props.itemId || await canLeave()))
    emit("close")
}
function beforeUnload(event: BeforeUnloadEvent) {
  if (unsaved.value || composer.value?.unsaved) {
    storeDraft()
    event.preventDefault()
    event.returnValue = ""
  }
}
onBeforeRouteLeave(canLeave)
onBeforeRouteUpdate((to, from) => !props.itemId || to.query.item === from.query.item || canLeave())
watch([form, reason, activity], storeDraft, { deep: true })
watch(
  () => activity.kind,
  () => {
    activity.outcome = null
    activity.supersedes = null
    activity.replyTo = null
  },
  { flush: "sync" },
)
onMounted(() => {
  void load()
  window.addEventListener("beforeunload", beforeUnload)
})
onBeforeUnmount(() => window.removeEventListener("beforeunload", beforeUnload))
async function createPlan() {
  if (busy.value)
    return
  busy.value = true
  error.value = ""
  documentId ||= crypto.randomUUID()
  try {
    const doc = await createResearchDocument({
      id: documentId,
      scope_type: "project",
      project_id: props.projectId,
      lab_id: props.labId,
      title: documentTitle.value.trim() || form.value.title,
      kind: "document",
      body: `# ${form.value.title}\n\n${form.value.goal}\n`,
    })
    if (!form.value.evidence.some(link => link.id === doc.id)) {
      form.value.evidence.push({
        kind: "document",
        id: doc.id,
        version: String(doc.revision),
        label: doc.title,
        available: true,
      })
    }
    showDocument.value = false
    documentId = undefined
    notice.value = t("page.projectWork.documentCreated")
  }
  catch (err) {
    error.value = templateError(err, t("page.projectWork.failed"))
  }
  finally {
    busy.value = false
  }
}
</script>

<template>
  <n-drawer
    :show="true"
    :width="760"
    class="max-w-full"
    :mask-closable="!busy"
    @update:show="!$event && requestClose()"
  >
    <n-drawer-content
      class="issue-drawer"
      data-testid="work-editor"
      :title="itemId ? t('page.projectWork.detail') + (currentItem?.work_number ? ` #${currentItem.work_number}` : '') : t('page.projectWork.new')"
      closable
    >
      <n-spin :show="loading">
        <div ref="editorElement" class="issue-editor space-y-4">
          <p class="issue-location m-0 text-sm text-gray-500">
            <icon-tabler-folder aria-hidden="true" />
            {{
              t("page.projectWork.destination", { name: projectName })
            }}
          </p>
          <p v-if="!revision && !loading" class="m-0 text-sm text-gray-500">
            {{ t("page.projectWork.quickStartHint") }}
          </p>
          <div v-if="revision" class="issue-panels" role="group" :aria-label="t('page.projectWork.detail')">
            <n-button quaternary :aria-pressed="panel === 'details'" data-testid="work-details-tab" @click="switchPanel('details')">
              {{ t("page.projectWork.detailsTab") }}
            </n-button>
            <n-button quaternary :disabled="editing" :aria-pressed="panel === 'follow'" data-testid="work-follow-tab" @click="switchPanel('follow')">
              {{ t("page.actions.follow") }}
            </n-button>
            <n-button quaternary :aria-pressed="panel === 'activity'" data-testid="work-activity-tab" @click="switchPanel('activity')">
              {{ t("page.projectWork.activityTab") }}
            </n-button>
            <n-button quaternary :aria-pressed="panel === 'links'" data-testid="work-links-tab" @click="switchPanel('links')">
              {{ t("page.projectWork.related") }}
            </n-button>
          </div>
          <action-panel v-if="revision && panel === 'follow'" :id="id" ref="composer" embedded @saved="followed" />
          <section v-if="currentItem && panel === 'links'" class="space-y-4">
            <strong>{{ t("page.projectWork.evidence") }}</strong>
            <evidence-links v-if="currentItem.evidence.length" :model-value="currentItem.evidence" :project-id="projectId" />
            <p v-else class="text-gray-500">{{ t("page.projectWork.noRelated") }}</p>
            <section v-if="currentItem.recordings?.length">
              <strong>{{ t("page.workPlanning.records") }}</strong>
              <div v-for="(rec, index) in currentItem.recordings" :key="rec.id || index">
                <router-link v-if="rec.href" :to="rec.href" class="text-primary">{{ rec.label }}</router-link><span v-else>—</span>
              </div>
            </section>
          </section>
          <n-alert v-if="recovered" type="warning">
            {{ t("page.projectWork.localDraft") }}
            <n-button size="small" @click="restoreDraft">
              {{
                t("page.projectWork.restore")
              }}
            </n-button>
          </n-alert>
          <n-alert v-if="error" type="error" data-testid="work-error">
            {{ error }}
            <n-button v-if="revision" size="small" @click="reloadRevision">
              {{
                t("page.projectWork.compare")
              }}
            </n-button>
          </n-alert>
          <p v-if="notice" role="status" class="text-green-700">
            {{ notice }}
          </p>
          <div v-if="features.enabled('meetings') && currentItem?.meetings?.length && (panel === 'details' || panel === 'links')" class="grid gap-1">
            <router-link v-for="meeting in currentItem.meetings" :key="meeting.id" :to="meeting.href || { name: 'project-meetings', params: { ...$route.params }, query: { meeting: meeting.id } }" class="text-primary hover:underline">
              {{ t(meeting.relation === 'created' ? 'page.myWork.created' : 'page.myWork.discussed') }} · {{ meeting.title }}
            </router-link>
          </div>
          <section v-if="!loading && !editing && currentItem" v-show="panel === 'details'" class="space-y-4" data-testid="work-reader">
            <work-snapshot :item="currentItem" :members="members" :people="people" :items="items" :project-id="projectId" />
            <div class="space-y-3">
              <div v-if="revision && !dirty" class="work-links flex flex-wrap items-center gap-2">
                <n-button v-if="shortcuts && itemId" size="small" :disabled="shortcuts.busy.value" :aria-pressed="!!workPin" data-testid="pin-work" @click="toggleWorkPin">
                  <template #icon><icon-tabler-pin /></template>
                  {{ t(workPin ? "sidebar.unpin" : "sidebar.pin") }}
                </n-button>
                <codex-handoff kind="work" :project-id="currentItem.project_id" :source-id="currentItem.id" :title="currentItem.title" />
                <router-link v-if="currentItem?.next_work_id && currentItem.next_work_title" :to="{ name: 'project-work', params: route.params, query: { ...route.query, item: currentItem.next_work_id } }" class="text-primary">
                  {{ currentItem.next_work_title }} →
                </router-link>
                <n-button v-else-if="canWrite" size="small" @click="router.push({ name: 'project-work', params: route.params, query: { create: '1', from: id } })">
                  {{ t('page.workPlanning.newFollow') }}
                </n-button>
                <n-button v-if="canWrite" size="small" @click="router.push({ name: 'project-work', params: route.params, query: { create: '1', copy: id } })">
                  {{ t('page.workPlanning.copyWork') }}
                </n-button>
              </div>
              <router-link v-if="currentItem?.planned_protocol?.protocol_uid && canWrite && !dirty" class="text-primary" :to="{ name: 'add-protocol-record', params: { labUid: route.params.labUid, projectUid: route.params.projectUid, protocolUid: currentItem.planned_protocol.protocol_uid }, query: { projectWork: currentItem.id } }">
                {{ t('page.workPlanning.record') }} →
              </router-link>
              <section v-if="currentItem?.recordings?.length">
                <strong>{{ t('page.workPlanning.records') }}</strong><div v-for="(rec, index) in currentItem.recordings" :key="rec.id || index">
                  <router-link v-if="rec.href" :to="rec.href" class="text-primary">
                    {{ rec.label }}
                  </router-link><span v-else>—</span>
                </div>
              </section>
            </div>
          </section>
          <form v-if="editing && canWrite" v-show="panel === 'details'" class="space-y-4" @submit.prevent="save">
            <fieldset :disabled="!canWrite || busy" class="m-0 min-w-0 border-0 p-0 space-y-4">
              <label class="block">{{ t("page.projectWork.titleLabel") }} *<n-input
                v-model:value="form.title"
                :disabled="!canWrite || busy"
                data-testid="work-title"
                :placeholder="t('page.projectWork.titleHint')"
                :maxlength="255"
              /></label>
              <label class="block">{{ t("page.projectWork.state")
              }}<n-select
                v-model:value="form.state"
                :disabled="!canWrite || busy"
                data-testid="work-state"
                :options="options(workStates, 'page.projectWork.states')"
              /></label>
              <div>
                <div class="mb-1">{{ t("page.projectWork.goal") }}</div>
                <aimd-writing ref="descriptionEditor" v-model="form.goal" compact purpose="description"
                              :disabled="!canWrite || busy" :maxlength="20000" :label="t('page.projectWork.goal')" data-testid="work-goal" />
              </div>
              <label v-if="form.state === 'done'" class="block">{{ t("page.projectWork.acceptance")
              }}<n-input
                v-model:value="form.acceptance"
                :disabled="!canWrite || busy"
                data-testid="work-acceptance"
                type="textarea"
                :autosize="{ minRows: 2, maxRows: 6 }"
              /></label>
              <h3 class="issue-section"><icon-tabler-users aria-hidden="true" />{{ t("page.projectWork.peopleSchedule") }}</h3>
              <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <label>{{ t("page.projectWork.assignee")
                }}<people-picker v-model="assignee" :project-id="projectId" :members="members" :disabled="!canWrite || busy" data-testid="work-assignee" /><n-button v-if="!assignee && canWrite" text type="primary" @click="assignee = `user:${auth.userInfo.id}`; if (revision && !reason) reason = t('page.workPlanning.claim')">{{ t('page.workPlanning.claim') }}</n-button></label>
                <label>{{ t("page.projectWork.collaborators")
                }}<people-picker v-model="collaborators" :project-id="projectId" :members="members" multiple :disabled="!canWrite || busy" /></label>
                <label>{{ t("page.projectWork.start")
                }}<input v-model="form.planned_start" type="date" class="work-date"></label>
                <label>{{ t("page.projectWork.end")
                }}<input v-model="form.planned_end" type="date" class="work-date"></label>
              </div>

              <div>
                <span class="mb-1 block text-sm">{{ t("page.actions.plan") }}</span>
                <plan-picker v-model:week="form.plan_week" v-model:long-term="form.long_term" :disabled="!canWrite || busy" />
              </div>
              <label v-if="form.state === 'blocked' || form.blocker" class="block">{{ t("page.projectWork.blocker") }} *<n-input
                v-model:value="form.blocker"
                :disabled="!canWrite || busy"
                data-testid="work-blocker"
                type="textarea"
              /></label>
              <h3 class="issue-section"><icon-tabler-link aria-hidden="true" />{{ t("page.projectWork.nextSteps") }}</h3>
              <label class="block">{{ t("page.workPlanning.suggest") }}
                <n-select clearable :value="null" :disabled="!canWrite || busy" :options="['analyse', 'review', 'repeat'].map(k => ({ label: t(`page.workPlanning.${k}`), value: t(`page.workPlanning.${k}`) }))" @update:value="v => { if (v) form.next_step = form.next_step ? `${form.next_step} · ${v}` : v }" />
              </label>
              <label class="block">{{ t("page.projectWork.nextStep")
              }}<n-input
                v-model:value="form.next_step"
                :disabled="!canWrite || busy"
                type="textarea"
                :autosize="{ minRows: 2, maxRows: 4 }"
              /></label>
              <label class="block">{{ t("page.projectWork.dependencies")
              }}<n-select
                v-model:value="form.dependency_ids"
                :disabled="!canWrite || busy"
                multiple
                filterable
                clearable
                :options="dependencyOptions"
                remote
                @search="searchDependencies"
                @focus="searchDependencies()"
              /></label>
              <label class="block">{{ t("page.workPlanning.nextWork") }}
                <n-select v-model:value="form.next_work_id" :disabled="!canWrite || busy" clearable remote filterable :options="nextOptions" @search="searchDependencies" @focus="searchDependencies()" />
              </label>
              <label class="block">{{ t("page.workPlanning.planProtocol") }}
                <n-select v-model:value="plannedKey" :disabled="!canWrite || busy" clearable filterable remote :options="protocols.map(p => ({ label: `${p.label} · v${p.version}`, value: `${p.id}@${p.version}` }))" @focus="searchProtocols()" @search="searchProtocols" />
              </label>
              <section class="border border-gray-200 rounded p-3">
                <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <strong>{{ t("page.projectWork.evidence") }}</strong><n-button size="small" @click="showDocument = true">
                    {{
                      t("page.projectWork.createDocument")
                    }}
                  </n-button>
                </div>
                <evidence-links
                  v-model="form.evidence"
                  :project-id="projectId"
                  :editable="canWrite && !busy"
                />
              </section>
              <details class="border border-gray-200 rounded p-3">
                <summary class="cursor-pointer">
                  {{ t("page.workPlanning.more") }}
                </summary>
                <div class="grid mt-3 gap-3 sm:grid-cols-2">
                  <label>{{ t("page.projectWork.kind")
                  }}<n-select
                    v-model:value="form.kind"
                    :disabled="!canWrite || busy"
                    :options="options(workKinds, 'page.projectWork.kinds')"
                  /></label><label>{{ t("page.projectWork.priority")
                  }}<n-select
                    v-model:value="form.priority"
                    :disabled="!canWrite || busy"
                    :options="
                      options(['low', 'normal', 'high', 'urgent'], 'page.projectWork.priorities')
                    "
                  /></label>              <label class="block">{{ t("page.projectWork.deadlineNote") }}<n-input v-model:value="form.deadline_note" :maxlength="1000" /></label>              <label v-if="form.state !== 'done'" class="block">{{ t("page.projectWork.acceptance")
                  }}<n-input
                    v-model:value="form.acceptance"
                    :disabled="!canWrite || busy"
                    data-testid="work-acceptance"
                    type="textarea"
                    :autosize="{ minRows: 2, maxRows: 6 }"
                  /></label>
                </div>
              </details>
              <label v-if="revision" class="block">{{ optionalChange ? t("page.actions.optionalReason") : `${t("page.projectWork.changeReason")} *` }}<n-input
                v-model:value="reason"
                :disabled="!canWrite || busy"
                data-testid="work-change-reason"
              /></label>
            </fieldset>
            <p v-if="form.state === 'done'" class="text-sm text-gray-500">
              {{
                t("page.projectWork.completionHint")
              }}
            </p>
          </form>
          <section v-if="revision" v-show="panel === 'activity'" class="space-y-3" data-testid="work-activity-panel">
            <form v-if="canWrite" class="space-y-3" @submit.prevent="postActivity">
              <n-select
                v-model:value="activity.kind"
                :disabled="!canWrite || busy"
                data-testid="work-activity-kind"
                :options="
                  options(
                    [
                      'comment',
                      'progress',
                      'decision',
                      'test',
                      ...(canApprove ? ['acceptance'] : []),
                    ],
                    'page.projectWork.events',
                  )
                "
              />
              <work-reply v-if="activity.replyTo" editing :disabled="busy" :preview="replyPreview" @cancel="activity.replyTo = null" />
              <aimd-writing purpose="followup" compact ref="replyEditor" v-model="activity.body" :disabled="!canWrite || busy" :maxlength="20000"
                            :label="t('page.projectWork.activityBody')" :placeholder="t('page.projectWork.activityBody')" data-testid="work-activity-body" />
              <label class="block">{{ t("page.projectWork.occurredAt")
              }}<input v-model="activity.occurred" type="datetime-local" class="work-date"></label>
              <template v-if="outcomes.length">
                <n-select
                  v-model:value="activity.outcome"
                  :disabled="!canWrite || busy"
                  data-testid="work-activity-outcome"
                  :options="options(outcomes, 'page.projectWork.outcomes')"
                  :placeholder="t('page.projectWork.result')"
                />
                <n-input
                  v-model:value="activity.rationale"
                  :disabled="!canWrite || busy"
                  type="textarea"
                  :placeholder="t('page.projectWork.rationale')"
                />
                <n-input
                  v-if="activity.kind === 'decision'"
                  v-model:value="activity.scope"
                  :disabled="!canWrite || busy"
                  :placeholder="t('page.projectWork.decisionScope')"
                />
                <n-select
                  v-if="activity.kind === 'decision'"
                  v-model:value="activity.supersedes"
                  :disabled="!canWrite || busy"
                  clearable
                  :placeholder="t('page.projectWork.supersedes')"
                  :options="
                    events
                      .filter(e => e.kind === 'decision')
                      .map(e => ({ value: e.id, label: e.payload.body || e.id }))
                  "
                />
              </template>
              <evidence-links v-model="activity.evidence" :project-id="projectId" editable />
              <n-alert v-if="dirty" type="warning">
                {{ t("page.projectWork.saveFirst") }}
                <n-button size="small" @click="panel = 'details'">
                  {{ t("page.projectWork.backToDetails") }}
                </n-button>
              </n-alert>
            </form>
            <p v-if="!events.some(event => !['created', 'updated'].includes(event.kind))" class="text-sm text-gray-500">
              {{ t("page.projectWork.activityEmpty") }}
            </p>
            <ol class="m-0 mt-5 list-none p-0 space-y-4">
              <li
                v-for="event in events"
                :key="event.id"
                class="border-l-2 border-gray-200 pl-3"
                data-testid="work-event"
              >
                <div class="flex flex-wrap gap-x-2 text-sm">
                  <strong>{{ t(workActivityKey(event.kind, event.payload.state_changed ? event.payload.snapshot?.state : undefined, event.payload.previous_state)) }}</strong><span>{{ event.actor }}</span><time>{{ new Date(event.created_at).toLocaleString() }}</time>
                  <n-button v-if="canWrite && activity.kind === 'comment' && ['comment', 'progress'].includes(event.kind)"
                            text type="primary" size="small" :disabled="busy" data-testid="reply-work-note" @click="replyTo(event)">
                    {{ t("page.projectWork.reply") }}
                  </n-button>
                </div>
                <work-reply v-if="event.payload.reply_to" :preview="event.payload.reply_preview" />
                <p v-if="event.payload.outcome" class="font-semibold">
                  {{
                    t(`page.projectWork.outcomes.${event.payload.outcome}`)
                  }}
                </p>
                <document-markdown v-if="event.payload.body" :body="event.payload.body" format="aimd" />
                <work-references v-if="event.payload.body" :body="event.payload.body" />
                <p v-if="event.payload.occurred_at" class="text-sm text-gray-500">
                  {{ t("page.projectWork.occurredAt") }}:
                  {{ new Date(event.payload.occurred_at).toLocaleString() }}
                </p>
                <p v-if="event.payload.rationale" class="whitespace-pre-wrap">
                  {{
                    event.payload.rationale
                  }}
                </p>
                <p v-if="event.payload.scope">
                  {{ t("page.projectWork.decisionScope") }}: {{ event.payload.scope }}
                </p>
                <p v-if="event.payload.supersedes" class="text-sm">
                  {{ t("page.projectWork.replacesDecision") }} {{ events.find(previous => previous.id === event.payload.supersedes)?.payload.body || t('page.projectWork.earlierDecision') }}
                </p>
                <evidence-links
                  v-if="event.payload.evidence"
                  :model-value="event.payload.evidence"
                  :project-id="projectId"
                />
                <details v-if="event.payload.snapshot">
                  <summary>
                    {{
                      t("page.projectWork.version", { revision: event.payload.snapshot.revision })
                    }}
                    <document-markdown v-if="event.payload.reason" :body="event.payload.reason" format="aimd" />
                  </summary><work-snapshot :item="event.payload.snapshot" :members="members" :items="items" :project-id="projectId" />
                </details>
              </li>
            </ol>
            <n-button
              v-if="events.length < eventTotal"
              class="mt-3"
              @click="moreHistory"
            >
              {{ t("page.projectWork.more") }}
            </n-button>
          </section>
        </div>
      </n-spin>
      <template v-if="canWrite && !loading && (panel === 'details' || panel === 'activity')" #footer>
        <div class="w-full flex flex-wrap items-center justify-between gap-3" data-testid="work-editor-footer">
          <span class="text-sm text-gray-500">{{
            !revision ? t("page.projectWork.notCreated") : unsaved ? t("page.projectWork.unsaved") : t("page.projectWork.version", { revision })
          }}</span>
          <div v-if="panel === 'details' && !editing" class="flex flex-wrap gap-2">
            <n-button :disabled="busy" data-testid="work-edit" @click="editing = true; notice = ''">
              {{ t("common.edit") }}
            </n-button>
            <n-button type="primary" :disabled="busy" data-testid="work-follow" @click="switchPanel('follow')">
              {{ t("page.actions.follow") }}
            </n-button>
          </div>
          <div v-else-if="panel === 'details'" class="flex gap-2">
            <n-button v-if="revision" :disabled="busy" data-testid="work-cancel-edit" @click="cancelEdit">
              {{ t("common.cancel") }}
            </n-button>
            <n-button type="primary" :loading="busy" data-testid="work-save" @click="save">
              {{ t(revision ? "common.save" : "page.projectWork.newSave") }}
            </n-button>
          </div>
          <n-button v-else type="primary" :disabled="dirty || !activity.body.trim() || activity.body.length > 20000" :loading="busy" data-testid="work-activity-save" @click="postActivity">
            {{ t("page.projectWork.post") }}
          </n-button>
        </div>
      </template>
    </n-drawer-content>
  </n-drawer>
  <n-modal
    :show="Boolean(comparison)"
    preset="card"
    class="aira-dialog max-w-3xl"
    :title="t('page.projectWork.compare')"
    :aria-label="t('page.projectWork.compare')"
    @update:show="comparison = undefined"
  >
    <p>{{ t("page.projectWork.compareHint") }}</p>
    <work-snapshot v-if="comparison" :item="comparison" :members="members" :items="items" :project-id="projectId" class="max-h-50vh overflow-auto" />
    <n-button type="primary" @click="acceptComparison">
      {{
        t("page.projectWork.keepMine")
      }}
    </n-button>
  </n-modal>
  <n-modal
    v-model:show="showDocument"
    preset="card"
    class="aira-dialog max-w-xl"
    :title="t('page.projectWork.createDocument')"
    :aria-label="t('page.projectWork.createDocument')"
  >
    <p>{{ t("page.projectWork.documentHint") }}</p>
    <n-input v-model:value="documentTitle" :placeholder="form.title" />
    <n-button type="primary" class="mt-3" :loading="busy" @click="createPlan">
      {{
        t("page.projectWork.createDocument")
      }}
    </n-button>
  </n-modal>
</template>

<style scoped>
.issue-editor { overflow-wrap: anywhere; }
.issue-location, .issue-section { display: flex; align-items: center; gap: 7px; }
.issue-location svg, .issue-section svg { flex: none; width: 17px; height: 17px; }
.issue-section { border-top: 1px solid #e6ebf2; padding-top: 18px; color: #233654; font-size: 1rem; font-weight: 600; }
.issue-section svg { color: #246fc5; }
.issue-panels { display: flex; flex-wrap: wrap; border-bottom: 1px solid #e0e6ef; gap: 8px; }
.issue-panels :deep(.n-button) { padding: 0 10px 8px; min-height: 38px; white-space: normal; line-height: 1.25; }
.issue-panels [aria-pressed="true"] { color: #1262ca; box-shadow: inset 0 -2px #1677ff; border-radius: 0; font-weight: 600; }
.issue-editor fieldset label { display: block; min-width: 0; font-size: .94rem; color: #40516a; line-height: 1.7; }
.issue-editor fieldset label :deep(.n-input), .issue-editor fieldset label :deep(.n-select), .work-date { margin-top: 4px; }
.issue-editor fieldset > label :deep(.n-input), .work-date { border-radius: 7px; }
.work-links { border-top: 1px solid #e6ebf2; padding-top: 16px; }
@media (max-width: 760px) {
  .issue-drawer :deep(.n-drawer-header__close) {
    width: 44px;
    height: 44px;
    margin-block: -12px;
    margin-inline-end: -12px;
    flex-shrink: 0;
  }
}
@media (max-width: 480px) {
  .issue-panels { gap: 2px; }
  .issue-panels :deep(.n-button) { flex: 1 1 auto; height: auto; min-height: 44px; padding: 6px; }
  .issue-panels :deep(.n-button__content) { white-space: normal; text-align: center; }
}

@media (max-width: 480px) { .work-links :deep(.n-button) { min-height: 40px; } }
.work-date {
  display: block;
  width: 100%;
  min-width: 0;
  border: 1px solid #d1d5db;
  border-radius: 4px;
  padding: 7px 10px;
  background: white;
  color: inherit;
  box-sizing: border-box;
}
</style>
