<script setup lang="ts">
import type { MeetingRoom, MeetingRoomDetails } from "@/service/api/meeting-rooms"
import { SettingsCard } from "@/components/common/settings"
import { listMeetingRooms, roomErrorKey, saveMeetingRoom } from "@/service/api/meeting-rooms"
import { useI18n } from "vue-i18n"

const props = defineProps<{ labId: string }>()
const { t } = useI18n()
const tr = (key: string) => t(`page.booking.${key}`)
const rooms = ref<MeetingRoom[]>([])
const loading = ref(true)
const busy = ref(false)
const error = ref("")
const editing = ref<string | null>(null)
const blank = (): MeetingRoomDetails => ({ name: "", address: "", capacity: null, active: true })
const form = reactive(blank())
async function load() {
  loading.value = true
  error.value = ""
  try {
    rooms.value = await listMeetingRooms(props.labId, { manage: true })
  }
  catch { error.value = tr("roomLoadFailed") }
  finally { loading.value = false }
}
onMounted(load)
function edit(room?: MeetingRoom) {
  editing.value = room?.id || ""
  error.value = ""
  Object.assign(form, room || blank())
}
async function save() {
  if (busy.value || !form.name.trim())
    return
  busy.value = true
  error.value = ""
  try {
    await saveMeetingRoom(props.labId, { name: form.name.trim(), address: form.address.trim(), capacity: form.capacity, active: form.active }, editing.value || undefined)
    editing.value = null
    await load()
  }
  catch (e) { error.value = tr(roomErrorKey(e) || "roomSaveFailed") }
  finally { busy.value = false }
}
</script>

<template>
  <settings-card :title="tr('roomDirectory')" :description="tr('directoryHint')" data-testid="meeting-room-settings">
    <div v-if="!loading" class="grid gap-3">
      <p v-if="!rooms.length && !error" class="text-gray-600">
        {{ tr("directoryEmpty") }}
      </p>
      <div v-for="r in rooms" :key="r.id" class="flex flex-wrap items-center justify-between gap-2 border-b border-gray-200 py-2">
        <div>
          <strong>{{ r.name }}</strong><p class="text-sm text-gray-600">
            {{ [r.address, r.capacity ? t('page.booking.seats', { n: r.capacity }) : '', r.active ? '' : tr('roomInactive')].filter(Boolean).join(' · ') }}
          </p>
        </div>
        <n-button size="small" :disabled="editing !== null" @click="edit(r)">
          {{ tr("editRoom") }}
        </n-button>
      </div>
      <n-button v-if="editing === null" class="justify-self-start" type="primary" secondary @click="edit()">
        {{ tr("addRoom") }}
      </n-button>
      <form v-else class="room-form" @submit.prevent="save">
        <label>{{ tr("roomName") }}<n-input v-model:value="form.name" :input-props="{ 'aria-label': tr('roomName') }" maxlength="100" /></label>
        <label>{{ tr("address") }}<n-input v-model:value="form.address" :input-props="{ 'aria-label': tr('address') }" maxlength="180" /></label>
        <label>{{ tr("capacity") }}<n-input-number v-model:value="form.capacity" :min="1" :max="100000" :precision="0" /></label>
        <label v-if="editing"><n-checkbox v-model:checked="form.active">{{ tr("roomEnabled") }}</n-checkbox></label>
        <div class="flex gap-2">
          <n-button attr-type="submit" type="primary" :loading="busy" :disabled="!form.name.trim()">
            {{ t("common.save") }}
          </n-button><n-button :disabled="busy" @click="editing = null">
            {{ t("common.cancel") }}
          </n-button>
        </div>
      </form>
    </div>
    <p v-if="error" role="alert">
      {{ error }} <button v-if="editing === null" type="button" class="text-primary" @click="load">
        {{ tr("refresh") }}
      </button>
    </p>
  </settings-card>
</template>

<style scoped>
.room-form{display:grid;gap:.75rem;max-width:38rem;padding:1rem;border:1px solid #cdd9e6;border-radius:8px;background:#f8faff}
.room-form label{display:grid;gap:.25rem}
</style>
