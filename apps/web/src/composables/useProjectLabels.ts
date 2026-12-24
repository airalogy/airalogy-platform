import { useInstanceStore } from "@/store/modules/instance"

interface Project {
  id: string | number
  name: string
  uid: string
  lab_name?: string | null
  lab_uid: string
}

// Only presentation changes. Keep the organization in route parameters and API scopes.
export function useProjectLabels() {
  const instance = useInstanceStore()

  function projectPath(organization?: string | null, project?: string | null) {
    if (!project)
      return organization || ""
    return instance.isSingleOrganization || !organization ? project : `${organization} / ${project}`
  }

  function projectChoices(projects: readonly Project[]) {
    const labels = projects.map(p => projectPath(p.lab_name || p.lab_uid, p.name || p.uid))
    const counts = new Map<string, number>()
    for (const label of labels)
      counts.set(label, (counts.get(label) ?? 0) + 1)
    return projects.map((project, index) => {
      const label = labels[index]!
      return {
        value: String(project.id),
        label: counts.get(label)! > 1 ? `${label} (${project.uid})` : label,
      }
    })
  }

  return { projectPath, projectChoices }
}
