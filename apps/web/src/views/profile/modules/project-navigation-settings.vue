<template>
  <n-card :title="$t('projectNav.personal')">
    <p class="mb-3 text-sm color-text-secondary">{{ $t('projectNav.accountHint') }}</p>
    <n-button @click="show = true">{{ $t('projectNav.chooseProject') }}</n-button>
    <n-modal v-model:show="show" preset="card" :title="$t('projectNav.chooseProject')" :style="{ width: 'min(450px, calc(100vw - 24px))' }">
      <loading-list-wrapper :fetcher="projects" :page-size="6">
        <template #default="{ data }">
          <router-link v-for="item in data" :key="item.id" :to="{ name: 'project-overview', params: { labUid: item.lab_uid, projectUid: item.uid }, query: { navigation: 'personal' } }" class="block rounded px-2 py-2 hover:bg-gray-100">
            <strong>{{ item.name }}</strong>
            <small v-if="!instanceStore.isSingleOrganization" class="ml-2 color-text-secondary">{{ item.lab_name || item.lab_uid }}</small>
          </router-link>
        </template>
        <template #empty><n-empty :description="$t('projectNav.noProjects')" /></template>
      </loading-list-wrapper>
    </n-modal>
  </n-card>
</template>

<script setup lang="ts">
import type { FetchPayload } from "@/components/common/loading-list-wrapper.vue"
import LoadingListWrapper from "@/components/common/loading-list-wrapper.vue"
import { fetchUserProjects } from "@/service/api/users"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"

const instanceStore = useInstanceStore()
const show = ref(false)
const auth = useAuthStore()
async function projects({ currentPage, currentPageSize, requestId }: FetchPayload) {
  const result = await fetchUserProjects(auth.userInfo.id, { page: currentPage, pageSize: currentPageSize }, requestId)
  return { list: result?.projects ?? [], total: result?.total_count ?? 0 }
}
</script>
