<script setup lang="ts">
import type { TranscriptDraft } from "@/service/api/meeting-workspace"
import type { Meeting, MeetingActionDraft, MeetingAgenda, MeetingContent, MeetingMember, MeetingTab, PendingMaterial } from "@/service/api/meetings"
import type { ProjectPerson } from "@/service/api/project-people"
import type { ProjectWork } from "@/service/api/project-work"
import AimdWriting from "@/components/common/aimd-writing.vue"
import AiraActionButton from "@/components/common/aira-action-button.vue"
import { personOptions, usePersonUpdates } from "@/components/project/people"
import PeoplePicker from "@/components/project/people-picker.vue"
import { useConfirmDocumentChange } from "@/composables/useConfirmDocumentChange"
import { roomErrorKey } from "@/service/api/meeting-rooms"
import {
  agendaHistory,
  blankAgenda,
  getMeeting,
  linkMeetingWork,
  listMeetings,
  meetingContent,
  meetingMembers,
  saveMeeting,
  saveMeetingActions,
  saveMeetingWithActions,
  uploadMeetingAsset,
} from "@/service/api/meetings"
import { listProjectPeople } from "@/service/api/project-people"
import { listProjectWork } from "@/service/api/project-work"
import { researchDocumentHistory } from "@/service/api/research-documents"
import { useOrganizationModules } from "@/store/modules/organizationModules"
import { downloadAimd, importAimdBody } from "@/utils/aimdBody"
import { documentTimeZone, localDocumentDate } from "@/utils/documentBrowse"
import SnapshotBody from "@/views/research-documents/snapshot-body.vue"
import { useNow } from "@vueuse/core"
import ArrowLeftIcon from "~icons/tabler/arrow-left"
import CalendarIcon from "~icons/tabler/calendar-event"
import CalendarPlusIcon from "~icons/tabler/calendar-plus"
import CalendarTimeIcon from "~icons/tabler/calendar-time"
import FilterIcon from "~icons/tabler/filter"
import NotesIcon from "~icons/tabler/notes"
import EditIcon from "~icons/tabler/pencil"
import SearchIcon from "~icons/tabler/search"
import { useDialog } from "naive-ui"
import { useTemplateRef } from "vue"
import { useI18n } from "vue-i18n"
import { onBeforeRouteLeave, onBeforeRouteUpdate } from "vue-router"
import { useProjectInfoStore } from "../project-protocols/hooks/useProjectInfoStore"
import ActionBatch from "./action-batch.vue"
import { meetingHandoffKey, meetingNameKey, organizeMinutesKey, transcriptEditorKey } from "./aira-handoff"
import { bookingError, defaultBooking, localInput, nextStart } from "./booking/booking"
import BookingFields from "./booking/booking-fields.vue"
import { recordingPhase } from "./booking/recording"
import RecordingPrompt from "./booking/recording-prompt.vue"
import RecordingSources from "./booking/recording-sources.vue"
import { agendaText, followUp, setAgendaText } from "./continuity"
import FollowUps from "./follow-ups.vue"
import MeetingAgendaPanel from "./meeting-agenda.vue"
import MeetingAttendance from "./meeting-attendance.vue"
import { captureWriting, clickedCitation } from "./meeting-citations"
import MeetingDiscussion from "./meeting-discussion.vue"
import MeetingMaterials from "./meeting-materials.vue"
import MinutesDocumentTools from "./minutes-document-tools.vue"
import PreviousMeetingWork from "./previous-meeting-work.vue"
import ProjectMeetingReader from "./project-meeting-reader.vue"
import ProjectMeetingRow from "./project-meeting-row.vue"
import SourcePanel from "./source-panel.vue"
import SpeechCitationPicker from "./speech-citation-picker.vue"

const features = useOrganizationModules()
const { t, locale } = useI18n()
const dialog = useDialog()
const confirmChange = useConfirmDocumentChange()
const route = useRoute()
const router = useRouter()
const { projectInfo } = useProjectInfoStore()
const projectId = computed(() => projectInfo.value?.id)
const tab = ref<MeetingTab>("minutes")
const pending = ref<PendingMaterial[]>([])
const uploadFailed = ref(false)
const suggestedTasks = ref<string[]>([])
const items = ref<Meeting[]>([])
const total = ref(0)
const page = ref(1)
const q = ref("")
const appliedQuery = ref("")
const filtersOpen = ref(false)
const dateFrom = ref("")
const dateTo = ref("")
const participantFilter = ref<string | null>(null)
const projectPeople = ref<ProjectPerson[]>([])

const loading = ref(false)
const busy = ref(false)
const feishuReady = ref(false)
const error = ref("")
const notice = ref("")
const canCreate = ref(false)
const members = ref<MeetingMember[]>([])
usePersonUpdates(() => projectId.value, projectPeople)
const participantOptions = computed(() => personOptions(projectPeople.value, members.value))
const filterSummary = computed(() => [
  participantOptions.value.find(option => option.value === participantFilter.value)?.label,
  dateFrom.value && `${t("page.meetings.from")} ${dateFrom.value}`,
  dateTo.value && `${t("page.meetings.to")} ${dateTo.value}`,
].filter(Boolean).join(" · "))
const selected = ref<Meeting>()
function updateLinkedWork(item: ProjectWork) {
  const link = selected.value?.work?.find(row => row.item.id === item.id)
  if (!link)
    return
  link.item = item
  for (const { item: sibling } of selected.value?.work ?? []) {
    const ref = sibling.prerequisites?.find(parent => parent?.id === item.id)
    if (ref)
      Object.assign(ref, { state: item.state, title: item.title, assignee_name: item.assignee_name })
  }
}
const sourcePlayback = ref<InstanceType<typeof SourcePanel>>()
async function recordingLink(event: MouseEvent) {
  const target = clickedCitation(event)
  if (!target)
    return
  if (!selected.value?.can_read_sources) {
    window.$message?.info(t("page.meetingSpace.citationRestricted"))
    return
  }
  tab.value = "sources"
  await nextTick()
  await sourcePlayback.value?.locate(target)
}
const form = ref<MeetingContent>()
const selectedPeople = computed(() => form.value?.participants.map(p => p.person_id ? `person:${p.person_id}` : p.user_id ? `user:${p.user_id}` : null))
const saved = ref("")
const creationId = ref("")
const grantAttendees = ref(true)
const materialCount = computed(() => (selected.value?.assets?.length || 0) + (form.value?.agenda?.materials.filter(m => m.available !== false).length || 0))
const linksChanged = computed(() => !!selected.value && JSON.stringify(selected.value.agenda?.materials || []) !== JSON.stringify(form.value?.agenda?.materials || []))
const assetMembers = computed(() => {
  const content = form.value
  if (!content || content.visibility === "project" || (selected.value && !selected.value.can_manage))
    return members.value
  const allowed = new Set(content.access.map(a => a.user_id))
  if (!selected.value && grantAttendees.value) {
    for (const p of content.participants) {
      const uid = p.user_id || projectPeople.value.find(person => person.id === p.person_id)?.user_id
      if (uid && p.attendance !== "absent")
        allowed.add(uid)
    }
  }
  return members.value.filter(member => allowed.has(member.id))
})
const handoff = inject(meetingHandoffKey, null)
const meetingName = inject(meetingNameKey, null)
watchEffect((cleanup) => {
  if (!meetingName)
    return
  meetingName.value = form.value ? form.value.title.trim() || t("page.meetings.new") : ""
  cleanup(() => {
    meetingName.value = ""
  })
})
const initialActionTitles = ref<string[]>([])
const discussion = useTemplateRef("discussion")
const previous = ref<Meeting>()
const agendaHistoryRows = ref<Record<number, MeetingAgenda>>({})
const agendaError = ref("")
const tr = (key: string) => t(`page.meetingPlan.${key}`)
const invalidAgenda = computed(() => (form.value?.agenda?.body?.length || 0) > 200000 || (form.value?.agenda?.materials.length || 0) > 30)
let pendingTopic: { source: string, title?: string } | undefined
let loadTicket = 0
let uploadTarget = ""
async function openNext(text?: string) {
  const m = selected.value
  if (!m || !m.can_manage)
    return
  pendingTopic = text || m.next_meeting ? { source: m.id, title: text?.trim().split("\n")[0].slice(0, 255) } : undefined
  const query = m.next_meeting ? { meeting: m.next_meeting.id } : { meeting: "book", previous: m.id }
  if (await router.push({ name: "project-meetings", params: route.params, query }))
    pendingTopic = undefined
}
async function readOldAgenda(revision: number) {
  const id = selected.value?.id
  if (!id || agendaHistoryRows.value[revision])
    return
  try {
    const result = await agendaHistory(id, revision)
    if (selected.value?.id === id)
      agendaHistoryRows.value[revision] = result
  }
  catch {
    agendaError.value = tr("failed")
  }
}
const workOptions = ref<ProjectWork[]>([])
const workState = ref<"idle" | "loading" | "ready" | "error">("idle")
const workId = ref<string | null>(null)
const clock = useNow({ interval: 15000 })
const attendance = useTemplateRef<InstanceType<typeof MeetingAttendance>>("attendance")
const recordSources = useTemplateRef("recordSources")
const actualStart = ref("")
const localZone = documentTimeZone()
const phase = computed(() => {
  const m = selected.value
  return m?.can_manage ? recordingPhase(m.status, m.scheduled_at, m.booking?.ends_at, clock.value.getTime()) : null
})
function awaiting(item: Meeting) {
  return item.can_manage && recordingPhase(item.status, item.scheduled_at, item.confirmation_due_at, clock.value.getTime()) === "backfill"
}
type EditSection = "new" | "info" | "agenda" | "minutes" | "record"
const editSection = ref<EditSection>()
const editing = computed(() => !!editSection.value)
const editingInfo = computed(() => editSection.value === "new" || editSection.value === "info")
const recording = computed(() => editSection.value === "record")
const checkingAttendance = computed(() => recording.value || form.value?.status === "held")
const invalidStart = computed(() => recording.value && !(Date.parse(actualStart.value) <= clock.value.getTime()))
const cancelling = ref(false)
const sectionLabel = computed(() => {
  if (recording.value && phase.value)
    return tr(phase.value)
  return tr(editSection.value === "info" ? "editInfo" : editSection.value === "agenda" ? "editAgenda" : "editMinutes")
})
const editedStart = computed(() => recording.value && actualStart.value !== localInput(selected.value?.scheduled_at))
const pendingMaterials = computed(() => !!pending.value.length || linksChanged.value)
const transcriptEditor = inject(transcriptEditorKey, null)
watchEffect((cleanup) => {
  if (!transcriptEditor)
    return
  const meeting = selected.value
  const target = form.value
  if (!meeting?.can_manage || !meeting.can_edit || !meeting.can_read_sources || !target || editing.value || pendingMaterials.value)
    return
  const editor = {
    id: meeting.id,
    apply(draft: TranscriptDraft) {
      if (selected.value !== meeting || form.value !== target || editing.value || busy.value)
        return false
      target.body = draft.body
      suggestedTasks.value = draft.actions
      editSection.value = "minutes"
      return true
    },
  }
  transcriptEditor.value = editor
  cleanup(() => {
    if (transcriptEditor.value === editor)
      transcriptEditor.value = undefined
  })
})
const actionDirty = ref(false)
const privateDirty = ref(false)
const linkedItems = useTemplateRef("linkedItems")
const draftActions = ref<MeetingActionDraft[]>([])
const discussionIds = ref<string[]>([])
let batchRequestId = crypto.randomUUID()
const draftMeeting = computed<Meeting | undefined>(() => form.value && projectId.value && !selected.value
  ? {
      ...form.value,
      id: creationId.value,
      project_id: projectId.value,
      revision: 1,
      created_at: "",
      updated_at: "",
      lab_id: "",
      can_read_sources: false,
      can_manage: true,
      can_edit: true,
      can_comment: true,
      can_create_work: true,
    }
  : undefined)
const projectPersonToAdd = ref<string | string[] | null>(null)
const externalName = ref("")
const externalOrganization = ref("")
const participantToAdd = ref<string | null>(null)
const grantToAdd = ref<string | null>(null)
const history = ref<{ revision: number, change_summary: string, snapshot: { body?: string } }[]>([])
const showHistory = ref(false)
let sequence = 0
const editable = computed(() => !selected.value || selected.value.can_edit)
const minutesInput = ref<InstanceType<typeof AimdWriting>>()
const agendaInput = ref<InstanceType<typeof MeetingAgendaPanel>>()
function flushVisual() {
  minutesInput.value?.flush()
  agendaInput.value?.flush()
}
async function importMinutes(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ""
  const content = form.value
  if (!file || !content || !editable.value)
    return
  flushVisual()
  const previous = content.body
  const body = await importAimdBody(file)
  if (body === undefined) {
    error.value = t("page.meetingSpace.invalidFile")
    return
  }
  if (previous && !(await confirmChange(t("page.meetingSpace.replace"))))
    return
  if (content === form.value && previous === content.body && editable.value) {
    content.body = body
    error.value = ""
  }
}
function exportMinutes(meeting: Meeting) {
  downloadAimd(meeting)
}
const organize = inject(organizeMinutesKey, null)
const actionBatch = useTemplateRef("actionBatch")
let pendingBooking: Pick<MeetingContent, 'booking' | 'scheduled_at'> | undefined
function toggleBooking() {
  const m = form.value
  if (!m || m.status !== "planned" || selected.value?.booking)
    return
  if (m.booking) {
    pendingBooking = { booking: m.booking, scheduled_at: m.scheduled_at }
    m.scheduled_at = null
    m.booking = undefined
  }
  else {
    if (pendingBooking && !m.scheduled_at) {
      Object.assign(m, pendingBooking)
      return
    }
    m.scheduled_at ||= nextStart()
    m.booking = defaultBooking(m.scheduled_at)
  }
}
function takeTopic(source?: string) {
  const draft = pendingTopic
  pendingTopic = undefined
  if (!draft || !source || draft.source !== source || !form.value?.agenda)
    return
  if (!editable.value || form.value.status !== "planned") {
    error.value = tr("cannotAdd")
    return
  }
  if (selected.value)
    editSection.value = draft.title ? "agenda" : "info"
  tab.value = "agenda"
  if (draft.title) {
    const agenda = form.value.agenda
    setAgendaText(agenda, [agendaText(agenda, tr("minutes")), `- ${draft.title}`].filter(Boolean).join("\n\n"))
  }
  void nextTick(() => document.querySelector('[data-testid="meeting-agenda"]')?.scrollIntoView({ block: "center" }))
}
async function fromComment(text: string) {
  linkedItems.value?.openProject()
  await nextTick()
  if (!actionBatch.value?.fromComment(text))
    error.value = tr("cannotAdd")
  document.querySelector('[data-testid="meeting-work"]')?.scrollIntoView({ block: "start" })
}
function organizeMinutes(trigger: HTMLElement) {
  flushVisual()
  const source = form.value
  if (!source || !editing.value || !editable.value || !organize)
    return
  const { title, body } = source
  const id = selected.value?.id || creationId.value
  const notes = [t("page.airaActions.minutesPrompt"), title, body].filter(Boolean).join("\n\n")
  organize.open({
    prompt: notes,
    apply(proposal) {
      flushVisual()
      if (!editing.value || !editable.value || busy.value || form.value !== source || (selected.value?.id || creationId.value) !== id || source.title !== title || source.body !== body)
        return false
      const actions = proposal.actions.filter(Boolean)
      const staged = actionBatch.value?.appendSuggestions(actions)
      if (staged && actions.length)
        linkedItems.value?.openProject()
      const actionText = !staged && actions.length ? `\n\n${t("page.meetings.actions")}\n${actions.map(action => `- ${action}`).join("\n")}` : ""
      source.body = proposal.body + actionText
      if (!source.title.trim())
        source.title = proposal.title
      return true
    },
  }, trigger)
}
const dirty = computed(
  () => !!attendance.value?.pendingGuest || editedStart.value || pending.value.length > 0 || (!!form.value && JSON.stringify(form.value) !== saved.value),
)
const manageable = computed(() => !selected.value || selected.value.can_manage)
const memberOptions = computed(() =>
  members.value.map(m => ({ value: m.id, label: `${m.name || m.username} (${m.username})` })),
)
const statusOptions = computed(() =>
  ["held", "planned", "cancelled"].map(value => ({ value, label: t(`page.meetings.${value}`) })),
)
const accessOptions = computed(() =>
  ["project", "selected"].map(value => ({ value, label: t(`page.meetings.visibility.${value}`) })),
)
const roleOptions = computed(() =>
  ["viewer", "commenter", "editor"].map(value => ({
    value,
    label: t(`page.meetings.roles.${value}`),
  })),
)
const attendanceOptions = computed(() =>
  ["attended", "invited", "absent", "unknown"].map(value => ({
    value,
    label: t(`page.meetings.attendance.${value}`),
  })),
)
function message(e: unknown) {
  const detail = (e as { response?: { data?: { detail?: unknown } } }).response?.data?.detail
  if (typeof detail === "string" && detail.startsWith("Dependencies "))
    return t("page.projectWork.dependsInvalid")
  const key = roomErrorKey(e)
  if (key)
    return t(`page.booking.${key}`)
  const status = (e as { response?: { status?: number } })?.response?.status
  if (status === 409)
    return t("page.meetings.conflict")
  if (status === 403 || status === 404)
    return t("page.meetings.unavailable")
  if (status === 422)
    return t("page.meetings.invalid")
  return t("page.meetings.failed")
}
function accept(m: Meeting) {
  selected.value = m
  pendingBooking = undefined
  form.value = meetingContent(m)
  saved.value = JSON.stringify(form.value)
}
function dateValue(value: string | null, precision: "date" | "datetime") {
  if (!value)
    return ""
  const d = new Date(value)
  if (precision === "date")
    return localDocumentDate(d)
  return `${localDocumentDate(d)}T${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`
}
function setTime(key: "occurred_at" | "scheduled_at", value: string) {
  if (!form.value)
    return
  const d = new Date(value.length === 10 ? `${value}T00:00:00` : value)
  form.value[key] = value && Number.isFinite(d.getTime()) ? d.toISOString() : null
  form.value.time_zone = documentTimeZone()
}
function filterList() {
  if (page.value === 1)
    void loadList()
  else
    page.value = 1
}
function searchMeetings(value = q.value) {
  appliedQuery.value = value.trim()
  filterList()
}
function resetMeetingSearch() {
  q.value = ""
  appliedQuery.value = ""
  clearMeetingFilters()
}
function clearMeetingFilters() {
  participantFilter.value = null
  dateFrom.value = ""
  dateTo.value = ""
  filterList()
}
async function loadList() {
  if (!projectId.value)
    return
  const ticket = ++sequence
  loading.value = true
  error.value = ""
  try {
    const data = await listMeetings({
      project_id: projectId.value,
      q: appliedQuery.value,
      participant_id: participantFilter.value?.startsWith("user:") ? participantFilter.value.slice(5) : undefined,
      person_id: participantFilter.value?.startsWith("person:") ? participantFilter.value.slice(7) : undefined,
      date_from: dateFrom.value || undefined,
      date_to: dateTo.value || undefined,
      time_zone: documentTimeZone(),
      page: page.value,
    })
    if (ticket !== sequence)
      return
    items.value = data.items
    total.value = data.total
    canCreate.value = data.can_write
  }
  catch (e) {
    if (ticket === sequence)
      error.value = message(e)
  }
  finally {
    if (ticket === sequence)
      loading.value = false
  }
}
async function loadSelected() {
  const ticket = ++loadTicket
  busy.value = false
  if (!projectId.value)
    return
  const id = typeof route.query.meeting === "string" ? route.query.meeting : ""
  error.value = ""
  notice.value = ""
  history.value = []
  showHistory.value = false
  selected.value = undefined
  if (uploadTarget !== id) {
    pending.value = []
    uploadFailed.value = false
  }
  uploadTarget = ""
  tab.value = "minutes"
  suggestedTasks.value = []
  form.value = undefined
  pendingBooking = undefined
  previous.value = undefined
  agendaHistoryRows.value = {}
  agendaError.value = ""
  workId.value = null
  workOptions.value = []
  workState.value = "idle"
  editSection.value = undefined
  cancelling.value = false
  actionDirty.value = false
  privateDirty.value = false
  draftActions.value = []
  discussionIds.value = []
  batchRequestId = crypto.randomUUID()
  initialActionTitles.value = []
  if (!id)
    return
  if (id === "new" || id === "book") {
    const bookingStart = id === "book" ? nextStart() : null
    editSection.value = "new"
    grantAttendees.value = true
    creationId.value = crypto.randomUUID()
    form.value = {
      title: "",
      agenda: blankAgenda(),
      body: bookingStart ? "" : t("page.meetings.template"),
      body_format: "aimd",
      status: bookingStart ? "planned" : "held",
      booking: bookingStart ? defaultBooking(bookingStart) : undefined,
      occurred_at: bookingStart ? null : new Date(`${localDocumentDate()}T00:00:00`).toISOString(),
      scheduled_at: bookingStart,
      time_precision: bookingStart ? "datetime" : "date",
      time_zone: documentTimeZone(),
      visibility: "selected",
      participants: [],
      access: [],
    }
    saved.value = JSON.stringify(form.value)
    if (bookingStart && typeof route.query.previous === "string") {
      busy.value = true
      try {
        const source = await getMeeting(route.query.previous)
        if (ticket !== loadTicket)
          return
        if (source.project_id !== projectId.value || !source.can_manage || source.next_meeting || source.status !== "held")
          throw new Error(tr("cannotAdd"))
        previous.value = source
        form.value = followUp(source, form.value)
        grantAttendees.value = false
        takeTopic(source.id)
      }
      catch {
        if (ticket === loadTicket) {
          form.value = undefined
          error.value = tr("cannotAdd")
        }
      }
      finally {
        if (ticket === loadTicket)
          busy.value = false
      }
      return
    }
    if (route.query.draft) {
      const seed = handoff?.value
      if (seed?.projectId === projectId.value && seed.key === route.query.draft) {
        const proposal = seed.proposal
        form.value.title = proposal.title
        if (proposal.kind === "agenda") {
          form.value.agenda = { ...blankAgenda(), body: proposal.body }
        }
        else {
          form.value.body = proposal.body
          setTime("occurred_at", proposal.occurred_on || "")
          initialActionTitles.value = [...proposal.actions]
        }
      }
      else {
        form.value = undefined
        error.value = t("page.projectAira.expired")
      }
    }
    return
  }
  busy.value = true
  try {
    const m = await getMeeting(id)
    if (ticket !== loadTicket)
      return
    if (m.project_id !== projectId.value)
      throw new Error(t("page.meetings.failed"))
    if (m.previous_meeting && m.can_edit && m.status === "planned") {
      const prev = await getMeeting(m.previous_meeting.id).catch(() => undefined)
      if (ticket !== loadTicket)
        return
      if (prev?.project_id === m.project_id)
        previous.value = prev
    }
    accept(m)
    tab.value = (route.query.tab === "materials" && (m.can_edit || materialCount.value)) || pending.value.length
      ? "materials"
      : m.status === "planned" ? "agenda" : !m.body.trim() && m.has_sources && m.can_read_sources ? "sources" : "minutes"
    takeTopic(m.previous_meeting?.id)
    if (route.query.tab === "record") {
      // Consume the shortcut once. Reloading after a cancellation opens the reader.
      await router.replace({ name: "project-meetings", params: route.params, query: { ...route.query, tab: undefined } })
      if (ticket === loadTicket && !editing.value && phase.value === "backfill")
        beginRecording()
    }
  }
  catch (e) {
    if (ticket === loadTicket)
      error.value = message(e)
  }
  finally {
    if (ticket === loadTicket)
      busy.value = false
  }
}
async function sendPending(meeting: Meeting) {
  uploadFailed.value = false
  for (const item of [...pending.value]) {
    try {
      const result = await uploadMeetingAsset(meeting, item)
      if (selected.value?.id !== meeting.id)
        return
      const assets = selected.value.assets ||= []
      if (result.linked && !assets.some(asset => asset.id === result.id))
        assets.push(result)
      pending.value = pending.value.filter(row => row.id !== item.id)
    }
    catch {
      uploadFailed.value = true
    }
  }
}
function removeAsset(id: string) {
  if (selected.value)
    selected.value.assets = selected.value.assets?.filter(m => m.id !== id)
}
async function sendFiles() {
  if (busy.value || !selected.value)
    return
  busy.value = true
  try {
    await sendPending(selected.value)
    if (!uploadFailed.value)
      window.$message?.success(tr("attached"))
  }
  finally {
    busy.value = false
  }
}
function startEditing(section: "info" | "minutes" | "agenda") {
  if (busy.value || editing.value || !editable.value)
    return
  if (pendingMaterials.value) {
    tab.value = "materials"
    window.$message?.info(tr("finishMaterials"))
    return
  }
  notice.value = ""
  cancelling.value = false
  editSection.value = section
}
function beginRecording() {
  if (sourcePlayback.value?.busy || sourcePlayback.value?.editing || !phase.value || !selected.value?.can_manage || !form.value || discussionIds.value.length)
    return
  if (pendingMaterials.value) {
    tab.value = "materials"
    window.$message?.info(tr("finishMaterials"))
    return
  }
  notice.value = ""
  actualStart.value = localInput(selected.value.scheduled_at)
  editSection.value = "record"
}
function cancelBooking() {
  startEditing("info")
  if (editSection.value === "info" && form.value) {
    cancelling.value = true
    form.value.status = "cancelled"
  }
}
function startWriting() {
  startEditing(tab.value === "agenda" ? "agenda" : "minutes")
}
async function draftFromSource(body: string, tasks: string[]) {
  flushVisual()
  const target = form.value
  if (!target || busy.value)
    return
  const previous = target.body
  if (previous.trim() && !await confirmChange(t("page.meetingSpace.replace")))
    return
  flushVisual()
  if (form.value !== target || target.body !== previous || busy.value)
    return
  if (!recording.value)
    startEditing("minutes")
  if (editSection.value === "minutes" || recording.value) {
    target.body = body
    suggestedTasks.value = tasks
  }
}
function resetLinks() {
  if (selected.value && form.value)
    form.value.agenda = meetingContent(selected.value).agenda
}
async function save(keepPlanned = false) {
  flushVisual()
  if (!form.value || !projectId.value || busy.value || attendance.value?.pendingGuest || recordSources.value?.busy || recordSources.value?.editing || invalidStart.value)
    return
  busy.value = true
  error.value = ""
  notice.value = ""
  try {
    let content = form.value
    if (recording.value && !keepPlanned) {
      if (!selected.value?.can_manage || selected.value.status !== "planned")
        return
      content = {
        ...content,
        status: "held",
        time_precision: "datetime",
        occurred_at: editedStart.value ? new Date(actualStart.value).toISOString() : selected.value.scheduled_at,
      }
    }
    if (!selected.value && grantAttendees.value && content.visibility === "selected") {
      const access = [...content.access]
      for (const person of content.participants) {
        const uid = person.user_id || projectPeople.value.find(p => p.id === person.person_id)?.user_id
        if (uid && person.attendance !== "absent" && members.value.some(m => m.id === uid) && !access.some(grant => grant.user_id === uid))
          access.push({ user_id: uid, role: "viewer" })
      }
      content = { ...content, access }
    }
    const result = !selected.value && (draftActions.value.length || discussionIds.value.length)
      ? await saveMeetingWithActions(creationId.value, projectId.value, content, batchRequestId, draftActions.value, discussionIds.value)
      : await saveMeeting(
        selected.value?.id || creationId.value,
        projectId.value,
        content,
        selected.value?.revision,
      )
    const creating = !selected.value
    const wroteMinutes = !!result.body.trim() && (editSection.value === "minutes" || !selected.value?.body.trim())
    accept(result)
    discussionIds.value = []
    if (creating) {
      draftActions.value = []
      actionDirty.value = false
    }
    if (pending.value.length)
      await sendPending(result)
    if (pending.value.length)
      tab.value = "materials"
    else if (recording.value || (result.status === "held" && wroteMinutes))
      tab.value = "minutes"
    else if (!creating && result.status === "planned" && !result.body.trim() && tab.value === "minutes")
      tab.value = "agenda"
    editSection.value = undefined
    notice.value = pending.value.length ? "" : t("page.meetings.saved")
    if (pending.value.length)
      window.$message?.warning(tr("inlineError"))
    if (["new", "book"].includes(String(route.query.meeting))) {
      uploadTarget = result.id
      await router.replace({
        name: "project-meetings",
        params: route.params,
        query: { meeting: result.id },
      })
    }
    if (handoff)
      handoff.value = null
    await loadList()
  }
  catch (e) {
    error.value = message(e)
  }
  finally {
    busy.value = false
  }
}
function addParticipant() {
  const member = members.value.find(m => m.id === participantToAdd.value)
  if (member && form.value && !form.value.participants.some(p => p.user_id === member.id)) {
    form.value.participants.push({
      user_id: member.id,
      name: member.name || member.username,
      organization: "",
      attendance: (recording.value || form.value.status === "held") ? "attended" : "invited",
    })
  }
  participantToAdd.value = null
}
function addExternal() {
  if (form.value && externalName.value.trim()) {
    form.value.participants.push({
      user_id: null,
      name: externalName.value.trim(),
      organization: externalOrganization.value.trim(),
      attendance: form.value.status === "held" ? "attended" : "invited",
    })
  }
  externalName.value = ""
  externalOrganization.value = ""
}
function addGrant() {
  if (
    form.value
    && grantToAdd.value
    && !form.value.access.some(g => g.user_id === grantToAdd.value)
  ) {
    form.value.access.push({ user_id: grantToAdd.value, role: "viewer" })
  }
  grantToAdd.value = null
}
async function saveDiscussion() {
  if (!selected.value || !discussionIds.value.length || busy.value)
    return
  busy.value = true
  error.value = ""
  try {
    selected.value = await saveMeetingActions(selected.value.id, batchRequestId, selected.value.revision, [], discussionIds.value)
    discussionIds.value = []
    batchRequestId = crypto.randomUUID()
    linkedItems.value?.close()
    notice.value = t("page.meetings.discussionSaved")
  }
  catch (e) {
    error.value = message(e)
  }
  finally {
    busy.value = false
  }
}
async function loadWorkOptions() {
  const meeting = selected.value
  if (!meeting?.can_comment || workState.value === "loading")
    return
  workState.value = "loading"
  try {
    const result = await listProjectWork({ project_id: meeting.project_id, page_size: 100 })
    if (selected.value?.id === meeting.id) {
      workOptions.value = result.items
      workState.value = "ready"
    }
  }
  catch {
    if (selected.value?.id === meeting.id)
      workState.value = "error"
  }
}
async function linkWork() {
  if (!selected.value || !workId.value)
    return
  busy.value = true
  error.value = ""
  try {
    selected.value = await linkMeetingWork(selected.value.id, workId.value, selected.value.revision)
    linkedItems.value?.close()
    workId.value = null
  }
  catch (e) {
    error.value = message(e)
  }
  finally {
    busy.value = false
  }
}
function addProjectParticipant(value = projectPersonToAdd.value) {
  if (!form.value || typeof value !== "string" || !projectId.value)
    return
  if (value.startsWith("user:")) {
    participantToAdd.value = value.slice(5)
    addParticipant()
  }
  else {
    const person = projectPeople.value.find(p => p.id === value.slice(7))
    if (person && !form.value.participants.some(p => p.person_id === person.id)) {
      form.value.participants.push({ user_id: null, person_id: person.id, name: person.display_name || person.name, organization: person.organization, attendance: (recording.value || form.value.status === "held") ? "attended" : "invited" })
    }
  }
  projectPersonToAdd.value = null
}
async function cancelEditing() {
  if (!busy.value && await guard(true)) {
    if (editSection.value === "minutes" || recording.value)
      suggestedTasks.value = []
    error.value = ""
    if (selected.value)
      accept(selected.value)
    editSection.value = undefined
  }
}
async function loadHistory() {
  if (!selected.value)
    return
  try {
    history.value = (await researchDocumentHistory(selected.value.id)).items as typeof history.value
    showHistory.value = true
  }
  catch (e) {
    error.value = message(e)
  }
}
async function guard(sectionOnly = false) {
  flushVisual()
  if ((busy.value && (recording.value || pending.value.length)) || recordSources.value?.busy)
    return false
  if (!dirty.value && !recordSources.value?.editing && (sectionOnly || (!actionDirty.value && !privateDirty.value && !discussionIds.value.length && !discussion.value?.dirty)))
    return true
  return new Promise<boolean>((resolve) => {
    dialog.warning({
      title: t("page.meetings.unsaved"),
      content: sectionOnly ? tr("discardSection") : t("page.meetings.unsavedLeave"),
      positiveText: sectionOnly ? tr("discardChanges") : t("page.researchDocuments.confirm"),
      negativeText: sectionOnly ? tr("keepEditing") : t("common.cancel"),
      onPositiveClick: () => resolve(true),
      onNegativeClick: () => resolve(false),
      onClose: () => resolve(false),
      onMaskClick: () => resolve(false),
    })
  })
}
async function reload() {
  if (await guard())
    await loadSelected()
}

onBeforeRouteLeave(() => guard())
onBeforeRouteUpdate((to, from) => (!!uploadTarget && to.query.meeting === uploadTarget) || (to.query.meeting === from.query.meeting && to.query.draft === from.query.draft && to.query.previous === from.query.previous) || guard())
function beforeUnload(e: BeforeUnloadEvent) {
  flushVisual()
  if (dirty.value || recordSources.value?.editing || recordSources.value?.busy || actionDirty.value || privateDirty.value || discussionIds.value.length || discussion.value?.dirty) {
    e.preventDefault()
    e.returnValue = ""
  }
}
onMounted(() => window.addEventListener("beforeunload", beforeUnload))
onBeforeUnmount(() => {
  sequence++
  window.removeEventListener("beforeunload", beforeUnload)
})
watch(
  projectId,
  async (id, _, cleanup) => {
    let active = true
    cleanup(() => {
      active = false
    })
    members.value = []
    projectPeople.value = []
    projectPersonToAdd.value = null
    if (!id)
      return
    try {
      const [accounts, directory] = await Promise.all([meetingMembers(id), listProjectPeople(id)])
      if (!active)
        return
      members.value = accounts.members
      projectPeople.value = directory.people
      await loadList()
      if (active)
        await loadSelected()
    }
    catch (e) {
      if (active)
        error.value = message(e)
    }
  },
  { immediate: true },
)
watch([() => route.query.meeting, () => route.query.draft, () => route.query.previous], loadSelected)
watch(page, loadList)
</script>

<template>
  <section class="min-w-0 space-y-5" :class="{ 'reading-page': !!selected }" data-testid="meetings-page">
    <header class="flex flex-wrap items-center justify-between gap-3" :class="{ 'meeting-list-heading': !form }">
      <h1 v-if="!selected" class="aira-type-page-title">
        {{ !selected && form?.booking ? t("page.booking.schedule") : t("page.meetings.title") }}
      </h1>
      <router-link
        v-if="!form && projectId" class="timeline-link"
        :to="{ name: 'my-work', query: { view: 'meetings', scope: 'visible', project: projectId, period: 'past' } }"
        :title="t('page.meetingSpace.linkedTimeline')"
      >
        <calendar-time-icon aria-hidden="true" />{{ t("page.myWork.meetings") }}
      </router-link>
      <div v-if="!form && canCreate" class="meeting-list-actions">
        <n-button type="primary" data-testid="meeting-book" @click="router.push({ name: 'project-meetings', params: route.params, query: { meeting: 'book' } })">
          <template #icon>
            <calendar-plus-icon aria-hidden="true" />
          </template>
          {{ t("page.booking.schedule") }}
        </n-button>
        <n-button
          data-testid="meeting-new"
          @click="
            router.push({
              name: 'project-meetings',
              params: route.params,
              query: { ...route.query, meeting: 'new' },
            })
          "
        >
          <template #icon>
            <notes-icon aria-hidden="true" />
          </template>
          {{ t("page.booking.record") }}
        </n-button>
      </div>
      <n-button
        v-if="form"
        text
        @click="
          router.push({
            name: 'project-meetings',
            params: route.params,
            query: { ...route.query, meeting: undefined, draft: undefined, actions: undefined, tab: undefined },
          })
        "
      >
        <template #icon>
          <arrow-left-icon />
        </template>
        {{ t("page.meetings.back") }}
      </n-button>
      <router-link v-if="selected?.previous_meeting" class="chain-link" :to="{ name: 'project-meetings', params: route.params, query: { meeting: selected.previous_meeting.id } }">
        <icon-tabler-arrow-back-up />{{ tr('previous') }} · {{ selected.previous_meeting.title }}
      </router-link>
    </header>
    <n-alert v-if="error" type="error" role="alert" data-testid="meeting-error">
      {{ error }}
      <n-button v-if="selected" size="small" @click="reload()">
        {{ t("page.meetings.reload") }}
      </n-button>
    </n-alert>
    <n-alert v-if="notice" type="success" role="status" :data-testid="!editing && notice === t('page.meetings.saved') ? 'meeting-save-state' : undefined">
      {{ notice }}
    </n-alert>
    <div v-if="!form" class="meeting-list-panel">
      <div class="meeting-filters">
        <form class="meeting-search-row" role="search" @submit.prevent="searchMeetings()">
          <n-input
            v-model:value="q" clearable size="small" data-testid="meeting-search"
            :placeholder="t('page.meetings.search')" :input-props="{ 'aria-label': t('page.meetings.search') }"
            @clear="searchMeetings('')"
          >
            <template #suffix>
              <button type="submit" class="meeting-search-submit" :aria-label="t('common.search')">
                <n-icon :component="SearchIcon" :size="16" />
              </button>
            </template>
          </n-input>
          <n-button
            size="small" :type="filterSummary ? 'primary' : 'default'" :ghost="Boolean(filterSummary)"
            :aria-expanded="filtersOpen" aria-controls="meeting-filter-fields"
            data-testid="meeting-filters-toggle" @click="filtersOpen = !filtersOpen"
          >
            <template #icon>
              <n-icon :component="FilterIcon" />
            </template>
            {{ t("page.documentUx.filters") }}
          </n-button>
        </form>
        <div v-show="filtersOpen" id="meeting-filter-fields" class="meeting-filter-fields">
          <label>{{ t("page.meetings.participant") }}
            <n-select v-model:value="participantFilter" size="small" :options="participantOptions" clearable filterable @update:value="filterList" />
          </label>
          <label>{{ t("page.meetings.from") }}<input v-model="dateFrom" type="date" :max="dateTo || undefined" class="meeting-date" @change="filterList"></label>
          <label>{{ t("page.meetings.to") }}<input v-model="dateTo" type="date" :min="dateFrom || undefined" class="meeting-date" @change="filterList"></label>
        </div>
        <div v-if="filterSummary" class="flex flex-wrap items-center gap-2 text-sm" data-testid="meeting-filter-summary">
          <span>{{ filterSummary }}</span>
          <n-button text size="small" @click="clearMeetingFilters">
            {{ t("page.documentUx.clearFilters") }}
          </n-button>
        </div>
      </div>
      <n-spin :show="loading">
        <ul v-if="items.length" class="m-0 list-none p-0">
          <project-meeting-row v-for="item in items" :key="item.id" :meeting="item" :awaiting="awaiting(item)" />
        </ul>
        <div v-else-if="!loading && !error && projectId" class="meeting-empty" role="status">
          <calendar-icon aria-hidden="true" />
          <template v-if="appliedQuery || filterSummary">
            <span>{{ t("page.myWork.emptyMeetings") }}</span>
            <n-button text type="primary" @click="resetMeetingSearch">
              {{ t("page.documentUx.resetSearch") }}
            </n-button>
          </template>
          <span v-else>{{ t("page.meetings.empty") }}</span>
        </div>
      </n-spin>
      <n-pagination v-if="total > 20" v-model:page="page" class="meeting-pages" :item-count="total" :page-size="20" :page-slot="5" />
    </div>
    <template v-else>
      <div class="meeting-layout space-y-5" :class="{ 'with-rail': !!selected }">
        <div class="meeting-main min-w-0 space-y-5">
          <template v-if="selected && editSection !== 'info'">
            <project-meeting-reader
              :key="selected.id" :recording="recording" v-model:tab="tab" :editing="editing" :meeting="selected" :awaiting="phase === 'backfill'" :count="materialCount" :disabled="busy || !!discussionIds.length" @write="startWriting"
              @download="exportMinutes(selected)" @history="loadHistory" @citation="recordingLink"
            >
              <template #record>
                <recording-prompt v-if="phase" :phase="phase" :disabled="busy || !!discussionIds.length || sourcePlayback?.busy || sourcePlayback?.editing" @record="beginRecording" @reschedule="startEditing('info')" @cancel-booking="cancelBooking" />
              </template>
              <template #edit>
                <n-button v-if="editable && !editing" size="small" :disabled="busy || !!discussionIds.length" data-testid="meeting-edit" @click="startEditing('info')">
                  <template #icon>
                    <edit-icon />
                  </template>{{ tr("editInfo") }}
                </n-button>
              </template>
              <template #agenda>
                <meeting-agenda-panel v-if="form.agenda" v-model="form.agenda" :project-id="selected.project_id">
                  <template #empty>
                    <div class="flex flex-wrap items-center gap-3 text-gray-500">
                      {{ tr("noAgenda") }}
                      <n-button v-if="editable" text type="primary" :disabled="busy || !!discussionIds.length" @click="startWriting">{{ tr("writeAgenda") }}</n-button>
                    </div>
                  </template>
                  <template v-if="materialCount || editable" #assets>
                    <button type="button" class="material-shortcut" @click="tab = 'materials'">
                      <icon-tabler-paperclip />{{ materialCount ? tr('openFiles') : tr('addAsset') }}<span v-if="materialCount">{{ materialCount }}</span><icon-tabler-chevron-right />
                    </button>
                  </template>
                </meeting-agenda-panel>
              </template>
              <template #materials>
                <meeting-materials v-if="form.agenda" v-model="form.agenda" v-model:pending="pending" :project-id="selected.project_id" :meeting="selected" :members="assetMembers" :busy="busy" :failed="uploadFailed" :changed="linksChanged" @unlink="removeAsset" @upload="sendFiles" @save-links="save" @reset-links="resetLinks" />
              </template>
              <template #sources>
                <keep-alive>
                  <source-panel
                    v-if="selected.can_read_sources && tab === 'sources'" :id="selected.id" ref="sourcePlayback" :key="selected.id" :manage="selected.can_manage"
                    @draft="draftFromSource"
                  />
                </keep-alive>
              </template>
            </project-meeting-reader>
          </template>
          <div
            v-if="editing"
            class="meeting-save-bar flex flex-wrap items-center justify-between gap-3 border rounded-lg bg-white p-3"
          >
            <div class="save-state">
              <strong v-if="selected">{{ sectionLabel }}</strong>
              <span v-if="attendance?.pendingGuest" role="status">{{ tr("finishGuest") }}</span>
              <span v-else-if="!selected || busy || dirty" role="status" data-testid="meeting-save-state">{{
                busy
                  ? t("page.meetings.saving")
                  : dirty || discussionIds.length
                    ? t("page.meetings.unsaved")
                    : selected
                      ? t("page.meetings.saved")
                      : t("page.meetings.newDraft")
              }}</span>
            </div>
            <div class="save-buttons">
              <n-button v-if="selected" :disabled="busy || recordSources?.busy" data-testid="meeting-cancel" @click="cancelEditing">
                {{ t("common.cancel") }}
              </n-button>
              <n-button v-if="recording && phase === 'recordNow' && !editedStart && form.body !== selected?.body" :disabled="busy || attendance?.pendingGuest || recordSources?.busy || recordSources?.editing" @click="save(true)">
                {{ tr("saveNotes") }}
              </n-button>
              <n-button
                v-if="editable && editing"
                type="primary"
                :loading="busy"
                :disabled="busy || attendance?.pendingGuest || invalidStart || recordSources?.busy || recordSources?.editing || !form.title.trim() || form.body.length > 200000 || invalidAgenda || (editingInfo && !selected?.booking && form.booking?.mode === 'feishu' && !feishuReady) || !!(editingInfo && form.booking && bookingError(form.booking, form.scheduled_at)) || (form.status === 'held' && !form.occurred_at) || (!dirty && !!selected && !recording)"
                data-testid="meeting-save"
                @click="save()"
              >
                {{ recording ? tr("saveHeld") : cancelling && form.status === 'cancelled' ? tr("saveCancelled") : !selected && form.booking ? t("page.booking.confirm") : t("common.save") }}
              </n-button>
            </div>
          </div>
          <template v-if="editingInfo">
            <label class="block">{{ t("page.meetings.subject")
            }}<n-input v-model:value="form.title" :readonly="!editable" data-testid="meeting-title" /></label>
            <div class="grid gap-4 sm:grid-cols-3">
              <label v-if="selected || (!form.booking && !previous)">{{ t("page.meetings.status")
              }}<n-select
                v-model:value="form.status"
                :options="statusOptions"
                :disabled="!editable"
                data-testid="meeting-status"
              /></label>
              <label v-if="form.status === 'held'">{{ t("page.meetings.actualTime")
              }}<input
                :value="dateValue(form.occurred_at, form.time_precision)"
                :type="form.time_precision === 'date' ? 'date' : 'datetime-local'"
                :disabled="!editable"
                class="meeting-date"
                data-testid="meeting-date"
                @change="setTime('occurred_at', ($event.target as HTMLInputElement).value)"
              ></label>
              <label v-else-if="!form.booking">{{ t("page.meetings.scheduledTime")
              }}<input
                :value="dateValue(form.scheduled_at, 'datetime')"
                type="datetime-local"
                :disabled="!editable"
                class="meeting-date"
                @change="setTime('scheduled_at', ($event.target as HTMLInputElement).value)"
              ></label>
              <n-checkbox
                v-if="form.status === 'held'"
                :checked="form.time_precision === 'datetime'"
                :disabled="!editable"
                @update:checked="form.time_precision = $event ? 'datetime' : 'date'"
              >
                {{ t("page.meetings.exactTime") }}
              </n-checkbox>
            </div>
            <n-button v-if="form.status === 'planned' && !selected?.booking && manageable && (previous || selected)" text type="primary" data-testid="toggle-booking" @click="toggleBooking">
              {{ tr(form.booking ? 'postponeTime' : 'setTime') }}
            </n-button>
            <booking-fields v-if="form.booking" :meeting="selected?.id || creationId" :lab="projectInfo?.lab_id" :fixed-provider="selected?.booking?.mode === 'feishu'" :booking="form.booking" :start="form.scheduled_at" :disabled="!!selected && !selected.can_manage" @ready="feishuReady = $event" @change="form.booking = $event" @start="form.scheduled_at = $event || null" />
            <div v-if="previous && !selected" class="continuity-note">
              <strong>{{ tr('previous') }} · {{ previous.title }}</strong>
              <p>{{ tr(form.booking ? 'check' : 'checkDraft') }}</p>
            </div>
          </template>
          <template v-if="editSection === 'new' || editSection === 'agenda'">
            <meeting-agenda-panel v-if="form.agenda && projectId" ref="agendaInput" v-model="form.agenda" editing :project-id="projectId" :previous="previous">
              <meeting-materials v-if="!selected" v-model="form.agenda" v-model:pending="pending" editing :project-id="projectId" :meeting="selected" :members="assetMembers" :previous="previous" :busy="busy" :failed="uploadFailed" :changed="linksChanged" />
            </meeting-agenda-panel>
            <section v-if="!selected && previous?.work?.length && features.enabled('work')" class="carry">
              <strong>{{ tr('carry') }}</strong>
              <n-checkbox-group v-model:value="discussionIds" class="grid gap-2" data-testid="carry-work" :max="50">
                <n-checkbox v-for="{ item } in previous.work" :key="item.id" :value="item.id">
                  <span class="mr-2 text-gray-500">{{ t(`page.projectWork.states.${item.state}`) }}</span> #{{ item.work_number }} {{ item.title }}
                </n-checkbox>
              </n-checkbox-group>
            </section>
            <previous-meeting-work
              v-if="features.enabled('work') && !previous && !form.booking && draftMeeting && projectId" :key="creationId" v-model="discussionIds"
              :project-id="projectId" :meeting-id="creationId" :people="projectPeople" :members="members" :disabled="busy"
            />
          </template>
          <section v-if="recording" class="record-time" data-testid="meeting-record-time">
            <label>{{ tr("actualStart") }}<small v-if="selected?.time_zone !== localZone">{{ localZone }}</small>
              <input v-model="actualStart" type="datetime-local" class="meeting-date" :disabled="busy" :max="localInput(clock.toISOString())" required>
            </label>
            <span v-if="invalidStart" role="alert">{{ tr("futureTime") }}</span>
            <span v-else>{{ tr("notesOptional") }}</span>
          </section>
          <template v-if="editingInfo || recording">
            <details :open="!selected || (recording && selected.participants.length <= 5)" class="border rounded-lg p-4" :class="{ 'record-roster': recording }" data-testid="meeting-people">
              <summary class="cursor-pointer font-medium">
                <template v-if="recording">
                  <icon-tabler-users />{{ tr("confirmAttendance") }} <span>{{ t("page.meetings.attendance.attended") }} {{ form.participants.filter(p => p.attendance === 'attended').length }} / {{ form.participants.length }}</span>
                </template>
                <template v-else>
                  {{ t("page.meetings.peopleAndAccess") }} · {{ form.participants.length }} · {{ t(`page.meetings.visibility.${form.visibility}`) }}
                </template>
              </summary>
              <div :class="{ 'mt-4 space-y-4': !recording }">
                <template v-if="!selected || !checkingAttendance || !manageable">
                  <p class="text-sm text-gray-500">
                    {{ t("page.meetings.participantHint") }}
                  </p>
                  <div v-if="manageable && projectId" class="flex flex-wrap gap-2">
                    <people-picker v-model="projectPersonToAdd" prefer-account :exclude="selectedPeople" :project-id="projectId" :members="members" class="min-w-60 flex-1" />
                    <n-button :disabled="!projectPersonToAdd" @click="addProjectParticipant()">
                      {{ t("page.meetings.addParticipant") }}
                    </n-button>
                  </div>
                  <div v-if="manageable" class="flex flex-wrap gap-2">
                    <n-input
                      v-model:value="externalName"
                      class="max-w-xs"
                      :placeholder="t('page.meetings.externalName')"
                    /><n-input
                      v-model:value="externalOrganization"
                      class="max-w-xs"
                      :placeholder="t('page.meetings.organization')"
                    /><n-button @click="addExternal">
                      {{ t("page.meetings.addExternal") }}
                    </n-button>
                  </div>
                </template>
                <meeting-attendance
                  v-if="projectId && manageable && checkingAttendance && (selected || form.participants.length)"
                  ref="attendance" :allow-add="!!selected"
                  v-model="form.participants" :project-id="projectId" :members="members"
                  :exclude="selectedPeople || []" :disabled="busy"
                  @add="addProjectParticipant"
                />
                <template v-else>
                  <div
                    v-for="(person, index) in form.participants"
                    :key="index"
                    class="flex flex-wrap items-center gap-3"
                  >
                    <span>{{ person.name }} {{ person.organization }}</span><n-select
                      v-model:value="person.attendance"
                      :options="attendanceOptions"
                      :disabled="!manageable"
                      class="!w-32"
                    /><n-button v-if="manageable" quaternary @click="form.participants.splice(index, 1)">
                      {{ t("common.delete") }}
                    </n-button>
                  </div>
                </template>
                <label v-if="!recording" class="block max-w-sm">{{ t("page.meetings.audience")
                }}<n-select
                  v-model:value="form.visibility"
                  :options="accessOptions"
                  :disabled="!manageable"
                  data-testid="meeting-visibility"
                /></label>
                <p v-if="!recording" class="text-sm text-gray-500">
                  {{ t("page.meetings.audienceHint") }}
                </p>
                <n-checkbox v-if="!selected && form.visibility === 'selected'" v-model:checked="grantAttendees">
                  {{ t("page.meetingSpace.inviteAttendees") }}
                </n-checkbox>
                <template v-if="manageable && !recording">
                  <div class="flex flex-wrap gap-2">
                    <n-select
                      v-model:value="grantToAdd"
                      :options="memberOptions"
                      filterable
                      clearable
                      class="max-w-sm"
                      :placeholder="t('page.meetings.choosePerson')"
                      data-testid="meeting-access-select"
                    /><n-button @click="addGrant">
                      {{ t("page.meetings.grant") }}
                    </n-button>
                  </div>
                  <div
                    v-for="(grant, index) in form.access"
                    :key="grant.user_id"
                    class="flex flex-wrap items-center gap-3"
                  >
                    <span>{{
                      members.find(m => m.id === grant.user_id)?.name || t("page.meetings.formerMember")
                    }}</span><n-select v-model:value="grant.role" :options="members.find(m => m.id === grant.user_id)?.can_write ? roleOptions : roleOptions.filter(r => r.value === 'viewer')" class="!w-36" /><n-button
                      quaternary
                      @click="form.access.splice(index, 1)"
                    >
                      {{ t("common.delete") }}
                    </n-button>
                  </div>
                </template>
              </div>
            </details>
          </template>
          <recording-sources v-if="recording && selected?.can_read_sources" :id="selected.id" ref="recordSources" @draft="draftFromSource" />
          <p v-if="recordSources?.editing" role="status" class="aira-type-meta">{{ tr("finishSource") }}</p>
          <template v-if="recording || editSection === 'minutes' || (editSection === 'new' && !form.booking && !previous)">
            <section class="min-w-0 border rounded-lg p-3" data-testid="meeting-minutes">
              <div v-if="recording || !selected || organize?.available.value" class="mb-2 flex flex-wrap items-center justify-between gap-2">
                <h2 v-if="recording || !selected" class="m-0 text-lg">
                  {{ t("page.meetings.minutes") }}
                </h2>
                <aira-action-button v-if="editable && organize?.available.value" :disabled="busy" :aria-expanded="organize.visible.value" data-testid="meeting-organize" @click="organizeMinutes($event.currentTarget)">
                  {{ t("page.airaActions.organize") }}
                </aira-action-button>
              </div>
              <aimd-writing purpose="minutes" ref="minutesInput" v-model="form.body" :label="t('page.meetings.minutes')" :disabled="!editable" :min-height="320" />
              <minutes-document-tools v-if="editable" class="mt-2">
                <label>{{ t("page.meetingSpace.importDoc") }} <input type="file" accept=".md,.aimd" @change="importMinutes"></label>
                <speech-citation-picker v-if="selected?.can_read_sources" :id="selected.id" :capture="() => captureWriting(minutesInput)" />
              </minutes-document-tools>
            </section>
          </template>
          <action-batch v-if="draftMeeting && !previous && !form.booking" ref="actionBatch" :key="creationId" :meeting="draftMeeting" :members="members" :disabled="busy" draft :initial-titles="initialActionTitles" @rows="draftActions = $event" @dirty="actionDirty = $event" />
        </div>
        <div v-if="selected" class="meeting-side min-w-0 space-y-5">
          <follow-ups
            v-if="features.enabled('work') || selected.can_read_sources"
            :id="selected.id" :key="selected.id" ref="linkedItems" class="meeting-section" data-testid="meeting-work"
            :suggestions="suggestedTasks" :lab="selected.lab_id" :projects="[selected.project_id]" :revision="selected.revision"
            :manage="selected.can_manage && selected.can_read_sources" :meeting="selected" :members="members" :people="projectPeople"
            :editing="editing" :disabled="busy || dirty"
            :batch-dirty="actionDirty" :batch-saving="actionBatch?.busy" @discard-batch="actionBatch?.reset()"
            @saved="updateLinkedWork" @link="loadWorkOptions" @open-batch="actionBatch?.start()" @private-dirty="privateDirty = $event"
          >
            <template #project="{ cancel }">
              <p v-if="dirty" class="text-amber-700">
                {{ t("page.meetings.saveFirst") }}
              </p>
              <action-batch
                v-if="features.enabled('work') && selected.can_comment && selected.can_create_work"
                :key="selected.id" ref="actionBatch" :show-heading="false" :meeting="selected"
                :members="members" :disabled="busy || dirty" @dirty="actionDirty = $event" @cancel="cancel"
                @saved="selected = $event; linkedItems?.close(); notice = t('page.meetings.actionSaved')"
              />
            </template>
            <template #link>
              <p v-if="workState === 'error'" role="alert">
                {{ t("page.meetings.workOptionsError") }} <n-button size="small" text @click="loadWorkOptions">
                  {{ t("common.retry") }}
                </n-button>
              </p>
              <p v-else-if="workState === 'ready' && !workOptions.length" class="aira-type-meta">
                {{ t("page.meetings.noAvailableWork") }}
              </p>
              <div v-else class="mt-2 flex flex-wrap gap-2">
                <n-select
                  v-model:value="workId"
                  :loading="workState === 'loading'"
                  filterable
                  clearable
                  :options="workOptions.map(w => ({ label: w.title, value: w.id }))"
                  class="max-w-xl"
                  :placeholder="t('page.meetings.existingWork')"
                />
                <n-button :disabled="busy || dirty || !workId" @click="linkWork">
                  {{ t("page.meetings.linkWork") }}
                </n-button>
              </div>
            </template>
            <template #previous>
              <previous-meeting-work
                v-if="selected.can_create_work && !editing && projectId"
                :key="selected.id"
                v-model="discussionIds" embedded :project-id="projectId" :meeting-id="selected.id"
                :people="projectPeople" :members="members" :disabled="busy" :linked="selected.work?.map(link => link.item.id)"
              >
                <n-button v-if="discussionIds.length" size="small" type="primary" :loading="busy" @click="saveDiscussion">
                  {{ t('page.meetings.addDiscussion', { count: discussionIds.length }) }}
                </n-button>
              </previous-meeting-work>
            </template>
          </follow-ups>
          <meeting-discussion id="meeting-discussion" :key="selected.id" ref="discussion" :meeting="selected" :disabled="editing || busy" :work-enabled="features.enabled('work')" @action="fromComment" @topic="openNext" />
          <section v-if="!editing && selected.status === 'held' && (selected.can_manage || selected.next_meeting)" class="continuity" data-testid="next-meeting">
            <template v-if="selected.next_meeting">
              <div class="min-w-0">
                <small>{{ tr("next") }}</small>
                <router-link class="chain-link" :to="{ name: 'project-meetings', params: route.params, query: { meeting: selected.next_meeting.id } }">
                  <icon-tabler-calendar-event />{{ selected.next_meeting.title }}<icon-tabler-chevron-right />
                </router-link>
                <p v-if="selected.next_meeting.goal" class="line-clamp-2">{{ selected.next_meeting.goal }}</p>
              </div>
              <div class="flex flex-wrap items-center gap-3">
                <span v-if="!selected.next_meeting.scheduled_at">{{ tr('pending') }}</span>
                <time v-else>{{ new Date(selected.next_meeting.scheduled_at).toLocaleString(locale, { dateStyle: 'medium', timeStyle: 'short' }) }}</time>
                <n-button v-if="selected.can_manage && selected.next_meeting.status === 'planned'" size="small" data-testid="edit-next" @click="openNext()">
                  <template #icon><edit-icon /></template>{{ tr('editNext') }}
                </n-button>
              </div>
            </template>
            <n-button v-else text type="primary" data-testid="schedule-next" @click="openNext()">
              <template #icon><icon-tabler-calendar-plus /></template>{{ tr("schedule") }}
            </n-button>
          </section>
        </div>
      </div>
    </template>
    <n-modal
      v-model:show="showHistory"
      preset="card"
      :title="t('page.meetings.history')"
      :aria-label="t('page.meetings.history')"
      class="max-w-3xl"
    >
      <article v-for="revision in history" :key="revision.revision" class="border-b py-4">
        <h3>v{{ revision.revision }} · {{ revision.change_summary }}</h3>
        <n-button v-if="!agendaHistoryRows[revision.revision]" text type="primary" @click="readOldAgenda(revision.revision)">{{ tr('history') }}</n-button>
        <template v-else-if="selected">
          <meeting-agenda-panel v-if="agendaHistoryRows[revision.revision].body || agendaHistoryRows[revision.revision].goal || agendaHistoryRows[revision.revision].topics.length || agendaHistoryRows[revision.revision].materials.length" v-model="agendaHistoryRows[revision.revision]" :project-id="selected.project_id" />
          <p v-else>{{ tr('empty') }}</p>
        </template>
        <p v-if="agendaError" role="alert">{{ agendaError }}</p>
        <snapshot-body v-if="revision.snapshot.body?.trim()" :snapshot="revision.snapshot" />
        <p v-else class="aira-type-meta">{{ t("page.meetings.emptyMinutes") }}</p>
      </article>
    </n-modal>
  </section>
</template>

<style scoped>
.continuity,.chain-link { display:flex; align-items:center; gap:8px; overflow-wrap:anywhere; }
.continuity { justify-content:space-between; flex-wrap:wrap; padding:16px 0; border-top:1px solid #e2e9f3; }
.chain-link { color:var(--primary-color,#1263c4); width:fit-content; }
.reading-page > header .chain-link { max-width:62%; font-size:13px; color:var(--aira-text-secondary); }
@media (max-width:540px) { .reading-page > header .chain-link { max-width:50%; white-space:nowrap; display:block; overflow:hidden; text-overflow:ellipsis; } .reading-page > header .chain-link svg { display:none; } }
.chain-link svg { flex-shrink:0; }
.continuity p,.continuity time,.continuity small,.continuity-note p { font-size:13px; color:#5d6d84; }
.continuity-note,.carry { display:grid; gap:8px; padding:16px; border-radius:12px; background:#f4f8fd; overflow-wrap:anywhere; }
.discussion-empty { padding:.55rem 0; color:var(--aira-text-secondary); }
.discussion-empty h2 { font-size:1rem; }
.material-shortcut { display:inline-flex; justify-self:start; align-items:center; gap:6px; padding:6px 0; color:#1760b7; font-size:14px; }
.reading-page { width:100%; max-width:86rem; margin-inline:auto; container:meeting-page / inline-size; }
.meeting-layout,.meeting-side { min-width:0; }
.meeting-side > * { scroll-margin-top:5rem; }
@container meeting-page (min-width:1100px) {
  .reading-page .with-rail { display:grid; grid-template-columns:minmax(0,1fr) clamp(360px,32%,420px); gap:24px; align-items:start; }
  .with-rail > .meeting-side { margin:0; }
  .with-rail .meeting-side > .meeting-section { padding:16px; }
  .with-rail .meeting-side .discussion-empty { padding:16px; border:1px solid #dce3ec; border-radius:12px; }
  .with-rail .meeting-side :deep(.actions .toolbar) { gap:8px; }
  .with-rail .meeting-side :deep(.actions .toolbar > *) { width:100%; }
  .with-rail .meeting-side :deep(.actions .switch button) { flex:auto; min-height:32px; padding:0 .35rem; }
  .with-rail .meeting-side :deep(.actions li) { padding:12px; }
  .with-rail .meeting-side :deep(.actions .follow) { padding:0 .45rem; }
  .with-rail .meeting-side :deep(.actions .title) { display:block; }
  .with-rail .meeting-side :deep(.actions .title .badge) { margin-right:6px; }
  .with-rail .meeting-side :deep(.actions ul) { border-inline:0; border-bottom:0; border-radius:0; }
  .with-rail .meeting-side :deep(.actions h2),.with-rail .meeting-side :deep(.aira-type-section-title) { font-size:1rem; }
  .with-rail .meeting-side :deep(.actions .view-switch) { margin:0; }
  .with-rail .meeting-side :deep(.actions .composer) { padding:10px; }
}

.meeting-section { min-width: 0; padding: clamp(1rem, 2.4vw, 1.5rem); border: 1px solid var(--n-border-color, #dce3ec); border-radius: .75rem; overflow-wrap: anywhere; }
.meeting-section > .aira-type-meta { margin-top: .5rem; }

.meeting-list-heading h1 { margin: 0 auto 0 0; }
.meeting-list-actions { display: flex; align-items: center; gap: .5rem; flex-wrap: wrap; }
.timeline-link { display: inline-flex; align-items: center; gap: .375rem; min-height: 2.5rem; color: #265ea8; font-size: .875rem; }
.timeline-link:hover { text-decoration: underline; text-underline-offset: .2em; }
.timeline-link:focus-visible { outline: 2px solid #266aba; outline-offset: 2px; }
.timeline-link svg, .meeting-empty svg { width: 1.1rem; height: 1.1rem; }
.meeting-list-panel { border: 1px solid #dce3ec; border-radius: .75rem; }
.meeting-filters { display: grid; gap: .75rem; padding: .75rem clamp(.75rem, 2vw, 1.25rem); border-radius: .75rem .75rem 0 0; border-bottom: 1px solid #e2e8f0; background: #f8fafc; }
.meeting-list-panel :deep(.n-spin-content) { min-height: 4rem; }
.meeting-empty { display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: .5rem; padding: 2rem 1rem; color: var(--aira-text-secondary); }
.meeting-pages { justify-content: end; padding: .75rem; border-top: 1px solid #e2e8f0; }
@media (max-width: 680px) {
  .meeting-list-heading { row-gap: .5rem; }
  .meeting-list-actions { width: 100%; }
  .meeting-list-actions .n-button { flex: 1 0 auto; min-height: 40px; }
  .meeting-pages { justify-content: center; padding-inline: 0; }
}
.meeting-search-row { display: flex; align-items: center; gap: 8px; }
.meeting-search-row .n-input { min-width: 0; max-width: 26rem; }
.meeting-search-row :is(.n-input, .n-button) { --n-height: 34px !important; }
.meeting-search-submit { display: grid; place-items: center; width: 28px; height: 30px; }
.meeting-filter-fields { display: flex; align-items: end; flex-wrap: wrap; gap: 8px 12px; }
.meeting-filter-fields label { display: grid; gap: 3px; min-width: 0; font-size: 13px; }
.meeting-filter-fields label:first-child { width: 14rem; }
.meeting-filter-fields .meeting-date { width: 10rem; }
@media (max-width: 600px) {
  .meeting-search-row .n-input { max-width: none; }
  .meeting-search-row :is(.n-input, .n-button), .meeting-filter-fields .n-select { --n-height: 40px !important; }
  .meeting-search-submit { width: 36px; height: 36px; }
  .meeting-filter-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .meeting-filter-fields label:first-child { grid-column: 1 / -1; width: auto; }
  .meeting-filter-fields .meeting-date { width: 100%; min-width: 0; min-height: 40px; }
}
.meeting-date {
  display: block;
  width: 100%;
  min-height: 34px;
  border: 1px solid #d1d5db;
  border-radius: 4px;
  padding: 4px 8px;
}
.record-time { display:flex; flex-wrap:wrap; align-items:end; gap:.5rem 1rem; }
.record-time label { display:grid; gap:.35rem; min-width:0; }
.record-time span { color:var(--aira-text-secondary); font-size:13px; padding-bottom:6px; }
.record-time [role=alert] { color:#af392a; }
.record-roster { padding:.8rem 1rem; border-color:#dce3ec; border-radius:.65rem; }
.record-roster summary svg { display:inline; margin:0 .45rem 0 .25rem; vertical-align:-.15em; color:#496889; }
.record-roster summary span { display:inline-block; white-space:nowrap; margin-left:.35rem; font-size:13px; color:var(--aira-text-secondary); font-weight:400; }
.meeting-main { align-self:start; }
.save-state,.save-buttons { display:flex; gap:8px; align-items:center; }
.save-state { flex:1 1 auto; flex-wrap:wrap; gap:4px 12px; font-size:15px; }
.save-state span { color:var(--aira-text-secondary); font-size:13px; }
.save-buttons { margin-left:auto; min-width:0; max-width:100%; flex-wrap:wrap; justify-content:flex-end; }
.meeting-save-bar {
  position: sticky;
  top: 0;
  z-index: 5;
  background:var(--n-color, white);
  box-shadow:0 2px 6px rgb(20 44 80 / 5%);
}
@media (max-width:600px) {
  .meeting-save-bar { padding:8px; gap:8px; }
  .save-state { flex:1 1 104px; }
  .save-state strong { font-size:14px; }
  .save-buttons :deep(.n-button) { padding-inline:10px; min-height:40px; }
}
label {
  font-size: 14px;
}
</style>
