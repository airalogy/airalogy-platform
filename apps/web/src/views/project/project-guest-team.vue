<script setup lang="ts">
import ProtocolAccessPicker from "@/components/common/protocol-access-picker.vue"
import { type GuestInvitationLink, type GuestRole, type GuestTeam, inviteGuest, inviteNameStatus, removeGuest, replaceGuestLink } from "@/service/api/project-guests"
import { copyToClip } from "@airalogy/shared"
import { useI18n } from "vue-i18n"

const props = defineProps<{ projectId: string, team?: GuestTeam }>()
const emit = defineEmits<{ updated: [] }>()
const { t, locale } = useI18n()

const show = ref(false)
const email = ref("")
const displayName = ref("")
const reuse = ref(false)
let lookup = 0
watch(email, (_, __, onCleanup) => {
  lookup++
  reuse.value = false
  const timer = setTimeout(checkName, 300)
  onCleanup(() => clearTimeout(timer))
}, { flush: "sync" })
async function checkName() {
  const address = email.value.trim()
  if (!/^[^@\s]+@[^\s@][^\s.@]*\.[^\s@]+$/.test(address))
    return
  const ticket = ++lookup
  const project = props.projectId
  const { data } = await inviteNameStatus(project, address)
  if (ticket === lookup && project === props.projectId)
    reuse.value = !!data?.reuse
}
const role = ref<GuestRole>("reader")
const until = ref<number | null>(null)
const busy = ref(false)
const result = ref<GuestInvitationLink>()
const copyStatus = ref<"copied" | "copyFailed">()
watch(show, (visible) => {
  if (!visible) {
    result.value = undefined
    copyStatus.value = undefined
  }
}, { flush: "sync" })
watch(() => props.team?.can_manage, (canManage) => {
  if (canManage === false)
    show.value = false
})
function open() {
  if (busy.value || !props.team?.can_manage)
    return
  email.value = ""
  displayName.value = ""
  reuse.value = false
  until.value = null
  role.value = "reader"
  result.value = undefined
  show.value = true
}
async function replaceLink(row: GuestTeam["pending"][number]) {
  if (busy.value)
    return
  busy.value = true
  try {
    const { data } = await replaceGuestLink(props.projectId, row.id)
    if (data) {
      email.value = row.email
      result.value = data
      show.value = true
    }
    emit("updated")
  }
  finally { busy.value = false }
}
async function copyLink() {
  if (!result.value)
    return
  const invitation = result.value
  try {
    await copyToClip(invitation.url)
    if (result.value === invitation)
      copyStatus.value = "copied"
  }
  catch {
    if (result.value === invitation)
      copyStatus.value = "copyFailed"
  }
}
function selectLink(event: FocusEvent) {
  if (event.target instanceof HTMLInputElement)
    event.target.select()
}
async function submit() {
  if (busy.value || (!reuse.value && !displayName.value.trim()))
    return
  busy.value = true
  try {
    const { data } = await inviteGuest(props.projectId, { email: email.value.trim() || undefined, display_name: reuse.value ? undefined : displayName.value.trim(), role: role.value, access_until: until.value ? new Date(until.value).toISOString() : null, locale: locale.value })
    if (data) {
      result.value = data
      emit("updated")
    }
  }
  finally { busy.value = false }
}
async function remove(kind: "people" | "invitations", id: string) {
  const { error } = await removeGuest(props.projectId, kind, id)
  if (!error)
    emit("updated")
}
defineExpose({ open })
</script>

<template>
  <div v-if="show || team?.pending.length" class="grid gap-2">
    <div v-for="row in team?.pending" :key="row.id" data-testid="pending-guest-invitation" class="flex flex-wrap items-center gap-2 py-1">
      <strong v-if="row.name">{{ row.name }}</strong><span class="break-all">{{ row.email || t("page.guests.singleUseLink") }}</span><n-tag size="small">
        {{ t("page.guests.pending") }}
      </n-tag>
      <span class="aira-type-meta">{{ t(`page.guests.${row.role}`) }}</span>
      <span v-if="row.access_until" class="aira-type-meta">{{ t("page.guests.until") }} · {{ new Date(row.access_until).toLocaleString(locale) }}</span>
      <n-popconfirm :positive-text="t('page.guests.replaceLink')" @positive-click="replaceLink(row)">
        <template #trigger>
          <n-button text type="primary" :disabled="busy">
            {{ t("page.guests.replaceLink") }}
          </n-button>
        </template>{{ t("page.guests.replaceLinkPrompt") }}
      </n-popconfirm>
      <n-popconfirm @positive-click="remove('invitations', row.id)">
        <template #trigger>
          <n-button text>
            {{ t("page.guests.cancelInvite") }}
          </n-button>
        </template>{{ t("page.guests.cancelPrompt") }}
      </n-popconfirm>
    </div>
    <n-modal v-model:show="show" preset="card" :title="t(result ? 'page.guests.linkReady' : 'page.guests.invite')" :mask-closable="false" :close-on-esc="!busy" :closable="!busy" style="width: min(30rem, calc(100vw - 2rem))">
      <form v-if="!result" class="grid gap-4" @submit.prevent="submit">
        <label>{{ t("page.guests.email") }}<n-input v-model:value="email" type="text" autocomplete="off" :input-props="{ type: 'email' }" /></label>
        <p v-if="reuse" role="status" class="aira-type-meta m-0">
          {{ t("page.guests.reuseName") }}
        </p>
        <label v-else>{{ t("common.labAliasLabel") }}<n-input v-model:value="displayName" :maxlength="255" :input-props="{ required: true }" /></label>
        <protocol-access-picker v-model="role" />
        <label>{{ t("page.guests.until") }}<n-date-picker v-model:value="until" type="datetime" clearable /></label>
        <p class="aira-type-meta">
          {{ t(email.trim() ? "page.guests.inviteHint" : "page.guests.linkInviteHint") }}
        </p>
        <n-button type="primary" attr-type="submit" :loading="busy" :disabled="!reuse && !displayName.trim()">
          {{ t("page.guests.create") }}
        </n-button>
      </form>
      <div v-else class="grid gap-3">
        <p role="status">
          {{ email.trim() ? t(`page.guests.${result.delivery}`, { email }) : t("page.guests.shareLink") }}
        </p>
        <label>{{ t("page.guests.singleUseLink") }}<n-input :value="result.url" readonly @focus="selectLink" /></label>
        <div class="flex flex-wrap gap-2">
          <n-button type="primary" @click="copyLink">
            {{ t("page.guests.copy") }}
          </n-button>
          <n-button @click="show = false">
            {{ t("common.close") }}
          </n-button>
        </div>
        <p v-if="copyStatus" role="status" class="aira-type-meta m-0">
          {{ t(`sharing.${copyStatus}`) }}
        </p>
      </div>
    </n-modal>
  </div>
</template>
