<template>
  <div class="profile__panel">
    <div class="profile__avatar">
      <n-avatar
        :size="287"
        round
        :src="userInfo?.avatar_url || '/images/avatar_default.svg'"
      />
    </div>

    <template v-if="userInfo">
      <div class="profile__info mt-4">
        <h1 class="profile__username break-words" data-testid="profile-name">
          {{ accountName }}
        </h1>
        <div class="profile__userid">
          @{{ userInfo?.username }}
        </div>
        <div v-if="organization && profileQuery" class="text-sm color-text-secondary break-words">{{ organization }}</div>
        <div v-if="!isCurrentUser" class="profile__alias">
          <span v-if="userAlias" class="profile__alias-text">
            {{ $t("common.userAliasLabel") }}: {{ userAlias }}
          </span>
          <n-button size="tiny" quaternary @click="openUserAliasDialog">
            {{ $t("common.setUserAlias") }}
          </n-button>
        </div>
      </div>

      <div v-if="userInfo?.bio" class="profile__bio mt-4">
        <n-p>{{ userInfo.bio }}</n-p>
      </div>

      <div v-if="userInfo?.email" class="profile__contacts">
        <div class="profile__contact">
          <n-icon size="24">
            <icon-ion-mail-outline />
          </n-icon>
          <span>{{ $t("common.email") }}: <a :href="`mailto:${userInfo.email}`">{{ userInfo.email }}</a></span>
        </div>
      </div>
    </template>
    <div v-else class="mt-12">
      <n-skeleton text :repeat="2" />
      <n-skeleton text style="width: 60%" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { useAccountName } from "@/composables/useAccountName"
import { setUserAlias } from "@/service/api/users"
import UpdateAliasModal from "@/views/labs/modules/lab/UpdateAliasModal.vue"
import { useClosableMessage } from "@airalogy/composables"
import { $t } from "@airalogy/shared/locales"
import { useDialog } from "naive-ui"
import { useProfileStore } from "../hooks/useProfileStore"

const { userInfo, isCurrentUser } = useProfileStore()!
const { accountName, organization, profileQuery } = useAccountName(() => userInfo.value)
const dialog = useDialog()
const message = useClosableMessage()

const userAlias = computed(() => userInfo.value?.user_alias || "")

function openUserAliasDialog() {
  if (!userInfo.value?.id) {
    return
  }

  const aliasRef = ref<InstanceType<typeof UpdateAliasModal>>()
  const dialogInstance = dialog.info({
    title: $t("common.setUserAlias"),
    content: () =>
      h(UpdateAliasModal, {
        ref: aliasRef,
        alias: userAlias.value,
        label: $t("common.userAliasLabel"),
        placeholder: $t("common.userAliasPlaceholder"),
        requiredMessage: $t("common.userAliasRequired"),
        required: false,
      }),
    positiveText: $t("common.save"),
    negativeText: $t("common.cancel"),
    showIcon: false,
    onPositiveClick: async () => {
      dialogInstance.loading = true
      try {
        const alias = await aliasRef.value?.getAlias()
        const trimmedAlias = (alias || "").trim()
        const { error } = await setUserAlias({ target_user_id: userInfo.value!.id, alias: trimmedAlias })
        if (error)
          throw new Error($t("common.personalNoteSaveFailed"))
        userInfo.value!.user_alias = trimmedAlias
        message.success($t("common.personalNoteSaved"))
      }
      catch (e) {
        message.error((e as Error).message)
        return false
      }
      finally {
        dialogInstance.loading = false
      }
    },
  })
}
</script>

<style lang="sass" scoped>
.profile
  &__panel
    display: flex
    flex-direction: column
    min-width: 0
    background: #fff
  &__avatar
    width: 287px
    height: 287px
    margin: 0 auto
    display: flex
    justify-content: center
    align-items: center

    :deep(.n-avatar)
      border: 1px solid #eee

  &__info
    display: flex
    flex-direction: column

  &__username
    font-size: 24px
    font-weight: 500
    color: #333333
    margin-bottom: 2px
    line-height: 34px

  &__userid
    font-size: 20px
    color: #666666
    margin-bottom: 16px
    line-height: 28px

  &__alias
    display: flex
    align-items: center
    gap: 8px
    margin-top: 6px

  &__alias-text
    font-size: 14px
    color: #667085

  &__bio
    font-size: 16px
    line-height: 1.5
    color: #333333
    margin: 0

  &__contacts
    display: flex
    flex-direction: column
    gap: 12px

  &__contact
    display: flex
    align-items: center
    gap: 6px
    color: #666666
    font-size: 16px

    :deep(.n-icon)
      color: #666666

@media (max-width: 1023px)
  .profile__panel
    display: grid
    grid-template-columns: 72px minmax(0, 1fr)
    gap: 8px 16px
    overflow-wrap: anywhere
  .profile__avatar
    width: 72px
    height: 72px
    margin: 0
    grid-row: 1 / 3
    :deep(.n-avatar)
      width: 72px !important
      height: 72px !important
  .profile__info
    margin: 0
  .profile__username
    font-size: 20px
    line-height: 28px
  .profile__userid
    font-size: 14px
    line-height: 20px
    margin-bottom: 0
  .profile__contacts
    grid-column: 2
  .profile__bio
    grid-column: 1 / -1
</style>
