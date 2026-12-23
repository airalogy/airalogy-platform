<script setup lang="ts">
import type { ResearchDocument, WritingTurn } from "@/service/api/research-documents"
import type { AimdChange, AimdSelection } from "@/utils/documentSelection"
import type { WritingSnapshot } from "@/utils/documentWriting"
import ContextAiraPanel from "@/components/common/context-aira-panel.vue"
import { useAiraNarrowScreen, useWorkspaceAira } from "@/composables/useWorkspaceAira"
import { proposeDocumentWriting } from "@/service/api/research-documents"
import { prepareAimdChange } from "@/utils/documentSelection"
import { changedText, codePointRange, compactExcerpt, needsReview } from "@/utils/documentWriting"
import AiraReply from "@airalogy/components/chat/modules/aira-reply.vue"
import { useClipboard, useEventListener } from "@vueuse/core"
import SendIcon from "~icons/tabler/arrow-up"
import SparklesIcon from "~icons/tabler/sparkles"
import { useI18n } from "vue-i18n"

interface Message extends WritingTurn {
  revision?: number
  change?: AimdChange
  selection?: AimdSelection
  status?: "suggestion" | "saved" | "undone" | "dismissed" | "unchanged"
}
const props = defineProps<{
  doc: ResearchDocument
  snapshot: () => Promise<WritingSnapshot | undefined>
  selection: () => { body: string, range: AimdSelection } | undefined
  replace: (change: AimdChange, undo: boolean, revision?: number) => boolean
}>()
const { t, locale } = useI18n()
const aira = useWorkspaceAira()!
const { visible } = aira
const route = useRoute()
const narrow = useAiraNarrowScreen()
onMounted(() => {
  if (route.query.writing === "1" && !narrow.value)
    aira.open()
})
const { copy, copied } = useClipboard({ legacy: true })
const history = ref<Message[]>([])
const instruction = ref("")
const excerpt = shallowRef<ReturnType<typeof props.selection>>()
const invalidSelection = ref(false)
const issue = ref("")
const stream = ref<HTMLElement>()
const composer = ref<HTMLTextAreaElement>()
const pending = shallowRef<AbortController>()
const shortcuts = ["polish", "shorten", "expand", "translate", "ask"] as const
const pendingChange = computed(() => history.value.some(item => item.status === "suggestion"))
const selectedText = computed(() => {
  const v = excerpt.value
  return v ? compactExcerpt(v.body.slice(v.range.from, v.range.to)) : ""
})

const anchor = ref<{ left: string, top: string }>()
function hideAction() {
  anchor.value = undefined
}
useEventListener(window, "scroll", hideAction, { capture: true, passive: true })
useEventListener(window, "resize", hideAction)
useEventListener(document, "pointerdown", (event) => {
  if (!(event.target as HTMLElement)?.closest(".write-selection"))
    hideAction()
})
function capture() {
  if (pending.value)
    return
  try {
    hideAction()
    excerpt.value = props.selection()
    const selection = window.getSelection()
    if (excerpt.value && !visible.value && selection?.rangeCount && !selection.isCollapsed) {
      const rect = selection.getRangeAt(0).getBoundingClientRect()
      if (rect.width && rect.bottom > 0 && rect.top < window.innerHeight) {
        anchor.value = {
          left: `${Math.max(8, Math.min(rect.left, window.innerWidth - 168))}px`,
          top: `${Math.max(8, rect.bottom + 58 < window.innerHeight ? rect.bottom + 8 : rect.top - 48)}px`,
        }
      }
    }
    invalidSelection.value = false
  }
  catch {
    excerpt.value = undefined
    invalidSelection.value = true
  }
}
defineExpose({ capture, clear })
function clear() {
  hideAction()
  excerpt.value = undefined
  invalidSelection.value = false
}
function open(event: MouseEvent) {
  hideAction()
  aira.open(event.currentTarget as HTMLElement)
  if (!narrow.value)
    nextTick(() => composer.value?.focus())
}
function scroll() {
  nextTick(() => stream.value?.scrollTo(0, stream.value.scrollHeight))
}
function apply(item: Message, undo = false) {
  if (!item.change)
    return
  if (!props.replace(item.change, undo, undo ? undefined : item.revision)) {
    issue.value = t("writing.changed")
    return
  }
  issue.value = ""
  item.status = undo ? "undone" : "saved"
  const target = item.selection
  if (target) {
    const { before, after } = item.change
    const to = target.to + (undo ? 0 : after.length - before.length)
    if (target.from < to) {
      excerpt.value = { body: undo ? before : after, range: { from: target.from, to } }
      invalidSelection.value = false
      return
    }
  }
  clear()
}
function stop() {
  pending.value?.abort()
  pending.value = undefined
}
onScopeDispose(stop)
watch(visible, show => show && scroll())

async function send() {
  const prompt = instruction.value.trim()
  if (pending.value || invalidSelection.value || !prompt || pendingChange.value)
    return
  const controller = new AbortController()
  pending.value = controller
  issue.value = ""
  const target = excerpt.value
  try {
    const base = await props.snapshot()
    if (controller.signal.aborted)
      return
    if (!base || (target && target.body !== base.body)) {
      issue.value = t(base ? "writing.changed" : "writing.locked")
      if (base)
        clear()
      return
    }
    const prior = history.value.slice(-12).map(({ role, text }) => ({ role, text: text.slice(0, 2400) }))
    const result = await proposeDocumentWriting(props.doc.id, {
      expected_revision: base.revision,
      instruction: prompt,
      locale: locale.value,
      selection: codePointRange(base.body, target?.range),
      history: prior,
    }, controller.signal)
    if (controller.signal.aborted)
      return
    if (instruction.value.trim() === prompt)
      instruction.value = ""
    const answer: Message = { role: "assistant", text: result.message, revision: base.revision }
    if (result.action === "replace" && result.replacement !== null) {
      const change = prepareAimdChange(base.body, result.replacement, target?.range)
      if (change.after === change.before) {
        answer.status = "unchanged"
      }
      else {
        answer.change = target ? { ...change, ...target.range } : change
        answer.selection = target?.range
        answer.status = "suggestion"
        if (props.doc.scope_type === "personal" && props.doc.state === "draft" && !needsReview(change, prompt, !!target))
          apply(answer)
      }
    }
    history.value.push({ role: "user", text: prompt }, answer)
    scroll()
  }
  catch (error) {
    if (controller.signal.aborted)
      return
    const code = (error as { response?: { status?: number } }).response?.status
    issue.value = t(code === 409 ? "writing.changed" : code === 413 ? "writing.long" : code === 422 ? "writing.blocked" : "writing.failed")
  }
  finally {
    if (pending.value === controller)
      pending.value = undefined
  }
}
function usePrompt(key: typeof shortcuts[number]) {
  instruction.value = t(`writing.${key}Prompt`)
  composer.value?.focus()
}
function enter(event: KeyboardEvent) {
  if (!event.shiftKey && !event.isComposing) {
    event.preventDefault()
    void send()
  }
}
</script>

<template>
  <n-button type="primary" secondary data-testid="document-writing-open" :aria-expanded="visible" @click="open">
    <template #icon>
      <sparkles-icon />
    </template>
    {{ t("writing.open") }}
  </n-button>
  <Teleport to="body">
    <button v-if="anchor && excerpt && !visible" class="write-selection" type="button" :style="anchor" data-testid="writing-selection-action" @pointerdown.prevent @click="open" @keydown.esc="hideAction">
      <sparkles-icon />{{ t("writing.open") }}
    </button>
  </Teleport>
  <context-aira-panel :title="doc.title" :version="`v${doc.revision}`" handles-field-selection>
    <div class="writer" data-testid="document-writing">
      <div ref="stream" class="writer-stream" aria-live="polite">
        <div v-if="!history.length" class="intro">
          <sparkles-icon />
          <h3>{{ t("writing.intro") }}</h3>
          <p>{{ t("writing.help") }}</p>
        </div>
        <article v-for="(item, i) in history" :key="i" :class="item.role">
          <template v-if="item.role === 'user'">
            {{ item.text }}
          </template>
          <template v-else>
            <strong>Aira</strong>
            <aira-reply v-if="item.text" :source="item.text" />
            <section v-if="item.status" class="proposal" :data-testid="`writing-${item.status}`">
              <strong>{{ t(`writing.${item.status}`) }}</strong>
              <template v-if="item.change && item.status !== 'dismissed'">
                <details :open="item.status === 'suggestion' || item.status === 'saved'">
                  <summary>{{ t("writing.diff") }}</summary>
                  <del v-if="changedText(item.change).before" :aria-label="t('writing.before')">{{ compactExcerpt(changedText(item.change).before) }}</del>
                  <ins v-if="changedText(item.change).after" :aria-label="t('writing.after')">{{ compactExcerpt(changedText(item.change).after) }}</ins>
                </details>
                <div class="choices">
                  <template v-if="item.status === 'suggestion'">
                    <n-button size="small" type="primary" data-testid="writing-apply" @click="apply(item)">
                      {{ t("writing.apply") }}
                    </n-button>
                    <n-button size="small" @click="item.status = 'dismissed'; clear(); issue = ''">
                      {{ t("writing.dismiss") }}
                    </n-button>
                  </template>
                  <n-button v-if="item.status === 'saved'" size="small" :disabled="!!pending" data-testid="writing-undo" @click="apply(item, true)">
                    {{ t("writing.undo") }}
                  </n-button>
                  <n-button size="small" text @click="copy(changedText(item.change).after)">
                    {{ t(copied ? "writing.copied" : "writing.copy") }}
                  </n-button>
                </div>
              </template>
            </section>
          </template>
        </article>
      </div>
      <footer>
        <div v-if="pending" class="notice" role="status">
          <n-spin :size="15" />{{ t("writing.loading") }}<n-button text @click="stop">
            {{ t("writing.stop") }}
          </n-button>
        </div>
        <p v-if="issue || invalidSelection" class="warning" role="alert">
          {{ invalidSelection ? t("writing.selectionError") : issue }}
        </p>
        <div class="target">
          <strong>{{ t(excerpt || invalidSelection ? "writing.selection" : "writing.whole") }}</strong>
          <span class="truncate">{{ selectedText || doc.title }}</span>
          <button v-if="excerpt || invalidSelection" type="button" :disabled="!!pending" :aria-label="t('writing.clear')" @click="clear">
            ×
          </button>
        </div>
        <div class="choices">
          <button v-for="key in shortcuts" :key="key" type="button" :disabled="!!pending || pendingChange" @click="usePrompt(key)">
            {{ t(`writing.${key}`) }}
          </button>
        </div>
        <form @submit.prevent="send">
          <textarea ref="composer" v-model="instruction" data-testid="writing-input" rows="3" maxlength="4000" :placeholder="t('writing.prompt')" :aria-label="t('writing.prompt')" @keydown.enter="enter" />
          <n-button attr-type="submit" type="primary" circle :aria-label="t('writing.send')" data-testid="writing-send" :disabled="!instruction.trim() || !!pending || pendingChange || invalidSelection">
            <template #icon>
              <send-icon />
            </template>
          </n-button>
        </form>
        <small>{{ t("writing.privacy") }} {{ doc.scope_type === "personal" ? "" : t("writing.shared") }}</small>
      </footer>
    </div>
  </context-aira-panel>
</template>

<style scoped>
.write-selection { position: fixed; z-index: 1010; display: inline-flex; align-items: center; gap: 6px; padding: 8px 12px; color: #fff; background: #155ec9; box-shadow: 0 4px 14px #143c7b26; font-size: 14px; border-radius: 10px; }
.writer { display:flex; flex-direction:column; min-height:0; flex:1; color:#203550; font-size:14px; }
.writer-stream { flex:1; overflow:auto; overscroll-behavior:contain; padding:16px; overflow-wrap:anywhere; }
.intro { padding:26px 4px; line-height:1.65; }
.intro svg { color:#176de0; font-size:26px; }
.intro h3 { margin:10px 0 5px; font-size:17px; }
.intro p, small { color:#5c6f86; }
article { margin-bottom:18px; }
.user { background:#eef5ff; border-radius:14px 14px 3px 14px; padding:10px 14px; margin-left:auto; width:fit-content; max-width:92%; white-space:pre-wrap; }
.assistant > strong { display:block; margin-bottom:6px; color:#125abd; }
.proposal { border:1px solid #d9e3ef; border-radius:12px; margin:10px 0; padding:12px; }
details { margin-top:7px; }
summary { cursor:pointer; color:#48678a; font-size:13px; }
ins, del { display:block; white-space:pre-wrap; padding:7px; border-radius:6px; margin-top:5px; max-height:14rem; overflow:auto; }
ins { background:#ebfaf1; color:#186140; text-decoration:none; }
del { background:#fff1ef; color:#9b4036; }
footer { border-top:1px solid #e6ecf4; padding:12px 14px max(12px, env(safe-area-inset-bottom)); max-height:65%; overflow:auto; }
.target, .choices, .notice { display:flex; align-items:center; gap:8px; }
.target { color:#49627d; font-size:13px; }
.target strong { white-space:nowrap; color:#125abd; }
.target button { margin-left:auto; font-size:20px; min-width:32px; }
.choices { flex-wrap:wrap; margin-top:10px; gap:6px; }
.choices > button:not(.n-button) { font-size:13px; padding:5px 9px; color:#395779; border-radius:8px; background:#f1f5fb; }
.choices button:hover { color:#125abd; }
form { margin:10px 0 6px; display:flex; align-items:flex-end; padding:10px; border:1px solid #bacce3; border-radius:12px; }
form:focus-within { border-color:#216de2; box-shadow:0 0 0 3px #e6f0ff; }
textarea { resize:none; flex:1; min-width:0; background:transparent; font:inherit; outline:0; }
.warning { color:#aa4226; margin-bottom:6px; }
.notice { color:#135ec5; margin-bottom:8px; }
@media(max-width:700px) { textarea { font-size:16px; } .choices > button:not(.n-button) { min-height:36px; } }
</style>
