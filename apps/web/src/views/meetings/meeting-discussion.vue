<script setup lang="ts">
import type { CommentKind, Meeting, MeetingComment } from "@/service/api/meetings"
import AimdWriting from "@/components/common/aimd-writing.vue"
import AiraActionButton from "@/components/common/aira-action-button.vue"
import DocumentMarkdown from "@/components/common/document-markdown.vue"
import PersonAvatar from "@/components/common/person-avatar.vue"
import { addMeetingComment, meetingComments, prepareMeeting } from "@/service/api/meetings"
import { createReusableTemplate } from "@vueuse/core"
import { useI18n } from "vue-i18n"
import { discussionThreads } from "./discussion-threads"

const props = defineProps<{ meeting: Meeting, workEnabled: boolean, disabled?: boolean }>()
const emit = defineEmits<{ action: [text: string], topic: [text: string] }>()
const { t, locale } = useI18n()
const tr = (key: string) => t(`page.meetingPlan.${key}`)
const [DefineComposer, Composer] = createReusableTemplate()
const pageSize = 50
const rows = ref<MeetingComment[]>([])
const recent = ref<MeetingComment[]>([])
const threads = computed(() => discussionThreads([...rows.value, ...recent.value]))
const total = ref(0)
const loading = ref(false)
const timestamp = computed(() => new Intl.DateTimeFormat(locale.value, { dateStyle: "medium", timeStyle: "short" }))
const shortTime = computed(() => new Intl.DateTimeFormat(locale.value, { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" }))
const kind = ref<CommentKind>()
const parent = ref<MeetingComment>()
const text = ref("")
const commentEditor = ref<InstanceType<typeof AimdWriting>>()
const busy = ref(false)
const error = ref("")
let key = crypto.randomUUID()
const dirty = computed(() => !!text.value.trim() || busy.value)
defineExpose({ dirty })
function author(item: MeetingComment) {
  return item.author.name || item.author.username
}
function replyTo(item: MeetingComment) {
  return t("page.meetingPlan.replyTo", { name: author(item) })
}
function locate(id: string) {
  const target = document.getElementById(`meeting-comment-${id}`)
  target?.focus({ preventScroll: true })
  target?.scrollIntoView({ block: "nearest" })
}
async function load(postedId?: string) {
  if (loading.value)
    return
  loading.value = true
  try {
    // Keep previously loaded parents available across page boundaries.
    let page = Math.floor((postedId ? total.value : rows.value.length) / pageSize) + 1
    let result = await meetingComments(props.meeting.id, page)
    if (postedId && result.total > page * pageSize && !result.items.some(item => item.id === postedId)) {
      page = Math.ceil(result.total / pageSize)
      result = await meetingComments(props.meeting.id, page)
    }
    const start = (page - 1) * pageSize
    if (start <= rows.value.length) {
      rows.value.splice(start, pageSize, ...result.items)
      const included = new Set(result.items.map(item => item.id))
      recent.value = recent.value.filter(item => !included.has(item.id))
    }
    else {
      // Show the new post immediately without downloading all intervening pages.
      const posted = result.items.find(item => item.id === postedId)
      if (posted)
        recent.value.push(posted)
    }
    total.value = result.total
    error.value = ""
    if (postedId) {
      await nextTick()
      locate(postedId)
    }
  }
  catch {
    error.value = tr("failed")
  }
  finally {
    loading.value = false
  }
}
onMounted(() => load())
function write(type?: CommentKind, reply?: MeetingComment) {
  if (busy.value)
    return
  kind.value = type
  error.value = ""
  parent.value = reply
  key = crypto.randomUUID()
  text.value = ""
}
async function submit() {
  commentEditor.value?.flush()
  if (busy.value || loading.value || !kind.value || !text.value.trim() || text.value.length > 10000)
    return
  busy.value = true
  error.value = ""
  try {
    await addMeetingComment(props.meeting.id, key, text.value, kind.value, parent.value?.id)
    kind.value = undefined
    parent.value = undefined
    text.value = ""
    await load(key)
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
    <define-composer>
      <form v-if="kind" @submit.prevent="submit">
        <header>
          <strong>{{ parent ? replyTo(parent) : tr(kind) }} · {{ kind === 'private' ? tr("onlyMe") : tr("readers") }}</strong>
          <aira-action-button v-if="kind === 'review' && meeting.can_prepare && !text" :loading="busy" @click="review">{{ tr("draftReview") }}</aira-action-button>
        </header>
        <aimd-writing ref="commentEditor" :purpose="kind === 'review' ? 'review' : 'comment'" v-model="text" :label="parent ? replyTo(parent) : tr(kind)" compact autofocus :disabled="busy" :maxlength="10000" :placeholder="kind === 'comment' ? t('page.meetings.commentHint') : tr(`${kind}Hint`)" data-testid="meeting-comment" />
        <div class="tools justify-end">
          <n-button :disabled="busy" size="small" @click="write()">{{ t('common.cancel') }}</n-button>
          <n-button attr-type="submit" type="primary" :disabled="busy || loading || !text.trim() || text.length > 10000" data-testid="meeting-comment-send">
            {{ parent ? tr('postReply') : kind === 'private' ? tr('savePrivate') : kind === 'review' ? tr('postReview') : t('page.meetings.postComment') }}
          </n-button>
        </div>
        <p v-if="error" role="alert">{{ error }}</p>
      </form>
    </define-composer>
    <composer v-if="kind && !parent" />
    <div v-for="[rootId, entries] in threads" :key="rootId" class="thread" data-testid="meeting-thread">
      <article v-for="{ item, target } in entries" :id="`meeting-comment-${item.id}`" :key="item.id"
               :class="[item.kind, { reply: target }]" tabindex="-1">
        <div class="byline">
          <person-avatar :name="author(item)" />
          <strong>{{ author(item) }}</strong>
          <n-tag v-if="item.kind !== 'comment'" size="small" :bordered="false" :type="item.kind === 'review' ? 'info' : 'default'">
            {{ tr(item.kind) }}
          </n-tag>
          <button v-if="target && target.id !== rootId" type="button" class="reply-target"
                  :title="target.body.slice(0, 120)" @click="locate(target.id)">
            <icon-tabler-arrow-back-up aria-hidden="true" />{{ replyTo(target) }}
          </button>
          <span v-else-if="item.reply_to && !target" class="unavailable">{{ tr('reply') }} · {{ tr('earlier') }}</span>
          <time :datetime="item.created_at" :title="timestamp.format(new Date(item.created_at))">
            <span>{{ timestamp.format(new Date(item.created_at)) }}</span>
            <span>{{ shortTime.format(new Date(item.created_at)) }}</span>
          </time>
        </div>
        <document-markdown class="message" :body="item.body" format="aimd" />
        <div v-if="item.kind !== 'private' && meeting.can_comment && !kind && !disabled" class="tools entry-tools">
          <n-button text size="small" @click="write('comment', item)"><template #icon><icon-tabler-arrow-back-up /></template>{{ tr("reply") }}</n-button>
          <n-button v-if="workEnabled && meeting.can_create_work" text size="small" @click="emit('action', item.body)">{{ tr("action") }}</n-button>
          <n-button v-if="meeting.status === 'held' && meeting.can_manage && (!meeting.next_meeting || meeting.next_meeting.status === 'planned')" text size="small" @click="emit('topic', item.body)">{{ tr("toAgenda") }}</n-button>
        </div>
        <composer v-if="parent?.id === item.id" />
      </article>
    </div>
    <n-button v-if="rows.length < total && !kind" class="more" text type="primary" :loading="loading" @click="load()">{{ tr('moreDiscussion') }}</n-button>
    <p v-if="error && !kind" role="alert">{{ error }} <n-button text @click="load()">{{ t('common.retry') }}</n-button></p>
  </section>
</template>

<style scoped>
section { container-type:inline-size; }
header,.tools,.byline { display:flex; align-items:center; flex-wrap:wrap; gap:10px 16px; }
header { justify-content:space-between; }
small,time,.unavailable { color:#61718b; font-size:13px; font-weight:400; }
.thread,form { margin-top:14px; border:1px solid #e1e8f2; border-radius:12px; padding:14px 16px; overflow-wrap:anywhere; }
.thread:has(> .private) { background:#f7f8fa; border-style:dashed; }
article,form { display:grid; grid-template-columns:minmax(0,1fr); gap:8px; }
article { scroll-margin-block:5rem 1rem; }
article:focus { outline:none; }
article:focus-visible { outline:2px solid #8eb8ee; outline-offset:4px; border-radius:5px; }
@media (prefers-reduced-motion:no-preference) {
  article:focus:not(:focus-visible) { animation:locate 1.5s ease-out; }
  @keyframes locate { from { background:#e9f3ff; } to { background:transparent; } }
}
.byline { gap:4px 8px; color:var(--aira-text-primary); }
.byline strong { font-weight:600; }
.byline time { margin-left:auto; font-size:12px; }
.byline time span:last-child { display:none; }
.message,.entry-tools { margin-inline-start:34px; }
.message :deep(.aimd-renderer > :first-child) { margin-top:0; }
.message :deep(.aimd-renderer > :last-child) { margin-bottom:0; }
.entry-tools { gap:4px 16px; }
.entry-tools :deep(.n-button:not(:hover,:focus-visible)) { color:#566a84; }
.entry-tools :deep(.n-button) { min-height:26px; }
.reply { margin-inline-start:12px; border-inline-start:2px solid #dfe8f4; padding:12px 0 0 20px; }
.reply .person-avatar { width:22px; height:22px; font-size:11px; }
.reply .message,.reply .entry-tools { margin-inline-start:30px; }
.reply-target { display:inline-flex; align-items:center; gap:4px; font-size:13px; color:#426897; text-align:start; }
.reply-target:hover,.reply-target:focus-visible { color:#155ec6; text-decoration:underline; }
form { background:#f7faff; border-color:#cfdef2; }
article form { margin:0; padding:10px; }
.more { margin-top:14px; }
@container (max-width:480px) {
  .thread,form { padding:12px; }
  .byline time span:first-child { display:none; }
  .byline time span:last-child { display:inline; }
  .reply { margin-inline-start:4px; padding-inline-start:12px; }
  .message,.entry-tools,.reply .message,.reply .entry-tools { margin-inline-start:0; }
  .entry-tools { gap:4px 12px; }
  article form { padding:8px 0 0; border:0; border-top:1px solid #e1e8f2; border-radius:0; background:transparent; }
}
@media (pointer:coarse) {
  .entry-tools :deep(.n-button),.reply-target { min-height:36px; }
}
</style>
