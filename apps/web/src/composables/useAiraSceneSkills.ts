import type { ChatAction, ChatScene } from "@/utils/aira-chat-actions"
import type { ChatSkillDispatch } from "@airalogy/components/chat/composables/types"
import type { RouteLocationRaw } from "vue-router"
import { documentRequest } from "@/service/api/research-documents"
import { organizationUid } from "@/service/request/organization"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"
import { useOrganizationModules } from "@/store/modules/organizationModules"
import { chatActions, matchChatAction, needsSkillSelection, teamHeatmap } from "@/utils/aira-chat-actions"
import { defineStore } from "pinia"
import { useRoute, useRouter } from "vue-router"
import { useWorkspaceAira } from "./useWorkspaceAira"

interface Context { lab?: string, project?: string, visible?: boolean }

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

  function targetFor(action: ChatAction, text: string): RouteLocationRaw {
    const { labUid, projectUid } = scene === "project" ? route.params : {}
    if (action === "protocol-draft") {
      return { name: "protocol-editor", params: { labUid, projectUid, protocolUid: "new" }, query: { show_ai_create: "true" } }
    }
    if (action === "research-task-draft") {
      return projectUid
        ? { name: "project-research", params: { labUid, projectUid } }
        : { name: "research-tasks" }
    }
    if (action === "activity-review" || action === "activity-heatmap") {
      const team = action === "activity-heatmap" && teamHeatmap(text) ? "1" : undefined
      if (projectUid)
        return { name: "project-members", params: { labUid, projectUid }, query: { view: "activity", team } }
      return {
        name: "activity-review",
        query: {
          lab: scope().lab,
          project: scope().project,
          org: organizationUid.value || undefined,
          team,
        },
      }
    }
    return action satisfies never
  }
  async function open(action: ChatAction, text = "") {
    if (!actions.value.some(item => item.id === action))
      return false
    const opened = await handoff.open(action, targetFor(action, text), text)
    if (opened && panel)
      panel.visible.value = false
    return opened
  }

  const dispatch: ChatSkillDispatch = async (text, { signal, model }) => {
    const before = sceneVersion
    await instance.whenOrganizationAIReady()
    if (!projectSkills.value && discovery)
      await discovery
    if (signal.aborted || sceneVersion !== before)
      return true
    const direct = matchChatAction(text, actions.value)
    if (direct)
      return open(direct, text)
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
    const action = actions.value.find(item => item.id === choice)
    return action ? open(action.id, text) : false
  }
  const canDraftMinutes = computed(() => features.enabled("meetings") && instance.aiEnabled && projectSkills.value?.has("project-conversation") === true)
  const canAnswerProject = computed(() => instance.aiEnabled && projectSkills.value?.has("project-question") === true)
  return { actions, open, dispatch, canDraftMinutes, canAnswerProject }
}
