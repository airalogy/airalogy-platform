<template>
  <div class="phone-signup-container">
    <div v-if="currentStep === 1">
      <div class="step-hint mb-2">
        <span class="text-xs text-gray-400">{{ $t("page.login.phoneSignUp.step1") }}</span>
      </div>
      <verify-phone-step
        v-model="stepPhoneData"
        type="signup"
        :show-back="false"
        :confirm-button="$t('page.login.phoneSignUp.verifyButton')"
        :user-data="{}"
        @confirm="handlePhoneVerified"
      />
    </div>

    <div v-if="currentStep === 2">
      <div class="step-hint mb-2">
        <span class="text-xs text-gray-400">{{ $t("page.login.phoneSignUp.step2") }}</span>
      </div>
      <n-alert type="success" class="mb-5">
        {{ $t("page.login.phoneSignUp.phoneVerified", { phone: verifiedPhoneLabel }) }}
      </n-alert>
      <account-credentials-step
        v-model="stepAccountData"
        show-back
        :email-readonly="Boolean(invitation?.email)"
        :email-optional="instanceStore.isSingleOrganization && !invitation?.email"
        @next="handleAccountCredentialsComplete"
        @back="currentStep = 1"
      />
    </div>

    <div v-if="currentStep === 3">
      <div class="step-hint mb-2">
        <span class="text-xs text-gray-400">
          {{ $t("page.login.phoneSignUp.step3") }} • {{ $t("page.login.phoneSignUp.finalStep") }}
        </span>
      </div>
      <user-info-step
        :assigned-name="!!invitation?.has_display_name"
        :single="instanceStore.isSingleOrganization"
        v-model="stepProfileData"
        :loading="authStore.loginLoading || invitationLoading"
        :next-label="$t('page.login.phoneSignUp.confirmButton')"
        @next="handleSignupComplete"
        @back="currentStep = 2"
      />
    </div>

    <div class="mt-6 w-full text-center">
      <span>{{ $t("page.login.common.alreadyHaveAccount") }}</span>
      <n-button
        quaternary
        class="mt-4 underline !hover:text-primary"
        @click="signIn"
      >
        {{ $t("page.login.emailLogin.confirm") }}
      </n-button>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { CountryData } from "@airalogy/shared/constants/country-code"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"
import { useClosableMessage } from "@airalogy/composables"
import { countryData } from "@airalogy/shared/constants/country-code"
import { $t } from "@airalogy/shared/locales"
import AccountCredentialsStep from "./account-credentials-step.vue"
import UserInfoStep from "./user-info-step.vue"
import { useSignupInvitation } from "./useSignupInvitation"
import VerifyPhoneStep from "./verify-phone-step.vue"

interface AccountData {
  email: string
  password: string
  confirmPassword: string
}

interface ProfileData {
  username: string
  displayName: string
}

interface PhoneData {
  phone: string
  fullPhone?: string
  country?: CountryData | null
}

interface VerifiedPhoneData extends Partial<PhoneData> {
  countryCode?: string
  signupVerificationToken?: string
}

interface CompleteFormModel extends AccountData, ProfileData {
  signupVerificationToken: string
  inviteToken?: string
}

defineOptions({
  name: "PhoneSignUp",
})

const emit = defineEmits<{
  (e: "sign-up:password", val: CompleteFormModel): void
}>()

const authStore = useAuthStore()
const instanceStore = useInstanceStore()
const message = useClosableMessage()

const currentStep = ref(1)
const signupVerificationToken = ref("")
const verifiedCountryCode = ref("")
const stepAccountData = ref<AccountData>({
  email: "",
  password: "",
  confirmPassword: "",
})
const stepProfileData = ref<ProfileData>({
  username: "",
  displayName: "",
})
const stepPhoneData = ref<PhoneData>({
  phone: "",
  country: countryData.find(country => country.isoCode === "CN") || null,
})
const { inviteToken, invitation, invitationLoading, signIn } = useSignupInvitation((email) => {
  stepAccountData.value.email = email
})
const verifiedPhoneLabel = computed(() => {
  const dialCode = verifiedCountryCode.value ? `+${verifiedCountryCode.value}` : ""
  return `${dialCode} ${stepPhoneData.value.phone}`.trim()
})

function handlePhoneVerified(data: VerifiedPhoneData) {
  if (!data.signupVerificationToken || !data.countryCode) {
    return
  }
  signupVerificationToken.value = data.signupVerificationToken
  verifiedCountryCode.value = data.countryCode
  currentStep.value = 2
}

function handleAccountCredentialsComplete(data: AccountData) {
  stepAccountData.value = data
  currentStep.value = 3
}

async function handleSignupComplete(data: ProfileData) {
  stepProfileData.value = data
  const payload: CompleteFormModel = {
    ...stepAccountData.value,
    ...stepProfileData.value,
    displayName: invitation.value?.has_display_name ? "" : stepProfileData.value.displayName,
    signupVerificationToken: signupVerificationToken.value,
    inviteToken: inviteToken.value || undefined,
  }
  const result = await authStore.signup("phone", payload)
  if (result === true) {
    message.success($t("page.login.phoneSignUp.success"))
    emit("sign-up:password", payload)
    return
  }

  const detail = (result as any)?.response?.data?.detail
  message.error(typeof detail === "string" ? detail : $t("page.login.phoneSignUp.failure"))
  if (detail === "Signup phone verification is invalid or expired") {
    signupVerificationToken.value = ""
    currentStep.value = 1
  }
}
</script>

<style scoped lang="sass">
@use "../styles/common" as *

.phone-signup-container
  width: 100%

.step-hint
  font-weight: 400

:deep(.n-input-wrapper)
  width: 100%
</style>
