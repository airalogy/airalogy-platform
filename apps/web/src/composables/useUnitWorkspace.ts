import type { LabOrganizationalUnit } from "@/service/api/access"
import { $t } from "@/locales"
import { request } from "@/service/request"
import { useAuthStore } from "@/store/modules/auth"
import { useInstanceStore } from "@/store/modules/instance"
import { defineStore } from "pinia"
import { computed, h, ref, watch } from "vue"

type DirectoryUnit = Pick<LabOrganizationalUnit, "id" | "parent_unit_id" | "name" | "type_label" | "unit_type" | "uid"> & { assignable: boolean }

/** Shared filter, scoped to the signed-in session. Only server-side ACLs authorize reads. */
export const useUnitWorkspace = defineStore("unit-workspace", () => {
  const instance = useInstanceStore()
  const auth = useAuthStore()
  const labId = computed(() => instance.isSingleLab && instance.isStructuredLab && auth.isLogin ? instance.lab?.id : undefined)
  const units = ref<DirectoryUnit[]>([])
  const selected = ref<number | null>(null)
  const descendants = ref(true)
  const shared = ref(false)
  const failed = ref(false)
  let generation = 0
  const directory = computed(() => new Map(units.value.map(unit => [unit.id, unit])))
  function label(id?: number | null) {
    if (!id)
      return $t("page.labs.access.unitRoot")
    const path: string[] = []
    let unit = directory.value.get(id)
    while (unit && path.length < 32) {
      path.unshift(unit.name)
      unit = directory.value.get(unit.parent_unit_id ?? 0)
    }
    return path.join(" / ")
  }
  // Put the selected name first when the path may be longer than the control.
  function displayLabel(id?: number | null) {
    const unit = id ? directory.value.get(id) : undefined
    if (!unit?.parent_unit_id)
      return label(id)
    const parent = directory.value.get(unit.parent_unit_id)
    return parent ? `${unit.name} · ${parent.name}` : unit.name
  }

  function renderLabel(option: { value?: string | number }, selected: boolean) {
    const id = Number(option.value)
    const unit = directory.value.get(id)
    const path = label(id)
    const caption = !selected && unit?.parent_unit_id
      ? `${unit.name} · ${label(unit.parent_unit_id)}`
      : displayLabel(id)
    return h("span", { title: path }, caption)
  }

  const choices = computed(() => units.value.map(unit => ({ label: label(unit.id), value: unit.id, disabled: !unit.assignable })).sort((a, b) => a.label.localeCompare(b.label)))
  const options = computed(() => [{ label: label(0), value: 0 }, ...choices.value.map(({ label, value }) => ({ label, value }))])
  const filter = computed(() => selected.value === null || !labId.value
    ? undefined
    : { labId: labId.value, unitId: selected.value, includeDescendants: descendants.value, includeShared: shared.value && selected.value > 0 })
  const params = computed(() => filter.value && ({
    unit_id: filter.value.unitId,
    include_descendants: filter.value.includeDescendants,
    include_shared: filter.value.includeShared,
  }))
  function select(value: number | null) {
    selected.value = value
    shared.value = false
    descendants.value = true
  }
  async function reload() {
    const run = ++generation
    if (!labId.value)
      return
    try {
      const { data } = await request<{ units: DirectoryUnit[] }>({ url: `/access/labs/${labId.value}/unit-directory` })
      if (run !== generation)
        return
      units.value = data?.units ?? []
      failed.value = !data
      if (data && selected.value && !directory.value.has(selected.value))
        select(null)
    }
    catch {
      if (run === generation)
        failed.value = true
    }
  }
  watch([labId, () => auth.userInfo.id, () => auth.token], () => {
    units.value = []
    failed.value = false
    select(null)
    void reload()
  }, { immediate: true })
  return { labId, selected, units, choices, options, directory, label, displayLabel, renderLabel, descendants, shared, failed, filter, params, select, reload }
})
