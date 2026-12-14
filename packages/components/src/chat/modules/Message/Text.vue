<!-- eslint-disable vue/no-v-html -->
<template>
  <div class="min-w-[20px] w-fit rounded-md p-2 text-wrap" :class="wrapClass">
    <slot name="prefix" />
    <div ref="textRef" class="relative break-words rounded-inherit leading-relaxed">
      <template v-if="editing && editor">
        <editor-content :editor="editor" class="w-full" />
        <div class="mt-2 flex justify-end gap-2">
          <n-button type="primary" size="small" @click="handleSave">
            Submit
          </n-button>
          <n-button type="primary" size="small" secondary plain @click="handleCancel">
            Cancel
          </n-button>
        </div>
        <div class="input__border" />
        <div class="input__state-border" />
      </template>
      <styled-markdown-preview v-else-if="props.inversion" :source="props.text" :resolve-file="props.resolveFile" />
      <aira-reply v-else :source="props.text" :loading="props.loading" :resolve-file="props.resolveFile" />
    </div>
    <slot name="suffix" />
  </div>
</template>

<script lang="ts" setup>
import { Document, Paragraph, Text } from "@airalogy/components/markdown-editor/extensions"
import StyledMarkdownPreview from "@airalogy/components/markdown-editor/extensions/chat/StyledMarkdownPreview.vue"
import { Editor, EditorContent } from "@tiptap/vue-3"
import AiraReply from "../aira-reply.vue"

interface Props {
  inversion?: boolean
  error?: boolean
  text?: string
  loading?: boolean
  asRawText?: boolean
  editing?: boolean
  resolveFile?: (id: string) => Promise<{ url: string } | null>
}

const props = withDefaults(defineProps<Props>(), {
  editing: false,
  resolveFile: undefined,
})

const emit = defineEmits<Emits>()
interface Emits {
  (e: "update:editing", value: boolean): void
  (e: "save", text: string): void
}
const textRef = ref<HTMLElement>()
const focusedRef = ref<boolean>(false)
const editor = shallowRef<Editor | null> (null)

watch(() => props.editing, (value) => {
  if (!editor.value && value) {
    editor.value = new Editor({
      content: props.text,
      extensions: [
        Document,
        Paragraph,
        Text,
      ],
      editorProps: {
        attributes: {
          class: "message-input-editor",
        },
      },
      onFocus: () => {
        focusedRef.value = true
      },
      onBlur: () => {
        focusedRef.value = false
      },
    })
  }
  else {
    editor.value?.commands.setContent(props.text || "")
  }
})

const wrapClass = computed(() => {
  const classes: string[] = []
  const { inversion, editing } = props
  if (inversion) {
    if (editing) {
      classes.push("border")
      classes.push("flex-1")
      classes.push("message-wrapper")
      if (focusedRef.value) {
        classes.push("message-wrapper--focused")
      }
    }

    classes.push("bg-[#E9F0FF]")
    classes.push("message-request")
  }
  else {
    classes.push("bg-[#f4f6f8]")
    classes.push("message-reply")
  }

  return classes
})

function handleSave() {
  if (editor.value && !editor.value.isEmpty) {
    emit("save", editor.value.getText())
  }

  emit("update:editing", false)
}

function handleCancel() {
  emit("update:editing", false)
}
</script>

<style lang="sass">
.message-input-editor
  &.ProseMirror-focused
    outline: none

.input__border, .input__state-border
  box-sizing: border-box
  position: absolute
  left: -0.5rem
  right: -0.5rem
  top: -0.5rem
  bottom: -0.5rem
  pointer-events: none
  border-radius: inherit
  border: 1px solid rgb(var(--border-color))
  transition: box-shadow .3s cubic-bezier(.4, 0, .2, 1), border-color .3s cubic-bezier(.4, 0, .2, 1)

.message-wrapper
  &:hover
    .input__state-border
      border-color: rgb(var(--primary-color))
  &--focused
    .input__state-border
      border-color: rgb(var(--primary-color))
      box-shadow: 0 0 0 2px rgba(26, 121, 255, 0.2)
</style>
