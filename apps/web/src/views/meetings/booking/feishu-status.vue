<script setup lang="ts">
import { useI18n } from "vue-i18n"
import { eligibleInvitees, invitePeople, meetingReceipt, type Receipt } from "./feishu"

const props = defineProps<{ id: string, manage?: boolean, status?: string | null }>()
const { t, locale } = useI18n()
const value = ref<Receipt>()
const busy = ref(false)
const people = ref<{ id: string, name: string }[]>()
const chosen = ref<string[]>([])
const inviteState = ref("")
async function invitations(send: boolean) {
  if (busy.value)
    return
  busy.value = true
  inviteState.value = ""
  try {
    if (send) {
      await invitePeople(props.id, chosen.value)
      people.value = undefined
      chosen.value = []
      inviteState.value = "inviteSent"
    }
    else {
      people.value = await eligibleInvitees(props.id)
    }
  }
  catch { inviteState.value = "inviteError" }
  finally { busy.value = false }
}
let serial = 0
async function load(action?: "refresh" | "sync") {
  const n = ++serial
  busy.value = true
  try {
    const item = await meetingReceipt(props.id, action)
    if (n === serial)
      value.value = item
  }
  catch {
    if (n === serial)
      value.value = { state: "unconfirmed", join_url: null, checked_at: null }
  }
  finally {
    if (n === serial)
      busy.value = false
  }
}
watch(() => [props.id, props.status], () => {
  value.value = undefined
  people.value = undefined
  chosen.value = []
  inviteState.value = ""
  void load()
}, { immediate: true })
onBeforeUnmount(() => {
  serial++
})
</script>

<template>
  <div class="receipt" aria-live="polite" data-testid="feishu-receipt">
    <span>{{ busy ? t("page.booking.syncBusy") : t(`page.booking.${value?.state || 'pending'}`) }}</span>
    <p v-if="value?.observed" class="observed">
      {{ t("page.booking.inCalendar") }} · {{ value.observed.title }}
      <template v-if="value.observed.start && value.observed.end">
        · {{ new Date(Number(value.observed.start) * 1000).toLocaleString(locale) }} – {{ new Date(Number(value.observed.end) * 1000).toLocaleString(locale) }}
      </template>
    </p>
    <small v-if="value?.checked_at">{{ t("page.booking.checked") }} {{ new Date(value.checked_at).toLocaleString(locale) }}</small>
    <div class="actions">
      <a v-if="value?.join_url && status !== 'cancelled'" :href="value.join_url" target="_blank" rel="noopener noreferrer">{{ t("page.booking.join") }} ↗</a>
      <template v-if="manage">
        <button v-if="value && !['synced', 'cancelled', 'link_pending'].includes(value.state)" type="button" :disabled="busy" @click="load('sync')">
          {{ t("page.booking.sync") }}
        </button>
        <button v-if="status === 'planned' && ['synced', 'link_pending'].includes(value?.state || '')" type="button" :disabled="busy" @click="invitations(false)">
          {{ t("page.booking.invite") }}
        </button>
        <button type="button" :disabled="busy" @click="load('refresh')">
          {{ t("page.booking.refresh") }}
        </button>
      </template>
    </div>
    <fieldset v-if="people">
      <legend>{{ t("page.booking.chooseInvitees") }}</legend>
      <p v-if="!people.length">
        {{ t("page.booking.noInvitees") }}
      </p>
      <label v-for="person in people" :key="person.id"><input v-model="chosen" type="checkbox" :value="person.id"> {{ person.name }} </label>
      <div class="actions">
        <button type="button" :disabled="busy || !chosen.length" @click="invitations(true)">
          {{ t("page.booking.sendInvite") }}
        </button>
        <button type="button" @click="people = undefined; chosen = []">
          {{ t("common.cancel") }}
        </button>
      </div>
    </fieldset>
    <small v-if="inviteState" role="status">{{ t(`page.booking.${inviteState}`) }}</small>
  </div>
</template>

<style scoped>
.receipt{flex:1 1 100%;border-top:1px solid #cedcef;padding-top:.7rem;display:grid;gap:.35rem;color:#334961}.actions{display:flex;gap:.5rem;flex-wrap:wrap}.actions button,.actions a{border-radius:6px;border:1px solid #acc1d9;padding:.4rem .7rem;background:white;color:#184f91}.actions a{color:white;background:#1957a0}.receipt small{color:#536479}
</style>
