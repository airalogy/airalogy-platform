<script setup lang="ts">
import AiraShortcut from "@/components/common/aira-shortcut.vue"
import { useWorkspaceAira } from "@/composables/useWorkspaceAira"
import { useInstanceStore } from "@/store/modules/instance"
import { useI18n } from "vue-i18n"
import SurveyNoteDialog from "./survey-note-dialog.vue"

const props = defineProps<{ turns: { user: boolean, text: string }[], projectId?: string, disabled?: boolean }>()
const emit = defineEmits<{ openedDocument: [] }>()
const router = useRouter()
const aira = useWorkspaceAira()
const instance = useInstanceStore()
const { t } = useI18n()
const opened = ref(false)
const transcript = ref("")
const references = ref<string[]>([])
function open() {
  transcript.value = props.turns.map(turn => `${turn.user ? t("page.survey.you") : "Aira"} · ${turn.text}`).join("\n\n")
  const urls = props.turns.flatMap(turn => turn.text.match(/https?:\/\/[^\s<>）。，；、)\]]+|\b10\.\d{4,9}\/[^\s<>）。，；、)\]]+/gi) || [])
  references.value = [...new Set(urls.map(url => url.replace(/[.,;]+$/, "")))]
  opened.value = true
}
async function openDocument(doc: { id: string }) {
  opened.value = false
  if (aira)
    aira.visible.value = false
  emit("openedDocument")
  await router.push({ name: "research-document-detail", params: { documentId: doc.id } })
}
</script>

<template>
  <aira-shortcut v-if="instance.aiEnabled" action="survey" :disabled="disabled" data-testid="survey-from-chat" @click="open">
    {{ t(turns.length ? "page.survey.create" : "page.survey.start") }}
  </aira-shortcut>
  <survey-note-dialog v-if="opened" :transcript="transcript" :references="references" :project-id="projectId" @close="opened = false" @saved="openDocument" />
</template>
