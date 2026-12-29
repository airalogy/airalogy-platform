<script setup lang="ts">
import type { AimdWritingPurpose } from "@/composables/useAimdToolbar"
import type { EditorView } from "@tiptap/pm/view"
import AimdWritingHelp from "@/components/common/aimd-writing-help.vue"
import { useAimdToolbar } from "@/composables/useAimdToolbar"
import { type AimdSelection, aimdSourceSelection, aimdVisualSelection } from "@/utils/documentSelection"
import { preserveVisualFenceMetadata } from "@/utils/recorderMarkdown"
import { restoreAimdInlineTemplates } from "@airalogy/aimd-core"
import { AimdEditor } from "@airalogy/aimd-editor/vue"
import { useI18n } from "vue-i18n"

type Mode = "wysiwyg" | "source"
const props = withDefaults(defineProps<{
  label: string
  placeholder?: string
  disabled?: boolean
  compact?: boolean
  purpose?: AimdWritingPurpose
  fieldTools?: boolean
  autofocus?: boolean
  minHeight?: number
  maxlength?: number
}>(), { maxlength: 200000 })
const text = defineModel<string>({ required: true })
const mode = ref<Mode>("wysiwyg")
const { locale } = useI18n()
const { expanded, preset } = useAimdToolbar(() => props.purpose ?? (props.compact ? "comment" : "document"))
const surface = ref<InstanceType<typeof AimdEditor>>()
const revision = ref(0)
const height = computed(() => props.minHeight ?? (props.compact ? 90 : 180))
const messages = computed(() => ({ blockMenu: { placeholder: props.placeholder || "" } }))
const monacoOptions = computed(() => ({ ariaLabel: props.label, wordWrap: "on", minimap: { enabled: false }, scrollBeyondLastLine: false, lineNumbers: props.compact ? "off" : "on" }))
let lastVisual: string | undefined
let ownEdit: string | undefined

// An incoming draft, template or import replaces the editor's undo history.
// A keystroke from this instance must never remount the active editor.
watch(text, (value) => {
  if (ownEdit !== value) {
    lastVisual = undefined
    revision.value++
  }
  ownEdit = undefined
})
function currentVisual() {
  return surface.value?.getMilkdownEditor()?.action((ctx) => {
    const view = ctx.get("editorView") as EditorView
    const serialize = ctx.get("serializer") as (doc: EditorView["state"]["doc"]) => string
    return restoreAimdInlineTemplates(serialize(view.state.doc))
  })
}

function update(value: string) {
  if (props.disabled)
    return
  if (mode.value === "wysiwyg") {
    if (value === lastVisual)
      return
    lastVisual = value
    value = preserveVisualFenceMetadata(text.value, value)
  }
  ownEdit = value
  text.value = value
}

// Flush an edit before a quick Save or mode change, even while the editor's
// change event is debounced. Switching an untouched draft preserves its bytes.
function flush() {
  if (props.disabled)
    return
  if (mode.value === "wysiwyg" && lastVisual !== undefined) {
    const value = currentVisual()
    if (value !== undefined && value !== lastVisual)
      update(value)
  }
}
function ready() {
  const editor = surface.value?.getMilkdownEditor()
  if (!editor)
    return
  lastVisual = currentVisual()
  editor.action((ctx) => {
    const view = ctx.get("editorView") as EditorView
    view.dom.setAttribute("aria-label", props.label)
    view.dom.setAttribute("role", "textbox")
    view.dom.setAttribute("aria-multiline", "true")
    if (props.autofocus)
      view.focus()
  })
}
function switchMode(value: Mode) {
  flush()
  mode.value = value
  lastVisual = undefined
}
function focus() {
  if (mode.value === "source") {
    surface.value?.getMonacoEditor()?.focus()
    return
  }
  surface.value?.getMilkdownEditor()?.action((ctx) => {
    const view = ctx.get("editorView") as EditorView
    view.focus()
  })
}
// Current stable AIMD exposes its two editors. Use the unified accessor
// when it is present. An invalid selection must never become a full rewrite.
function getSelection(): AimdSelection | undefined {
  const active = surface.value as (InstanceType<typeof AimdEditor> & {
    getSourceSelection?: (source: string) => AimdSelection | undefined
  }) | undefined
  if (!active)
    return
  if (active.getSourceSelection)
    return active.getSourceSelection(text.value)
  if (mode.value === "source") {
    const editor = active.getMonacoEditor()
    return editor && aimdSourceSelection(text.value, editor)
  }
  return active.getMilkdownEditor()?.action((ctx) => {
    const view = ctx.get("editorView") as { state: Parameters<typeof aimdVisualSelection>[1] }
    return aimdVisualSelection(text.value, view.state, ctx.get("serializer") as Parameters<typeof aimdVisualSelection>[2])
  })
}
defineExpose({
  flush,
  focus,
  getSelection,
  getMonacoEditor: () => surface.value?.getMonacoEditor(),
  getVisualView: (): EditorView | undefined => surface.value?.getMilkdownEditor()?.action(ctx => ctx.get("editorView") as EditorView),
})
</script>

<template>
  <section class="aimd-writing" :class="{ compact }" :aria-label="label" @focusout="flush">
    <aimd-editor :key="`${mode}:${revision}`" ref="surface" :model-value="text" :mode="mode" :locale="locale"
                 :messages="messages" :monaco-options="monacoOptions" :readonly="disabled" :min-height="height"
                 v-model:toolbar-expanded="expanded" toolbar-collapsible :toolbar-preset="preset"
                 :show-aimd-toolbar="!!fieldTools" :enable-block-handle="false"
                 :enable-slash-menu="!!fieldTools" :keep-inactive-editors-mounted="false"
                 @ready="ready" @update:model-value="update" @update:mode="switchMode" />
    <small v-if="text.length > maxlength" role="alert">{{ text.length }} / {{ maxlength }}</small>
    <aimd-writing-help v-else :compact="compact" />
  </section>
</template>

<style scoped>
.aimd-writing { min-width:0; width:100%; color:var(--aira-text-primary); }
.aimd-writing :deep(.aimd-editor) { border-color:#d6e0ea; border-radius:10px; background:white; }
.aimd-writing :deep(.aimd-editor:focus-within) { border-color:#6297ea; box-shadow:0 0 0 2px #2877ef12; }
.aimd-writing :deep(.aimd-editor-toolbar) { background:#f7f9fc; padding:6px 8px; border-color:#e6edf6; }
.aimd-writing :deep(.aimd-editor-mode-switch) { flex-direction:row-reverse; }
.aimd-writing :deep(.aimd-editor-mode-btn) { color:#52657b; font-size:13px; min-height:28px; }
.aimd-writing :deep(.aimd-editor-mode-btn.active) { color:#135fbf; font-weight:600; }
.aimd-writing :deep(.aimd-editor-wysiwyg-mode) { max-height:max(280px,55vh); }
.aimd-writing :deep(.milkdown-editor-content) { min-height:v-bind('`${height}px`'); padding:8px 14px; overflow-wrap:anywhere; }
.aimd-writing :deep(.milkdown-editor-content h2) { font-size:1.12rem; border-bottom:0; }
.aimd-writing :deep(.milkdown-editor-content :is(ol,ul)) { list-style:revert; }
.aimd-writing :deep(.milkdown-editor-content .aimd-placeholder:not(:only-child)::before) { content:none; }
.aimd-writing :deep(.milkdown-editor-content > :first-child) { margin-top:0; }
.compact :deep(.aimd-editor-toolbar) { padding:3px 6px; }
.compact :deep(.milkdown-editor-content) { font-size:14px; line-height:1.55; padding:10px; }
small { display:block; margin-top:6px; font-size:12px; line-height:1.5; color:#61758e; }
small[role=alert] { color:#b33c21; }
</style>
