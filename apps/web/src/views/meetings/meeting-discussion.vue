<script setup lang="ts">
import type { CommentKind, Meeting, MeetingComment } from "@/service/api/meetings"
import AimdWriting from "@/components/common/aimd-writing.vue"
import AiraActionButton from "@/components/common/aira-action-button.vue"
import DocumentMarkdown from "@/components/common/document-markdown.vue"
import { addMeetingComment, meetingComments, prepareMeeting } from "@/service/api/meetings"
import { useI18n } from "vue-i18n"

const props = defineProps<{ meeting: Meeting, workEnabled: boolean, disabled?: boolean }>()
const emit = defineEmits<{ action: [text: string], topic: [text: string] }>()
const { t, locale } = useI18n()
const tr = (key: string) => t(`page.meetingPlan.${key}`)
const page = ref(1)
const rows = ref<MeetingComment[]>([])
const total = ref(0)
const kind = ref<CommentKind>()
const parent = ref<MeetingComment>()
const text = ref("")
const commentEditor = ref<InstanceType<typeof AimdWriting>>()
const busy = ref(false)
const error = ref("")
let key = crypto.randomUUID()
let ticket = 0
const dirty = computed(() => !!text.value.trim() || busy.value)
defineExpose({ dirty })
async function load() {
  const id = ++ticket
  try {
    const result = await meetingComments(props.meeting.id, page.value)
    if (id === ticket) {
      rows.value = result.items
      total.value = result.total
      error.value = ""
    }
  }
  catch {
    if (id === ticket)
      error.value = tr("failed")
  }
}
onMounted(load)
async function write(type?: CommentKind, reply?: MeetingComment) {
  if (busy.value)
    return
  kind.value = type
  parent.value = reply
  key = crypto.randomUUID()
  text.value = ""
}
async function submit() {
  commentEditor.value?.flush()
  if (busy.value || !kind.value || !text.value.trim() || text.value.length > 10000)
    return
  busy.value = true
  error.value = ""
  try {
    await addMeetingComment(props.meeting.id, key, text.value, kind.value, parent.value?.id)
    kind.value = undefined
    parent.value = undefined
    text.value = ""
    page.value = Math.ceil((total.value + 1) / 50)
    await load()
  }
  catch {
    error.value = tr("failed")
  }
  finally {
    busy.value = false
  }
}
async function review() {
  busy.value = true
  try {
    text.value = (await prepareMeeting(props.meeting, locale.value, "review")).briefing
    error.value = ""
  }
  catch {
    error.value = tr("aiFailed")
  }
  finally {
    busy.value = false
  }
}
</script>

<template>
  <section :class="rows.length || kind ? 'meeting-section' : 'discussion-empty'" data-testid="meeting-comments">
    <header>
      <h2 class="aira-type-section-title">{{ tr("discussion") }} <small v-if="total">{{ total }}</small></h2>
      <div v-if="!kind" class="tools">
        <n-button v-if="meeting.can_comment" text type="primary" @click="write('comment')">{{ t("page.meetings.writeComment") }}</n-button>
        <n-button v-if="meeting.can_comment && meeting.status === 'held'" text data-testid="write-review" @click="write('review')">{{ tr('review') }}</n-button>
        <n-button text data-testid="write-private" @click="write('private')"><template #icon><icon-tabler-lock /></template>{{ tr('private') }}</n-button>
      </div>
    </header>
    <article v-for="item in rows" :key="item.id" :class="item.kind">
      <div class="flex flex-wrap items-center gap-2">
        <strong>{{ item.author.name || item.author.username }}</strong>
        <n-tag v-if="item.kind !== 'comment'" size="small" :bordered="false" :type="item.kind === 'review' ? 'info' : 'default'">
          {{ tr(item.kind) }}
        </n-tag>
        <time>{{ new Date(item.created_at).toLocaleString(locale, { dateStyle: 'medium', timeStyle: 'short' }) }}</time>
      </div>
      <blockquote v-if="item.reply_to">{{ tr('reply') }} · {{ rows.find(row => row.id === item.reply_to)?.body.slice(0, 120) || tr("earlier") }}</blockquote>
      <document-markdown :body="item.body" format="aimd" />
      <div v-if="item.kind !== 'private' && meeting.can_comment && !kind && !disabled" class="tools">
        <n-button text size="small" @click="write('comment', item)">{{ tr("reply") }}</n-button>
        <n-button v-if="workEnabled && meeting.can_create_work" text size="small" @click="emit('action', item.body)">{{ tr("action") }}</n-button>
        <n-button v-if="meeting.status === 'held' && meeting.can_manage && (!meeting.next_meeting || meeting.next_meeting.status === 'planned')" text size="small" @click="emit('topic', item.body)">{{ tr("toAgenda") }}</n-button>
      </div>
    </article>
    <n-pagination v-if="total > 50" v-model:page="page" :item-count="total" :page-size="50" :page-slot="5" @update:page="load" />
    <form v-if="kind" @submit.prevent="submit">
      <header>
        <strong>{{ tr(kind) }} · {{ kind === 'private' ? tr("onlyMe") : tr("readers") }}</strong>
        <aira-action-button v-if="kind === 'review' && meeting.can_prepare && !text" :loading="busy" @click="review">{{ tr("draftReview") }}</aira-action-button>
      </header>
      <blockquote v-if="parent">{{ tr("reply") }} · {{ parent.body.slice(0, 120) }}</blockquote>
      <aimd-writing ref="commentEditor" :purpose="kind === 'review' ? 'review' : 'comment'" v-model="text" :label="tr(kind)" compact autofocus :disabled="busy" :maxlength="10000" :placeholder="kind === 'comment' ? t('page.meetings.commentHint') : tr(`${kind}Hint`)" data-testid="meeting-comment" />
      <div class="tools justify-end">
        <n-button :disabled="busy" size="small" @click="write()">{{ t('common.cancel') }}</n-button>
        <n-button attr-type="submit" type="primary" :disabled="busy || !text.trim() || text.length > 10000" data-testid="meeting-comment-send">
          {{ kind === 'private' ? tr('savePrivate') : kind === 'review' ? tr('postReview') : t('page.meetings.postComment') }}
        </n-button>
      </div>
    </form>
    <p v-if="error" role="alert">{{ error }} <n-button text @click="load">{{ t('common.retry') }}</n-button></p>
  </section>
</template>

<style scoped>
header,.tools { display:flex; align-items:center; flex-wrap:wrap; gap:10px 16px; }
header { justify-content:space-between; }
small,time,blockquote { color:#61718b; font-size:13px; font-weight:400; }
article,form { display:grid; grid-template-columns:minmax(0,1fr); gap:10px; margin-top:14px; padding:14px 16px; border:1px solid #e1e8f2; border-radius:12px; overflow-wrap:anywhere; }
article.review { background:#f6faff; border-color:#cfe0fb; }
article.private { background:#f6f7f9; border-style:dashed; }
article .tools { color:#41628f; }
blockquote { border-left:3px solid #bed0e8; padding-left:10px; }
p { line-height:1.7; }
</style>
