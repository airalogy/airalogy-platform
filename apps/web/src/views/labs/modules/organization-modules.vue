<script setup lang="ts">
import { type ModuleItem, useOrganizationModules } from "@/store/modules/organizationModules"
import ControlsIcon from "~icons/tabler/adjustments-horizontal"
import ArrowIcon from "~icons/tabler/arrow-down"
import ChevronIcon from "~icons/tabler/chevron-down"
import { useDialog, useMessage } from "naive-ui"
import { useI18n } from "vue-i18n"

const props = defineProps<{ id: string }>()
const features = useOrganizationModules()
const { t } = useI18n()
const dialog = useDialog()
const message = useMessage()
const route = useRoute()
const expanded = ref(route.query.panel === "modules")
watch(() => route.query.panel, (panel) => {
  if (panel === "modules")
    expanded.value = true
})
const current = computed(() => features.catalog?.organization_id === props.id ? features.catalog : undefined)
const groups = computed(() => {
  const result = new Map<string, ModuleItem[]>()
  for (const item of current.value?.items ?? []) {
    const items = result.get(item.group) ?? []
    items.push(item)
    result.set(item.group, items)
  }
  return [...result]
})
function label(key: string) {
  return t(`moduleCenter.names.${key}`)
}
function status(item: ModuleItem) {
  if (item.control === "fixed")
    return t("moduleCenter.locked")
  if (item.missing.length)
    return t("moduleCenter.needs", { module: label(item.missing[0]) })
  if (!item.ready)
    return t("moduleCenter.setup")
  if (item.key === "kits")
    return t("moduleCenter.configured")
  return t(item.enabled ? "moduleCenter.enabled" : "moduleCenter.disabled")
}
function configure(key: string) {
  const panel = document.getElementById(`configure-${key}`)
  panel?.focus({ preventScroll: true })
  panel?.scrollIntoView({ block: "start" })
}
function toggle(item: ModuleItem) {
  const catalog = current.value
  if (!catalog?.can_manage || features.saving)
    return
  const { revision, organization_id: id } = catalog
  async function apply() {
    if (current.value?.organization_id !== id)
      return
    const outcome = await features.change(item.key, !item.enabled, revision)
    if (outcome === "saved")
      message.success(t("moduleCenter.saved"))
    else if (outcome)
      message.error(t(`moduleCenter.${outcome}`))
  }
  if (!item.enabled) {
    void apply()
    return
  }
  const extra = ["meetings", "automation", "reports", "inventory"].includes(item.key) ? t(`moduleCenter.${item.key}Off`) : ""
  dialog.warning({
    title: t("moduleCenter.confirm", { module: label(item.key) }),
    content: [t("moduleCenter.retention"), extra].join(" "),
    positiveText: t("moduleCenter.off"),
    negativeText: t("common.cancel"),
    onPositiveClick: apply,
  })
}
</script>

<template>
  <section class="modules" data-testid="module-center">
    <button type="button" class="toggle" aria-controls="module-directory" :aria-expanded="expanded" @click="expanded = !expanded">
      <span class="icon"><controls-icon aria-hidden="true" /></span>
      <span class="intro">
        <strong>{{ t("moduleCenter.title") }}</strong>
        <span>{{ t("moduleCenter.description") }}</span>
      </span>
      <span class="action">{{ t(expanded ? "moduleCenter.hide" : "moduleCenter.show") }} <chevron-icon aria-hidden="true" /></span>
    </button>
    <div v-show="expanded" id="module-directory">
      <div v-if="features.failed" role="alert">
        {{ t("moduleCenter.failed") }}
        <n-button size="small" @click="features.refresh">{{ t("common.retry") }}</n-button>
      </div>
      <n-skeleton v-else-if="!current" :repeat="3" text />
      <template v-else>
        <p class="note">{{ t("moduleCenter.scope") }} {{ t("moduleCenter.retention") }}</p>
        <section v-for="[group, items] in groups" :key="group" class="group">
          <h3>{{ t(`moduleCenter.group.${group}`) }}</h3>
          <div v-for="item in items" :key="item.key" class="feature" :data-testid="`module-${item.key}`">
            <div class="copy">
              <strong>{{ label(item.key) }}</strong>
              <span>{{ t(item.layer === "core" ? "moduleCenter.core" : `moduleCenter.permission.${item.permission}`) }}</span>
              <span v-if="!item.ready">{{ t("moduleCenter.integrationHint") }}</span>
            </div>
            <div class="controls">
              <span :class="{ active: item.enabled && item.control !== 'fixed' && item.key !== 'kits' }">{{ status(item) }}</span>
              <button v-if="item.control === 'settings'" type="button" class="action" :aria-label="`${t('moduleCenter.manage')} ${label(item.key)}`" @click="configure(item.key)">
                {{ t("moduleCenter.manage") }} <arrow-icon aria-hidden="true" />
              </button>
              <n-switch
                v-else-if="item.control === 'switch'" :value="item.enabled" :aria-label="label(item.key)"
                :disabled="!current.can_manage || !!features.saving || !item.ready || !!item.missing.length"
                :loading="features.saving === item.key" @update:value="toggle(item)"
              />
            </div>
          </div>
        </section>
      </template>
    </div>
  </section>
</template>

<style scoped>
.modules { margin: 0 0 20px; border: 1px solid #dbe3ef; border-radius: 12px; background: white; container-type: inline-size; }
.toggle, .feature, .controls, .action, .icon { display: flex; align-items: center; gap: 12px; }
.toggle { text-align: start; padding: 18px 20px; width: 100%; border-radius: 12px; }
.toggle:hover { background: #f7faff; }
.icon { background: #edf4ff; color: #1661c7; border-radius: 10px; width: 38px; height: 38px; justify-content: center; flex: none; font-size: 21px; }
.intro, .copy { display: grid; gap: 3px; flex: 1; min-width: 0; }
strong { color: #223249; font-size: 15px; font-weight: 600; }
.intro strong { font-size: 18px; }
.intro span, .copy span, .controls, .note { font-size: 13px; line-height: 1.55; color: #53657e; }
.action { color: #155fc1; gap: 5px; min-height: 36px; font-size: 14px; }
.action:hover { text-decoration: underline; }
[aria-expanded=true] .action svg { transform: rotate(180deg); }
#module-directory { padding: 0 20px 12px; }
.note { background: #f3f7fc; border-radius: 8px; padding: 10px 12px; margin: 0; }
.group { margin-top: 20px; }
h3 { font-size: 14px; font-weight: 600; color: #38506f; margin: 0; padding-bottom: 6px; border-bottom: 1px solid #dce5ef; }
.feature { padding: 12px 0; min-height: 66px; }
.feature + .feature { border-top: 1px solid #edf1f6; }
.active { color: #137052; }
.controls { text-align: end; max-width: 48%; }
@container (max-width: 520px) {
  .toggle { padding: 14px; align-items: start; }
  .icon { display: none; }
  .action { min-height: 30px; }
  #module-directory { padding: 0 14px 10px; }
  .controls { flex-direction: column-reverse; align-items: end; gap: 4px; max-width: 38%; }
  .controls .action { min-height: 36px; }
}
</style>
