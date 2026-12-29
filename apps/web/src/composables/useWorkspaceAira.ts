import type { InjectionKey, Ref } from "vue"
import { organizationUid } from "@/service/request/organization"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"
import { createInjectionState } from "@vueuse/core"
import { useAiraPanelSize } from "./useAiraPanelSize"

export function useAiraNarrowScreen() {
  return useAiraPanelSize().drawer
}

export const projectAiraKey: InjectionKey<{
  available: Ref<boolean>
  visible: Ref<boolean>
  open: (trigger?: HTMLElement) => void
  close: () => void
}> = Symbol("projectAira")

export const [provideWorkspaceAira, useWorkspaceAira] = createInjectionState(() => {
  const project = inject(projectAiraKey, null)
  const auth = useAuthStore()
  const instance = useInstanceStore()
  const route = useRoute()
  const visible = ref(false)
  // A temporary research view occupies the same rail. Leave the underlying
  // conversation mounted so switching back doesn't destroy unfinished input.
  const surveyOwner = shallowRef<symbol>()
  const readerAction = shallowRef<{ title: string, open: () => void }>()
  function startSurvey(owner: symbol) {
    if (project?.visible.value)
      project.visible.value = false
    visible.value = false
    surveyOwner.value = owner
  }
  const suggestion = ref("")
  watch(visible, (show) => {
    if (!show)
      suggestion.value = ""
  }, { flush: "sync" })
  const mounted = ref(false)
  // Contextual tools stay under the page that owns the draft and its Vue providers.
  const context = shallowRef<symbol>()
  const host = shallowRef<HTMLElement | null>(null)
  // Some pages resolve their organization from a filter instead of the URL.
  const scopedAI = ref(false)
  let opener: HTMLElement | undefined
  function bindContext(id: symbol, enabledForScope = false) {
    scopedAI.value = enabledForScope
    context.value = id
    return () => {
      // A keyed page can replace its tools during the same render. Carry the
      // open panel to the replacement, but release it on leaving the page.
      nextTick(() => {
        if (context.value === id) {
          context.value = undefined
          scopedAI.value = false
          visible.value = false
          mounted.value = false
          opener = undefined
        }
      })
    }
  }
  // A late workspace capability response must not close an already authorized panel.
  const available = computed(() => instance.aiEnabled || scopedAI.value)
  watch([() => auth.userInfo.id, organizationUid, available, () => route.name === "global-chat"], () => {
    surveyOwner.value = undefined
    visible.value = false
    mounted.value = false
    suggestion.value = ""
    opener = undefined
  }, { flush: "sync" })
  function open(trigger?: HTMLElement, draft = "", detached = false) {
    if (!auth.isLogin || !available.value || route.name === "global-chat")
      return
    if (!detached && !draft && readerAction.value && !context.value) {
      readerAction.value.open()
      return
    }
    if (!context.value && project?.available.value) {
      project.open(trigger)
      return
    }
    suggestion.value = draft
    opener = trigger
    mounted.value = true
    visible.value = true
  }
  function restoreFocus() {
    if (!visible.value && opener?.isConnected)
      opener.focus({ preventScroll: true })
  }
  const projectAvailable = computed(() => !context.value && (project?.available.value ?? false))
  watch(projectAvailable, (available) => {
    if (available) {
      visible.value = false
      mounted.value = false
    }
  })
  const chatOpen = computed(() => projectAvailable.value ? project!.visible.value : visible.value)
  watch(chatOpen, (show) => {
    if (show)
      surveyOwner.value = undefined
  }, { flush: "sync" })
  const expanded = computed(() => Boolean(surveyOwner.value) || chatOpen.value)
  function toggle(trigger?: HTMLElement) {
    if (surveyOwner.value)
      surveyOwner.value = undefined
    else if (!expanded.value)
      open(trigger)
    else if (projectAvailable.value)
      project?.close()
    else
      visible.value = false
  }
  return { surveyOwner, readerAction, startSurvey, context, available, suggestion, host, bindContext, mounted, visible, expanded, projectAvailable, open, toggle, restoreFocus }
})
