import type { ReviewWindow } from "@/service/api/activity-review"
import type { ChatAction, ChatScene } from "@/utils/aira-chat-actions"
import type { ChatSkillDispatch } from "@airalogy/components/chat/composables/types"
import type { RouteLocationRaw } from "vue-router"
import { documentRequest } from "@/service/api/research-documents"
import { organizationUid } from "@/service/request/organization"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"
import { useOrganizationModules } from "@/store/modules/organizationModules"
import { chatActions, matchChatAction, needsSkillSelection } from "@/utils/aira-chat-actions"
import { defineStore } from "pinia"
import { useRoute, useRouter } from "vue-router"
import { useWorkspaceAira } from "./useWorkspaceAira"

export interface Context { lab?: string, project?: string, visible?: boolean }

// A prompt can contain unpublished research. Carry it to one page in memory.
export const useAiraSkillHandoff = defineStore("aira-skill-handoff", () => {
  const auth = useAuthStore()
  const router = useRouter()
  let pending: { action: ChatAction, path: string, text: string } | undefined
  const revision = ref(0)
  watch(() => auth.userInfo.id, () => {
    pending = undefined
  }, { flush: "sync" })
  const removeHook = router.afterEach((to, from, failure) => {
    if (!failure && pending && pending.path !== to.fullPath && pending.path === from.fullPath)
      pending = undefined
  })
  onScopeDispose(removeHook)

  async function open(action: ChatAction, target: RouteLocationRaw, text: string) {
    const path = router.resolve(target).fullPath
    const entry = { action, path, text }
    pending = entry
    if (router.currentRoute.value.fullPath === path) {
      revision.value++
      return true
    }
    try {
      await router.push(target)
      return router.currentRoute.value.fullPath === path
    }
    catch {
      return false
    }
    finally {
      if (pending === entry && router.currentRoute.value.fullPath !== path)
        pending = undefined
    }
  }
  function take(action: ChatAction) {
    if (!pending || pending.action !== action || pending.path !== router.currentRoute.value.fullPath)
      return undefined
    const { text } = pending
    pending = undefined
    return text
  }
  return { revision, open, take }
})

export function useAiraSceneSkills(scene: ChatScene, scope: () => Context = () => ({})) {
  const route = useRoute()
  const auth = useAuthStore()
  const instance = useInstanceStore()
  const features = useOrganizationModules()
  const handoff = useAiraSkillHandoff()
  const panel = useWorkspaceAira()
  const projectSkills = shallowRef<Set<string>>()
  let discovery: Promise<void> | undefined
  watch([() => scope().project, () => auth.userInfo.id, organizationUid], ([project, user], _, cleanup) => {
    projectSkills.value = undefined
    discovery = undefined
    if (!project || !user || scene !== "project")
      return
    const controller = new AbortController()
    cleanup(() => controller.abort())
    discovery = documentRequest<Record<string, unknown>>({
      url: "/aira/skills",
      params: { scene, project_id: project },
      signal: controller.signal,
      timeout: 5000,
      metadata: { showError: false, noRetry: true },
    }).then((catalog) => {
      if (!controller.signal.aborted)
        projectSkills.value = new Set(Object.keys(catalog))
    }).catch(() => {
      // The project panel only offers operations confirmed by discovery.
    })
  }, { immediate: true, flush: "sync" })
  const visible = () => scene === "project" ? scope().visible !== false : route.name === "global-chat" || panel?.visible.value === true
  let sceneVersion = 0
  watch([() => auth.userInfo.id, organizationUid, () => route.fullPath, visible], () => {
    sceneVersion++
  }, { flush: "sync" })
  const actions = computed(() => auth.isLogin && !auth.userInfo.project_guest
    ? chatActions(scene, instance.aiEnabled).filter(action => features.allows(action.id) && (scene !== "project" || projectSkills.value?.has(action.id)))
    : [])

  function fullCalendar(window: ReviewWindow): RouteLocationRaw {
    const { labUid, projectUid } = route.params
    const query = {
      period: "custom",
      from: window.date_from,
      to: window.date_to,
      member: window.members?.join(","),
      team: window.members === null ? "1" : undefined,
    }
    return scene === "project"
      ? { name: "project-members", params: { labUid, projectUid }, query: { ...query, view: "activity" } }
      : { name: "activity-review", query: { ...query, lab: window.lab_id, project: window.project_id || undefined, org: organizationUid.value || undefined } }
  }

  type Inline = (action: ChatAction, text: string) => void
  function open(action: ChatAction, inline: Inline, text = "") {
    if (!actions.value.some(item => item.id === action))
      return false
    inline(action, text)
    return true
  }

  // A validated in-memory draft can only reach the editor after a user click.
  async function editProtocol(name: string, content: string) {
    if (!actions.value.some(a => a.id === "protocol-draft"))
      return false
    const { labUid, projectUid } = scene === "project" ? route.params : {}
    const opened = await handoff.open("protocol-draft", {
      name: "protocol-editor",
      params: { labUid, projectUid, protocolUid: "new" },
      query: { aira_draft: "1" },
    }, JSON.stringify({ name, content }))
    if (opened && panel)
      panel.visible.value = false
    return opened
  }

  const canDraftMinutes = computed(() => features.enabled("meetings") && instance.aiEnabled && projectSkills.value?.has("project-conversation") === true)
  const dispatch = async (text: string, { signal, model }: Parameters<ChatSkillDispatch>[1], inline: Inline, meeting?: () => void) => {
    const before = sceneVersion
    await instance.whenOrganizationAIReady()
    if (!projectSkills.value && discovery)
      await discovery
    if (signal.aborted || sceneVersion !== before)
      return true
    const direct = matchChatAction(text, actions.value)
    if (direct)
      return open(direct, inline, text)
    if (!actions.value.length || !instance.aiEnabled || !needsSkillSelection(text))
      return false
    let choice: string | null = null
    try {
      const result = await documentRequest<{ skill: string | null }>({
        url: "/aira/skills/select",
        method: "POST",
        signal,
        timeout: 8000,
        data: { scene, question: text, project_id: scope().project, model },
        metadata: { noRetry: true, showError: false },
      })
      choice = result.skill
    }
    catch {
      // Unavailable selection falls back to the ordinary scene handler.
    }
    if (signal.aborted || before !== sceneVersion || !visible())
      return true
    if (meeting && choice === "project-conversation" && canDraftMinutes.value) {
      meeting()
      return false
    }
    const action = actions.value.find(item => item.id === choice)
    return action ? open(action.id, inline, text) : false
  }
  const canAnswerProject = computed(() => instance.aiEnabled && projectSkills.value?.has("project-question") === true)
  const canDraftDocument = computed(() => canAnswerProject.value && projectSkills.value?.has("survey-note-draft") === true)
  return { actions, open, dispatch, scope, fullCalendar, editProtocol, canDraftMinutes, canAnswerProject, canDraftDocument }
}
