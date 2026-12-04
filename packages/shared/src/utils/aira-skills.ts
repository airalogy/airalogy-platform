import type { I18nKey } from "../types/i18n-key"
import manifest from "../../../../apps/api/app/aira_skills.json"

// Infer the public types from the catalog without a declaration import outside the package.
const catalog = { ...manifest }
export type AiraSkillId = keyof typeof catalog

/** API-relative POST operation. Domain clients retain their typed payloads and responses. */
export function airaSkillPath(id: AiraSkillId, params: Record<string, string> = {}): string {
  return catalog[id].path.replace(/\{(\w+)\}/g, (_, key: string) => {
    const value = params[key]
    if (!value || value === "." || value === "..")
      throw new Error(`Missing or invalid ${key} for Aira skill ${id}`)
    return encodeURIComponent(value)
  })
}

type Catalog = typeof catalog
export type AiraChatSkill = { [K in AiraSkillId]: Catalog[K] extends { chat_label: string } ? K : never }[AiraSkillId]

export function chatEntries(scene: string, aiEnabled: boolean) {
  return (Object.keys(catalog) as AiraSkillId[])
    .filter((id): id is AiraChatSkill => "chat_label" in catalog[id])
    .filter((id) => {
      const skill = catalog[id]
      return skill.scenes.includes(scene) && (aiEnabled || ("available_without_ai" in skill && skill.available_without_ai))
    })
    .map(id => ({ id, label: catalog[id].chat_label as I18nKey }))
}

/** Embedded chat providers supply their own chat base URL. */
export function chatSkillEndpoint(base: string, id: "question-answer" | "record-fill" | "dictation") {
  return base.replace(/\/$/, "") + airaSkillPath(id).slice("/chats".length)
}

/** User-facing descriptions of registered platform skills, independent of the current resource permissions. */
export function skillDirectory(language: "en" | "zh") {
  return (Object.keys(catalog) as AiraSkillId[]).map((id) => {
    const { group, location, title, inputs, result } = catalog[id].discovery
    return { id, mode: catalog[id].mode, group, location, title: title[language], inputs: inputs[language], result: result[language] }
  })
}
