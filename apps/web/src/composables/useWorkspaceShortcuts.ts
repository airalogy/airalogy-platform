import type { PinnedItem } from "@/service/api/pinned-items"
import type { WorkspaceProject } from "@/service/api/workspace"
import type { RecordDraft } from "@/utils/recordDrafts"
import type { InjectionKey } from "vue"
import type { RouteLocationRaw } from "vue-router"
import { loadHomeWork, loadTodoCount } from "@/service/api/my-work"
import { createPinnedItem, deletePinnedItem, getPinnedItems, PinnedResourceType as Kind, reorderPinnedItems } from "@/service/api/pinned-items"
import { fetchProjectList } from "@/service/api/projects"
import { fetchUserProjects } from "@/service/api/users"
import { recentProjectWorkspaces, resolveDraftDestinations, unfinishedWorkspaceItems } from "@/service/api/workspace"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"
import { useOrganizationModules } from "@/store/modules/organizationModules"
import { mergeProjectWorkspaces, projectVisitForRoute } from "@/utils/projectWorkspace"
import { resumeRecording } from "@/utils/recordDrafts"
import { homeDrafts } from "@/utils/recordingDraftSync"
import { useDebounceFn, useEventListener, useStorage } from "@vueuse/core"
import { useMessage } from "naive-ui"
import { useI18n } from "vue-i18n"
import { useUnitWorkspace } from "./useUnitWorkspace"

interface Reference {
  kind: Kind
  id: string
  draft?: string
}
export interface Shortcut extends Reference {
  title: string
  to: RouteLocationRaw
  time?: number
  project?: string
  projectId?: string
  pin?: number
  local?: boolean
}
type Target = NonNullable<WorkspaceProject["target"]>
interface DraftLink { draft: RecordDraft, target: Target, project: string, projectId: string }

export function shortcutKey(item: Reference) {
  return [item.kind, item.id, item.draft].join(":")
}

export function shortcutGroup(item: Reference) {
  return item.kind === Kind.Project ? "projects" : "quick"
}

function projectLink(p: Pick<WorkspaceProject, "id" | "name" | "lab_uid" | "uid">): Shortcut {
  return { kind: Kind.Project, id: p.id, title: p.name, to: { name: "project-overview", params: { labUid: p.lab_uid, projectUid: p.uid } } }
}

function recentLink(p: WorkspaceProject): Shortcut | undefined {
  const target = p.target
  if (!target?.title)
    return
  const { route: to, title } = target
  const base = { title, to, time: Date.parse(p.visited_at || "") || 0, project: p.name, projectId: p.id }
  if (target.section === "work" && to.query?.item)
    return { ...base, kind: Kind.Work, id: to.query.item }
  if (to.params.documentId)
    return { ...base, kind: Kind.Document, id: to.params.documentId }
  if (to.params.recordId)
    return { ...base, kind: Kind.Record, id: to.params.recordId, title: `${title} #${target.record_number}` }
  if (target.protocol_id)
    return { ...base, kind: Kind.Protocol, id: target.protocol_id, to: { name: "protocol-detail", params: { labUid: p.lab_uid, projectUid: p.uid, protocolUid: to.params.protocolUid! } } }
}

function draftLink({ draft, target, project, projectId }: DraftLink): Shortcut {
  return {
    kind: Kind.Draft,
    id: draft.protocolId,
    draft: draft.draftId,
    time: draft.timestamp,
    project,
    projectId,
    title: target.title || target.route.params.protocolUid!,
    to: resumeRecording(target.route.params, draft),
    local: !draft.revision,
  }
}

function pinnedLink(item: PinnedItem, drafts: Shortcut[]): Shortcut | undefined {
  const { resource_type: kind, resource_id: id, id: pin } = item
  const resource = item.resource as { uid: string, name: string, lab_uid: string, project_uid: string } & Partial<Target> & { draft_key?: string, project_name?: string }
  if (kind === Kind.Draft) {
    const match = drafts.find(d => d.id === resource.protocol_id && d.draft === resource.draft_key)
    // Never substitute another draft from this protocol.
    if (match)
      return { ...match, pin }
    if (!resource.route || !resource.protocol_id)
      return
    return { kind, id: resource.protocol_id, draft: resource.draft_key, pin, title: resource.title || "", to: resource.route, project: resource.project_name }
  }
  if (resource.route) {
    const title = kind === Kind.Record ? `${resource.title} #${resource.record_number}` : resource.title || ""
    return { kind, id, pin, title, to: resource.route, project: resource.project_name }
  }
  const { uid, name, lab_uid: labUid, project_uid: projectUid } = resource
  const to: RouteLocationRaw = kind === Kind.Lab
    ? { name: "lab-projects", params: { labUid: uid } }
    : kind === Kind.Project
      ? { name: "project-overview", params: { labUid, projectUid: uid } }
      : { name: "protocol-detail", params: { labUid, projectUid, protocolUid: uid } }
  return { kind, id, pin, title: name || uid, to }
}

export const workspaceShortcutsKey: InjectionKey<ReturnType<typeof useWorkspaceShortcuts>> = Symbol("workspace-shortcuts")

export function useWorkspaceShortcuts() {
  const auth = useAuthStore()
  const instance = useInstanceStore()
  const features = useOrganizationModules()
  function available(item: Shortcut) {
    return typeof item.to === "string" || !("name" in item.to) || features.allows(String(item.to.name))
  }
  const route = useRoute()
  const { t } = useI18n()
  const message = useMessage()
  const owner = computed(() => auth.isLogin ? String(auth.userInfo.id || "") : "")
  const hidden = useStorage<Record<string, number>>(computed(() => `airalogy.sidebar.hidden.${owner.value}`), {})
  const units = useUnitWorkspace()
  const recent = shallowRef<WorkspaceProject[]>([])
  const destinations = shallowRef<WorkspaceProject[]>([])
  const records = shallowRef<RecordDraft[]>([])
  const scoped = shallowRef<WorkspaceProject[]>([])
  const draftsLoading = ref(true)
  const workLoading = ref(true)
  const historyLoading = ref(true)
  const overview = shallowRef<Awaited<ReturnType<typeof loadHomeWork>>>()
  const overviewError = ref(false)
  const todoCount = ref(0)
  let queueRead: AbortController | undefined
  async function loadOverview() {
    queueRead?.abort()
    if (!owner.value)
      return
    const run = new AbortController()
    queueRead = run
    overviewError.value = false
    try {
      if (route.name !== "home") {
        const { total } = await loadTodoCount(run.signal)
        if (!run.signal.aborted)
          todoCount.value = total
        return
      }
      const data = await loadHomeWork("all", run.signal)
      if (!run.signal.aborted) {
        overview.value = data
        todoCount.value = data.total
      }
    }
    catch {
      if (!run.signal.aborted) {
        overview.value = undefined
        todoCount.value = 0
        overviewError.value = true
      }
    }
  }
  onScopeDispose(() => queueRead?.abort())
  const historyError = ref(false)
  const draftError = ref(false)
  const workError = ref(false)
  const projects = computed(() => {
    const cards = mergeProjectWorkspaces(recent.value, destinations.value, records.value)
      .map(card => card.target && !features.allows(card.target.route.name) ? { ...card, target: null } : card)
    if (!units.filter && cards.length)
      return cards
    const existing = new Map(cards.map(c => [c.id, c]))
    return scoped.value.map(p => existing.get(p.id) ?? { ...p, lastUsed: 0 })
      .sort((a, b) => b.lastUsed - a.lastUsed)
  })
  const drafts = shallowRef<Shortcut[]>([])
  const recentWork = shallowRef<Shortcut[]>([])
  const work = computed(() => recentWork.value.filter(available))
  const participating = shallowRef<Shortcut[]>([])
  const homeWork = computed(() => participating.value.filter(available))
  let workRead = 0
  async function loadWork() {
    const run = ++workRead
    if (!owner.value)
      return
    workLoading.value = true
    try {
      const { items, home_items = [] } = await unfinishedWorkspaceItems(route.name === "home")
      if (run === workRead) {
        workError.value = false
        recentWork.value = items.flatMap(item => recentLink(item) || [])
        participating.value = home_items.flatMap(item => recentLink(item) || [])
      }
    }
    catch {
      if (run === workRead) {
        workError.value = true
        recentWork.value = []
        participating.value = []
      }
    }
    finally {
      if (run === workRead)
        workLoading.value = false
    }
  }
  const pins = shallowRef<PinnedItem[]>([])
  const busy = ref(false)
  const failed = ref(false)
  let pinRead = 0
  let draftRead = 0
  let historyRead = 0
  async function loadPins() {
    const run = ++pinRead
    if (!owner.value)
      return
    try {
      const { data, error } = await getPinnedItems(true)
      if (run === pinRead) {
        failed.value = !!error
        pins.value = data?.items || []
      }
    }
    catch {
      if (run === pinRead) {
        failed.value = true
        pins.value = []
      }
    }
  }
  async function loadDrafts() {
    const run = ++draftRead
    if (!owner.value)
      return
    draftsLoading.value = true
    try {
      const rows = await homeDrafts(owner.value)
      if (run !== draftRead)
        return
      const ids = [...new Set(rows.map(d => d.protocolId).filter(id => /^[a-f\d-]{36}$/i.test(id)))]
      const available = new Map<string, WorkspaceProject>()
      for (let i = 0; i < ids.length; i += 50) {
        const { items } = await resolveDraftDestinations(ids.slice(i, i + 50))
        if (run !== draftRead)
          return
        for (const p of items) {
          if (p.target?.protocol_id)
            available.set(p.target.protocol_id, p)
        }
      }
      draftError.value = false
      destinations.value = [...available.values()]
      records.value = rows
      drafts.value = rows.flatMap((draft) => {
        const p = available.get(draft.protocolId)
        const target = p?.target
        if (!p || !target || !Number.isFinite(draft.timestamp) || (draft.scope?.version && !draft.scope.query?.projectWork && draft.scope.version !== target.protocol_version))
          return []
        return [draftLink({ draft, target, project: p.name, projectId: p.id })]
      })
    }
    catch {
      if (run === draftRead) {
        draftError.value = true
        drafts.value = []
        destinations.value = []
        records.value = []
      }
    }
    finally {
      if (run === draftRead)
        draftsLoading.value = false
    }
  }
  async function loadHistory() {
    const run = ++historyRead
    if (!owner.value)
      return
    historyLoading.value = true
    try {
      const data = await recentProjectWorkspaces()
      if (run !== historyRead)
        return
      const filter = units.filter
      const available = filter || !data.items.length
        ? filter || (instance.isSingleLab && instance.lab)
          ? await fetchProjectList({ page: 1, pageSize: 6, labUid: instance.lab?.uid, ...filter })
          : await fetchUserProjects(owner.value, { page: 1, pageSize: 6 })
        : undefined
      if (run !== historyRead)
        return
      historyError.value = available === null
      recent.value = data.items
      scoped.value = (available?.projects || []).map(p => ({
        id: String(p.id),
        uid: p.uid,
        name: p.name,
        lab_uid: p.lab_uid,
        lab_name: p.lab_name,
        visited_at: null,
        pinned_id: null,
        target: null,
      }))
    }
    catch {
      if (run === historyRead) {
        historyError.value = true
        recent.value = []
        scoped.value = []
      }
    }
    finally {
      if (run === historyRead)
        historyLoading.value = false
    }
  }
  function refresh() {
    void loadOverview()
    void loadPins()
    void loadHistory()
    void loadWork()
    void loadDrafts()
  }
  watch(owner, () => {
    overview.value = undefined
    todoCount.value = 0
    overviewError.value = false
    recent.value = []
    scoped.value = []
    records.value = []
    destinations.value = []
    workError.value = false
    draftError.value = false
    historyError.value = false
    recentWork.value = []
    participating.value = []
    drafts.value = []
    pins.value = []
    failed.value = false
    refresh()
  }, { immediate: true, flush: "sync" })
  watch(() => units.filter, () => {
    scoped.value = []
    void loadHistory()
  }, { flush: "sync" })
  watch(() => route.name, (name) => {
    if (name === "home")
      refresh()
    else if (name === "my-work")
      void loadOverview()
  })
  useEventListener(window, "workspace-visit", (event: Event) => {
    const next = (event as CustomEvent<WorkspaceProject>).detail
    if (owner.value && next)
      recent.value = [next, ...recent.value.filter(p => p.id !== next.id)].slice(0, 60)
  })
  useEventListener(window, "workspace-pins-changed", () => {
    void loadPins()
    void loadHistory()
  })
  watch(() => features.catalog?.revision, () => loadOverview())
  useEventListener(window, "workspace-work-changed", () => {
    void loadOverview()
    void loadWork()
    void loadPins()
  })
  useEventListener(window, "workspace-drafts-changed", () => {
    void loadPins()
    void loadDrafts()
  })
  useEventListener(window, "workspace-draft-saved", useDebounceFn(loadDrafts, 600, { maxWait: 3500 }))
  useEventListener(window, "focus", useDebounceFn(refresh, 300))
  useEventListener(window, "online", refresh)
  const pinned = computed(() => pins.value.flatMap((p) => {
    if (instance.isSingleLab && p.resource_type === Kind.Lab)
      return []
    const link = pinnedLink(p, drafts.value)
    return link && available(link) ? link : []
  }))
  const keys = computed(() => new Set(pinned.value.map(shortcutKey)))
  const frequent = computed(() => projects.value.filter(p => p.lastUsed)
    .sort((a, b) => b.lastUsed - a.lastUsed)
    .map(projectLink)
    .filter(item => !keys.value.has(shortcutKey(item))))
  async function searchProjects(name: string, page: number) {
    const params = { page, pageSize: 20 }
    const data = instance.isSingleLab && instance.lab
      ? await fetchProjectList({ ...params, name, labUid: instance.lab.uid, ...units.filter })
      : await fetchUserProjects(owner.value, { ...params, nameContains: name })
    if (!data)
      return
    return {
      items: data.projects.filter(p => !p.organization_reader).map(projectLink),
      more: page * params.pageSize < data.total_count,
    }
  }
  const candidates = computed(() => {
    const links = [...drafts.value]
    for (const project of recent.value) {
      const link = recentLink(project)
      if (link && available(link))
        links.push(link)
      links.push(projectLink(project))
    }
    return [...new Map([...links, ...work.value].map(item => [shortcutKey(item), item])).values()]
  })
  const resume = computed(() => {
    return [...drafts.value, ...work.value].filter(item => !keys.value.has(shortcutKey(item))
      && (hidden.value[shortcutKey(item)] || 0) < (item.time || 0)).sort((a, b) => (b.time || 0) - (a.time || 0))
  })
  const current = computed<Reference | undefined>(() => {
    const visit = projectVisitForRoute(route)
    if (visit?.kind === "document" && visit.resource_id)
      return { kind: Kind.Document, id: visit.resource_id }
    if (visit?.kind === "record" && visit.resource_id)
      return { kind: Kind.Record, id: visit.resource_id }
    if (visit?.section === "work" && visit.resource_id)
      return { kind: Kind.Work, id: visit.resource_id }
    const project = recent.value.find(p => p.uid === route.params.projectUid && (!route.params.labUid || p.lab_uid === route.params.labUid))
    if (route.params.protocolUid) {
      if (route.query.draft)
        return drafts.value.find(d => d.draft === route.query.draft && (d.to as Target["route"]).params.protocolUid === route.params.protocolUid && (d.to as Target["route"]).params.projectUid === route.params.projectUid)
      if (project?.target?.protocol_id && project.target.route.params.protocolUid === route.params.protocolUid)
        return { kind: Kind.Protocol, id: project.target.protocol_id }
      return
    }
    if (project)
      return { kind: Kind.Project, id: project.id }
  })
  const active = computed(() => current.value && pinned.value.find(p => shortcutKey(p) === shortcutKey(current.value!)))
  const currentTitle = computed(() => current.value && candidates.value.find(c => shortcutKey(c) === shortcutKey(current.value!))?.title)
  const choices = computed(() => candidates.value.filter(c => !c.local && !keys.value.has(shortcutKey(c))))
  function hide(item: Shortcut) {
    const entries = Object.entries(hidden.value).filter(([key]) => key !== shortcutKey(item)).slice(-99)
    hidden.value = { ...Object.fromEntries(entries), [shortcutKey(item)]: item.time || 0 }
    message.info(t("sidebar.hidden"))
  }
  async function mutate(action: () => ReturnType<typeof createPinnedItem>) {
    if (busy.value)
      return
    const user = owner.value
    busy.value = true
    try {
      const result = await action()
      if (user !== owner.value)
        return
      if (result.error)
        throw result.error
      window.dispatchEvent(new Event("workspace-sidebar-pins"))
    }
    catch {
      if (user === owner.value) {
        message.error(t("sidebar.error"))
        void loadPins()
      }
    }
    finally {
      busy.value = false
    }
  }
  function pin(item: Reference) {
    if (pins.value.length >= 10)
      return message.warning(t("sidebar.limit"))
    return mutate(() => createPinnedItem({ resource_type: item.kind, resource_id: item.id, draft_key: item.draft }))
  }
  function unpin(item: Shortcut) {
    if (item.pin)
      return mutate(() => deletePinnedItem(item.pin!))
  }
  function move(item: Shortcut, delta: number) {
    // The API requires the complete order. Swap two slots in the same section,
    // leaving the other section and any unavailable resources in place.
    const visible = pinned.value.filter(i => shortcutGroup(i) === shortcutGroup(item))
    const index = visible.findIndex(i => i.pin === item.pin)
    const swap = index < 0 ? undefined : visible[index + delta]?.pin
    if (!swap)
      return
    const order = pins.value.map(p => p.id === swap ? item.pin! : p.id === item.pin ? swap : p.id)
    return mutate(() => reorderPinnedItems(order))
  }
  return { overview, todoCount, overviewError, loadOverview, draftsLoading, workLoading, projects, frequent, searchProjects, historyLoading, historyError, draftError, workError, drafts, work, homeWork, owner, current, currentTitle, active, pinned, resume, choices, busy, failed, refresh, pin, unpin, move, hide }
}
