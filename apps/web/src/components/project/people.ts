import type { ProjectPerson } from "@/service/api/project-people"
import type { WorkContent } from "@/service/api/project-work"
import type { Ref } from "vue"

export interface MemberChoice {
  id: string
  name: string
  username?: string
}

// Account keys cover members who have not yet been assigned work and legacy
// drafts. A linked person has only one selection even if both IDs are returned.
export function assigneeKey(row: WorkContent) {
  if (row.assignee_person_id)
    return `person:${row.assignee_person_id}`
  return row.assignee_user_id ? `user:${row.assignee_user_id}` : null
}
export function collaboratorKeys(row: WorkContent) {
  return [...row.collaborator_ids.map(id => `user:${id}`), ...row.collaborator_person_ids.map(id => `person:${id}`)]
}
export function setAssignee(row: WorkContent, value: string | string[] | null) {
  const key = typeof value === "string" ? value : ""
  row.assignee_person_id = key.startsWith("person:") ? key.slice(7) : null
  row.assignee_user_id = key.startsWith("user:") ? key.slice(5) : null
}
export function setCollaborators(row: WorkContent, value: string | string[] | null) {
  const keys = Array.isArray(value) ? value : []
  row.collaborator_ids = keys.filter(v => v.startsWith("user:")).map(v => v.slice(5))
  row.collaborator_person_ids = keys.filter(v => v.startsWith("person:")).map(v => v.slice(7))
}

export function nameKey(value: string) {
  return value.normalize("NFKC").trim().replace(/\s+/g, " ").toLowerCase()
}

export function ambiguousName(person: ProjectPerson, people: ProjectPerson[]) {
  return people.some(p => p.id !== person.id
    && nameKey(p.display_name || p.name) === nameKey(person.display_name || person.name)
    && nameKey(p.organization) === nameKey(person.organization))
}

export function contactLabel(person: ProjectPerson, people: ProjectPerson[]) {
  const label = [person.display_name || person.name, person.organization].filter(Boolean).join(" · ")
  return ambiguousName(person, people) ? `${label} · #${person.id.slice(-6)}` : label
}

export function memberLabel(member: MemberChoice, person?: ProjectPerson) {
  return [member.name, member.username && `(@${member.username})`, person && person.name !== member.name && person.name, person?.organization].filter(Boolean).join(" ")
}

export function personOptions(people: ProjectPerson[], members: MemberChoice[]) {
  const linked = new Map(people.filter(p => p.user_id).map(p => [p.user_id, p]))
  return [
    ...members.map(m => ({ value: `user:${m.id}`, label: memberLabel(m, linked.get(m.id)) })),
    ...people.filter(p => !p.user_id || !members.some(m => m.id === p.user_id))
      .map(p => ({ value: p.user_id ? `user:${p.user_id}` : `person:${p.id}`, label: contactLabel(p, people) })),
  ]
}

export function usePersonUpdates(projectId: () => string | undefined, people: Ref<ProjectPerson[]>) {
  function receive(event: Event) {
    const person = (event as CustomEvent<ProjectPerson>).detail
    if (person.project_id !== projectId())
      return
    const index = people.value.findIndex(p => p.id === person.id)
    if (index < 0)
      people.value.push(person)
    else people.value[index] = person
  }
  onMounted(() => window.addEventListener("airalogy:project-person-saved", receive))
  onBeforeUnmount(() => window.removeEventListener("airalogy:project-person-saved", receive))
}
