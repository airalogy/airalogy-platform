<script setup lang="ts">
import type { ReadingProgress, SectionLink } from "@/service/request/aira-stream"
import type { AimdSelection } from "@/utils/documentSelection"
import type { CanvasSession, CanvasTurn } from "./canvas"
import AimdWriting from "@/components/common/aimd-writing.vue"
import { proposeDocumentWriting } from "@/service/api/research-documents"
import { applyAimdChange, prepareWritingChange } from "@/utils/documentSelection"
import { codePointRange, compactExcerpt, revealDocumentSection } from "@/utils/documentWriting"
import DocumentReading from "@/views/research-documents/document-reading.vue"
import { useI18n } from "vue-i18n"
import { canvasVisibleKey } from "./canvas-host"
import AimdChangeReview from "./change-review.vue"
import DraftStatus from "./draft-status.vue"

const props = defineProps<{ doc: CanvasSession, fromGenerator?: boolean }>()
const emit = defineEmits<{ close: [], save: [] }>()
const doc = props.doc
const { t, locale } = useI18n()
const tr = (cn: string, en: string) => locale.value.startsWith("zh") ? cn : en
const canvasVisible = inject(canvasVisibleKey, null)
const writing = shallowRef<InstanceType<typeof AimdWriting>>()
const paper = ref<HTMLElement>()
const messages = ref<HTMLElement>()
const input = ref<HTMLTextAreaElement>()
const chat = ref(false)
const question = ref("")
const issue = ref("")
const invalid = ref(false)
const leaving = ref(false)
const selected = shallowRef<{ body: string, range: AimdSelection }>()
const progress = shallowRef<ReadingProgress>()
const pending = shallowRef<AbortController>()
const review = computed(() => doc.canvasTurns.find(item => item.status === "review"))
const body = computed(() => doc.draft?.body || "")
const excerpt = computed(() => {
  const value = selected.value
  return value && compactExcerpt(value.body.slice(value.range.from, value.range.to)).slice(0, 140)
})
const statusRequest = /^(?:(?:[你有都]|刚才|已经|到底|现在|真的|帮我)*(?:修改|改|应用|更新)(?:[完好过了动]|好了|完了|成功|到正文|到草稿)了?(?:[吗没嘛]|没有|了吗|了没)|(?:did you|have you) (?:make|apply|save) (?:it|the changes|the edits)|(?:is it|are the changes) (?:done|applied|saved))[?？。!！]*$/i
const disabled = computed(() => !!pending.value || !doc.storage.meta || doc.storage.failed || doc.locked || leaving.value || invalid.value)
const canSend = computed(() => !disabled.value && !!question.value.trim() && (!review.value || statusRequest.test(question.value.trim())))
function clearRange() {
  selected.value = undefined
  invalid.value = false
}
function capture() {
  if (pending.value || review.value)
    return
  writing.value?.flush()
  try {
    const range = writing.value?.getSelection()
    selected.value = range && { body: body.value, range }
    invalid.value = false
  }
  catch {
    selected.value = undefined
    invalid.value = true
  }
}
let frame = 0
function track() {
  // ProseMirror updates its state on selectionchange. Wait for that transaction,
  // and avoid serializing a long draft for every pointer movement.
  if (frame)
    return
  frame = requestAnimationFrame(() => {
    frame = 0
    const current = window.getSelection()
    if (current && !current.isCollapsed && paper.value?.contains(current.anchorNode) && paper.value.contains(current.focusNode))
      capture()
  })
}
function scrollEnd() {
  nextTick(() => {
    if (messages.value)
      messages.value.scrollTop = messages.value.scrollHeight
  })
}
function revealReview() {
  nextTick(() => messages.value?.querySelector<HTMLElement>("[data-testid=canvas-review]")?.scrollIntoView({ block: "nearest" }))
}
watch(chat, (open) => {
  if (open && review.value)
    revealReview()
})
function openChat() {
  chat.value = true
  nextTick(() => input.value?.focus())
}
watch(() => doc.draft, () => {
  pending.value?.abort()
  clearRange()
  chat.value = false
  issue.value = ""
  question.value = ""
})
function jump(section: SectionLink) {
  chat.value = false
  nextTick(() => revealDocumentSection(paper.value?.querySelector<HTMLElement>(".milkdown-editor-content") || undefined, section))
}
onMounted(() => {
  if (canvasVisible)
    canvasVisible.value = true
  window.addEventListener("resize", revealReview)
  document.addEventListener("selectionchange", track)
  scrollEnd()
})
onBeforeUnmount(() => {
  if (canvasVisible)
    canvasVisible.value = false
  window.removeEventListener("resize", revealReview)
  document.removeEventListener("selectionchange", track)
  cancelAnimationFrame(frame)
  pending.value?.abort()
  writing.value?.flush()
})
async function leave(save = false) {
  if (leaving.value || doc.storage.busy)
    return
  pending.value?.abort()
  leaving.value = true
  writing.value?.flush()
  const key = doc.storage.id
  if (save && doc.protocol && !await doc.protocol.check()) {
    leaving.value = false
    chat.value = false
    return
  }
  const ok = await doc.storage.flush()
  leaving.value = false
  if (key !== doc.storage.id || (save && !ok))
    return
  // On failure the in-memory text and the retry control remain on the card.
  if (save)
    emit("save")
  else
    emit("close")
}
function decide(item: CanvasTurn, action: "accept" | "reject" | "undo") {
  writing.value?.flush()
  if (!item.change || doc.locked)
    return
  if (action === "reject") {
    item.status = "rejected"
    item.change = undefined
  }
  else {
    try {
      const undo = action === "undo"
      if (!undo && (doc.storage.saving || doc.storage.failed || doc.storage.meta?.revision !== item.revision))
        throw new RangeError("Draft revision changed")
      const text = applyAimdChange(body.value, item.change, undo)
      // Rejecting a later preview must not remove undo for the last accepted edit.
      if (!undo) {
        for (const previous of doc.canvasTurns) {
          if (previous.status === "accepted")
            previous.change = undefined
        }
      }
      doc.edit("body", text)
      item.status = undo ? "undone" : "accepted"
      if (undo)
        item.change = undefined
    }
    catch {
      item.status = "stale"
      item.change = undefined
    }
  }
  clearRange()
}
function editStatus() {
  const item = doc.canvasTurns.findLast(turn => turn.status)
  switch (item?.status) {
    case "review":
      return tr("建议还在等你确认。点击「接受修改」后，才会更新个人草稿。", "The suggestion is pending. Choose Accept changes to update your private draft.")
    case "accepted":
      return tr("上一次修改已应用到个人草稿。", "The last edit was applied to your private draft.")
    case "rejected":
      return tr("上一次建议已拒绝，正文没有更改。", "You rejected the last suggestion. It did not change the text.")
    case "undone":
      return tr("上一次修改已经撤销。", "The last change was undone.")
    case "unchanged":
      return tr("上一次请求没有产生新的修改。", "The last request did not change the text.")
    case "stale":
      return t("writing.changed")
    default:
      return tr("这次对话还没有应用修改。", "No changes have been applied in this conversation.")
  }
}
async function ask(prompt: string, shortcut?: "edit" | "answer") {
  const instruction = prompt.trim()
  if (!instruction || disabled.value)
    return
  if (!shortcut && statusRequest.test(instruction)) {
    question.value = ""
    issue.value = ""
    doc.canvasTurns.push({ role: "user", text: instruction }, { role: "assistant", text: editStatus() })
    scrollEnd()
    return
  }
  if (review.value)
    return
  writing.value?.flush()
  const target = selected.value
  const source = body.value
  if (target && source !== target.body) {
    invalid.value = true
    return
  }
  const controller = new AbortController()
  pending.value = controller
  const draft = doc.draft
  const key = doc.storage.id
  const history = doc.canvasTurns.slice(-12).map(({ role, text }) => ({ role, text: Array.from(text).slice(0, 2400).join("") }))
  const last = doc.canvasTurns.at(-1)
  doc.canvasTurns.push({ role: "user", text: instruction, excerpt: excerpt.value })
  if (!shortcut)
    question.value = ""
  issue.value = ""
  progress.value = undefined
  chat.value = true
  scrollEnd()
  try {
    if (!await doc.storage.flush() || controller.signal.aborted)
      return
    const revision = doc.storage.meta?.revision
    if (!revision || draft !== doc.draft || body.value !== source) {
      issue.value = t("writing.changed")
      return
    }
    const result = await proposeDocumentWriting(key, {
      expected_revision: revision,
      instruction,
      intent: shortcut,
      locale: locale.value,
      history,
      selection: codePointRange(source, target?.range),
      continuation: !target && last?.revision === revision ? last.receipt?.continuation ?? undefined : undefined,
    }, controller.signal, (event) => { progress.value = event }, "draft")
    if (controller.signal.aborted || draft !== doc.draft)
      return
    writing.value?.flush()
    const turn: CanvasTurn = { role: "assistant", text: result.message, receipt: result.reading, revision }
    if (body.value !== source || doc.storage.saving || doc.storage.meta?.revision !== revision) {
      issue.value = t("writing.changed")
      return
    }
    if (result.action === "replace" && result.replacement !== null) {
      const change = prepareWritingChange(source, result.replacement, result, target?.range)
      if (change.after === source) {
        turn.text = t("writing.unchanged")
        turn.status = "unchanged"
      }
      else if (change.after.length > 200000) {
        issue.value = t("writing.long")
      }
      else {
        turn.change = change
        turn.status = "review"
      }
    }
    else if (shortcut === "edit") {
      turn.status = "unchanged"
      turn.text = tr("未生成可应用的修改，正文保持原样。请选中具体段落再试。", "No usable edit was returned. The text is unchanged. Try selecting a passage.")
    }
    doc.canvasTurns.push(turn)
    if (!turn.change)
      clearRange()
  }
  catch (err) {
    const status = (err as { response?: { status?: number } }).response?.status
    if (!controller.signal.aborted)
      issue.value = t(status === 409 ? "writing.changed" : status === 422 ? "writing.blocked" : "writing.failed")
  }
  finally {
    if (issue.value || controller.signal.aborted || doc.storage.failed) {
      if (doc.canvasTurns.at(-1)?.role === "user")
        doc.canvasTurns.pop()
      if (!shortcut && !question.value)
        question.value = instruction
    }
    pending.value = undefined
    scrollEnd()
  }
}
</script>

<template>
  <n-modal :show="true" :mask-closable="false" :close-on-esc="false" :auto-focus="true" :block-scroll="true">
    <div v-if="doc.draft" class="canvas" data-testid="aira-canvas" role="dialog" aria-modal="true" aria-label="Aira Canvas" :class="{ chat }">
      <header>
        <button class="back" type="button" :aria-label="fromGenerator ? tr('返回', 'Back') : tr('返回对话', 'Back to chat')" data-testid="canvas-back" @click="leave()">
          <icon-tabler-arrow-left /><span>{{ fromGenerator ? tr('返回', 'Back') : tr('返回对话', 'Back to chat') }}</span>
        </button>
        <b class="brand">Aira Canvas</b>
        <div class="switch">
          <button :aria-pressed="!chat" type="button" @click="chat = false">{{ tr("正文", "Text") }}</button>
          <button :aria-pressed="chat" type="button" data-testid="canvas-chat" @click="chat = true"><icon-tabler-sparkles /> Aira</button>
        </div>
        <n-button type="primary" data-testid="canvas-save" :loading="leaving" :disabled="doc.locked || !!review || !!pending || doc.storage.failed || !doc.draft.title.trim() || !body.trim()" @click="leave(true)">
          {{ doc.protocol ? tr("在编辑器中打开", "Open editor") : tr("保存为文档", "Save as document") }}
        </n-button>
      </header>
      <div class="workspace">
        <section class="sheet">
          <div class="paper">
            <draft-status :state="doc.storage" :compare="doc.draft" :disabled="!!pending || !!review || leaving" />
            <input class="title" :value="doc.draft.title" :disabled="leaving || doc.locked" data-testid="canvas-title" :aria-label="t('page.survey.title')" :placeholder="t('page.survey.title')" :maxlength="doc.protocol ? 80 : 240" @input="doc.edit('title', ($event.target as HTMLInputElement).value)">
            <div v-if="doc.protocol" class="checks" data-testid="canvas-validation" role="status">
              <span :class="{ valid: doc.protocol.valid }">
                {{ doc.protocol.checking ? tr("正在检查…", "Checking…") : doc.protocol.valid ? tr("静态检查通过", "Static checks passed") : doc.protocol.diagnostic || tr("尚未通过静态检查", "Static checks pending") }}
              </span>
              <button type="button" :disabled="doc.protocol.checking || doc.locked" @click="doc.protocol.check()">{{ tr("检查协议", "Check protocol") }}</button>
            </div>
            <div ref="paper" @mouseup="capture" @keyup="capture" @touchend="track">
              <aimd-writing ref="writing" :field-tools="!!doc.protocol" :purpose="doc.protocol ? 'protocol' : 'document'" :model-value="body" :disabled="doc.locked || leaving" :min-height="460" :label="t('page.survey.edit')" data-testid="survey-body" @update:model-value="doc.edit('body', $event)" />
            </div>
          </div>
          <button v-if="selected || invalid" type="button" class="mobile-ask" @click="openChat">
            <icon-tabler-sparkles /> {{ tr("就选区提问", "Ask about selection") }}
          </button>
        </section>
        <aside>
          <div class="rail-title"><icon-tabler-sparkles /> Aira</div>
          <div ref="messages" class="messages" aria-live="polite">
            <div v-if="!doc.canvasTurns.length" class="intro">
              <h3>{{ doc.protocol ? tr("一起完善这份协议", "Refine this protocol") : tr("一起完善这份草稿", "Refine this draft") }}</h3>
              <p v-if="doc.protocol">{{ tr("AI 修改保留已有字段。打开编辑器只创建未发布的协议草稿。", "AI revisions preserve existing fields. Opening the editor creates an unpublished protocol draft.") }}</p>
              <p>{{ tr("选中一段文字，或就整篇草稿提问。修改建议由你确认。", "Select a passage or ask about the entire draft. You decide which edits to accept.") }}</p>
            </div>
            <article v-for="(turn, i) in doc.canvasTurns" :key="i" :class="turn.role">
              <blockquote v-if="turn.excerpt">{{ turn.excerpt }}</blockquote>
              <document-reading v-if="turn.receipt && turn.revision === doc.storage.meta?.revision" :receipt="turn.receipt" @jump="jump" />
              <p v-if="turn.text">{{ turn.text }}</p>
              <div v-if="turn.status === 'review'" class="review-label">
                <icon-tabler-edit /> {{ tr("待确认 · 尚未修改正文", "Review changes · Text unchanged") }}
              </div>
              <aimd-change-review v-if="turn.status === 'review' && turn.change" :change="turn.change" :disabled="doc.locked" data-testid="canvas-review" @accept="decide(turn, 'accept')" @reject="decide(turn, 'reject')" />
              <div v-else-if="turn.status === 'accepted'" class="outcome">
                <icon-tabler-check /> {{ tr("已应用到个人草稿", "Applied to private draft") }}
                <button v-if="turn.change && turn.change.after === body" type="button" data-testid="canvas-undo" @click="decide(turn, 'undo')">{{ t("writing.undo") }}</button>
              </div>
              <small v-else-if="turn.status && turn.status !== 'unchanged'">{{ turn.status === 'stale' ? t('writing.changed') : turn.status === 'undone' ? tr('已撤销', 'Undone') : tr('未采用', 'Rejected') }}</small>
            </article>
            <div v-if="pending" class="status" role="status">
              <n-spin :size="15" /><document-reading v-if="progress" :progress="progress" />
              <span v-else>{{ tr("正在处理…", "Working…") }}</span>
            </div>
            <p v-if="issue" role="alert">{{ issue }}</p>
          </div>
          <footer>
            <div v-if="invalid || selected" class="selection">
              <span>{{ invalid ? tr("选区已变化，请重新选择。", "Selection changed. Select again.") : excerpt }}</span>
              <button type="button" :aria-label="t('writing.clear')" @click="clearRange"><icon-tabler-x /></button>
            </div>
            <div v-if="!pending && !review" class="tools">
              <button type="button" :disabled="disabled" @click="ask(tr('润色文字，保留事实与原意。', 'Polish the wording and preserve all facts.'), 'edit')">{{ tr("润色", "Polish") }}</button>
              <button type="button" :disabled="disabled" @click="ask(tr('精简表述，保留关键细节。', 'Shorten the text, keeping key details.'), 'edit')">{{ tr("精简", "Shorten") }}</button>
              <button type="button" :disabled="disabled" @click="ask(tr('指出还需要证据支持的结论，暂不修改。', 'Which claims need evidence? Do not edit.'), 'answer')">{{ tr("核对依据", "Check evidence") }}</button>
            </div>
            <form @submit.prevent="ask(question)">
              <textarea ref="input" v-model="question" rows="2" maxlength="4000" :placeholder="selected ? tr('如何修改这段文字？', 'How should this passage change?') : tr('询问或修改草稿…', 'Ask about or edit the draft…')" :aria-label="t('writing.prompt')" data-testid="canvas-input" @keydown.enter.exact="!$event.isComposing && ($event.preventDefault(), ask(question))" />
              <button v-if="pending" type="button" class="send" :aria-label="tr('停止', 'Stop')" @click="pending?.abort()"><icon-tabler-player-stop-filled /></button>
              <button v-else type="submit" class="send" :aria-label="t('writing.send')" data-testid="canvas-send" :disabled="!canSend"><icon-tabler-arrow-up /></button>
            </form>
            <button v-if="review" type="button" class="review-jump" @click="revealReview">
              <icon-tabler-arrow-up /> {{ tr("查看待确认的修改", "Review pending changes") }}
            </button>
            <small v-else>{{ tr("相关内容将发送至已配置的 AI 服务。", "Relevant text is sent to your configured AI service.") }}</small>
          </footer>
        </aside>
      </div>
    </div>
  </n-modal>
</template>

<style scoped>
.canvas { width:100vw; height:100dvh; display:flex; flex-direction:column; background:#f5f7fa; color:#1b304e; font-size:14px; line-height:1.55; }
.canvas * { box-sizing:border-box; }
header, .back, .rail-title, .tools, .selection, .outcome, .status, .switch, .switch button { display:flex; align-items:center; gap:8px; }
header { padding:10px 20px; background:white; border-bottom:1px solid #e2e9f1; gap:18px; }
button:where(:not(.n-button)) { font:inherit; cursor:pointer; background:none; border:none; color:inherit; border-radius:8px; padding:5px 9px; }
button:not(.n-button):enabled:hover { background:#edf4ff; color:#125cc8; }
button:disabled { opacity:.52; cursor:default; }
button:focus-visible, .title:focus-visible { outline:2px solid #2d78da; outline-offset:2px; }
.brand { margin-inline-end:auto; padding-left:20px; border-left:1px solid #dde4ee; font-size:16px; }
.switch, .mobile-ask { display:none; }
.checks { display:flex; align-items:center; justify-content:space-between; font-size:13px; color:#85540a; margin-bottom:8px; overflow-wrap:anywhere; gap:8px; }
.checks .valid { color:#107455; }
.checks button { flex:none; color:#145bb9; }
.workspace { flex:1; display:grid; grid-template-columns:minmax(0,1fr) clamp(330px,30vw,465px); min-height:0; }
.sheet { min-width:0; overflow:auto; overscroll-behavior:contain; padding:24px clamp(16px,2.8vw,56px) 72px; }
.paper { margin:auto; max-width:900px; min-height:100%; background:white; box-shadow:0 3px 18px #16376106; border:1px solid #e4eaf2; border-radius:14px; padding:24px clamp(18px,3vw,52px); }
.title { display:block; width:100%; border:0; font-weight:650; font-size:clamp(21px,2vw,30px); background:white; margin:15px 0 20px; color:#192c46; padding:2px; border-radius:4px; }
.sheet :deep(.aimd-editor-wysiwyg-mode) { max-height:none; overflow:visible; }
.sheet :deep(.aimd-editor) { border:none; border-radius:0; overflow:visible; box-shadow:none !important; }
.sheet :deep(.aimd-editor-toolbar) { position:sticky; top:0; z-index:3; background:white; border-block:1px solid #e7edf4; }
.sheet :deep(.milkdown-editor-content) { padding:16px 2px; line-height:1.85; font-size:16px; }
aside { min-height:0; min-width:0; border-left:1px solid #dee6ef; display:flex; flex-direction:column; background:white; }
.rail-title { padding:20px 22px 10px; font-size:17px; font-weight:650; }
.rail-title svg, .outcome button { color:#155fc4; }
.messages { overflow:auto; overscroll-behavior:contain; padding:8px 20px 18px; flex:1; overflow-wrap:anywhere; }
.intro { margin:6px 0 20px; }
.intro h3 { font-size:16px; font-weight:600; margin:0; }
.intro p, small { color:#61728b; }
p { margin:6px 0; white-space:pre-wrap; }
article { margin-bottom:18px; }
.user { background:#eff5ff; width:fit-content; max-width:90%; margin-left:auto; padding:5px 14px; border-radius:16px 16px 4px 16px; }
blockquote { margin:7px 0; padding-left:8px; color:#64768b; font-size:13px; border-left:2px solid #9cbfee; }
.assistant { line-height:1.75; }
.review-jump { display:flex; align-items:center; gap:4px; font-size:13px; color:#195db9; margin-top:4px; }
.review-label { display:flex; align-items:center; gap:6px; font-weight:600; color:#195db9; margin:8px 0; font-size:13px; }
.outcome { color:#137353; font-size:13px; }
.status { color:#4c617c; }
[role=alert] { color:#a73320; }
footer { padding:10px 16px max(16px,env(safe-area-inset-bottom)); border-top:1px solid #edf1f6; }
.tools { margin-bottom:10px; gap:6px; flex-wrap:wrap; }
.tools button { font-size:13px; border:1px solid #dce6f1; }
.selection { background:#f1f6fc; padding:5px 9px; border-radius:8px; margin-bottom:10px; color:#425d7c; justify-content:space-between; }
.selection span { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:13px; }
form { border:1px solid #d3dfed; border-radius:16px; box-shadow:0 2px 6px #253d5609; display:flex; gap:8px; padding:12px; align-items:flex-end; }
form:focus-within { border-color:#6297ea; box-shadow:0 0 0 3px #2877ef12; }
textarea { flex:1; background:none; border:0; outline:0; min-width:0; resize:none; font:inherit; }
.send { width:36px; height:36px; border-radius:50%; display:grid; place-items:center; color:white; background:#1464d5; }
footer small { display:block; font-size:12px; margin-top:8px; }
@media(max-width:800px) {
  header { padding:8px 10px; gap:6px; justify-content:space-between; }
  .back { min-height:42px; min-width:40px; font-size:18px; }
  .brand, .back span, aside, .chat .sheet, .rail-title { display:none; }
  .switch, .chat aside { display:flex; }
  .switch { gap:2px; background:#f1f4f8; border-radius:10px; padding:3px; }
  .switch button { min-height:36px; font-weight:500; padding:4px 10px; }
  .switch [aria-pressed=true] { color:#145bb9; background:white; box-shadow:0 1px 4px #27355216; }
  .workspace { display:flex; }
  .sheet, aside { width:100%; padding:0; border:0; }
  .paper { padding:14px 16px 80px; border:0; border-radius:0; }
  .mobile-ask { display:flex; align-items:center; gap:7px; position:absolute; right:18px; bottom:max(18px,env(safe-area-inset-bottom)); color:white; background:#1464d5; padding:10px 15px; border-radius:24px; box-shadow:0 3px 16px #15407d33; }
  .messages { padding:15px; }
  textarea { font-size:16px; }
  .tools button, .send { min-height:40px; }
}
@media(max-width:359px) {
  header { padding-inline:6px; gap:3px; }
  .switch button { padding-inline:6px; }
  header :deep(.n-button) { padding-inline:8px; font-size:13px; }
}
</style>
