import type { KnowledgeKind } from "@/service/api/knowledge"
import type { ExecutorApprovalPolicy } from "@/service/api/research-executor-bindings"
import { $t } from "@airalogy/shared/locales"
import { useI18n } from "vue-i18n"

const policies: Record<ExecutorApprovalPolicy, I18n.I18nKey> = {
  always_ask: "page.research.policyAlwaysAsk",
  allow_read_only: "page.research.policyAllowReadOnly",
  deny: "page.research.policyDeny",
}

const knowledgeKinds: Record<KnowledgeKind, I18n.I18nKey> = {
  reference: "page.knowledge.kindReference",
  note: "page.knowledge.kindNote",
  method: "page.knowledge.kindMethod",
  decision: "page.knowledge.kindDecision",
  finding: "page.knowledge.kindFinding",
}

export function executorPolicyLabel(policy: ExecutorApprovalPolicy) {
  return $t(Object.hasOwn(policies, policy) ? policies[policy] : "page.research.unknownPolicy")
}

export function knowledgeKindLabel(kind: KnowledgeKind) {
  return $t(Object.hasOwn(knowledgeKinds, kind) ? knowledgeKinds[kind] : "page.research.unknownKnowledgeKind")
}

const capabilities = new Map<string, I18n.I18nKey>([
  ["human:structured-work", "page.research.structuredHumanWork"],
  ["tool:knowledge.search", "page.research.searchKnowledge"],
  ["tool:literature.search", "page.research.searchLiterature"],
  ["tool:literature.resolve_doi", "page.research.resolveDoi"],
  ["tool:aira.specialist", "page.research.askSpecialist"],
  ["wait:data_asset.ready", "page.research.waitDataAsset"],
  ["wait:research_file.received", "page.research.waitResearchFile"],
  ["wait:external_service.finished", "page.research.waitExternalService"],
  ["wait:resource.available", "page.research.resourceAvailable"],
])

export function capabilityLabel(key: string, name?: string) {
  const message = capabilities.get(key)
  return message ? $t(message) : name || key
}

export function toolLabel(key: string, name?: string) {
  return capabilityLabel(`tool:${key}`, name || key)
}

const toolHints = new Map<string, I18n.I18nKey>([
  ["knowledge.search", "page.research.searchKnowledgeHint"],
  ["literature.search", "page.research.searchLiteratureHint"],
  ["literature.resolve_doi", "page.research.resolveDoiHint"],
  ["aira.specialist", "page.research.askSpecialistHint"],
])

export function toolHint(tool: { key: string, description: string }) {
  const message = toolHints.get(tool.key)
  return message ? $t(message) : tool.description
}

interface TaskEnvironment {
  protocols: { id: string, name: string }[]
  services: { key: string, name: string }[]
  compute: { key: string, name: string }[]
}

export function bindingLabel(key: string, environment: TaskEnvironment) {
  const protocol = environment.protocols.find(item => `protocol:${item.id}` === key)
  const service = environment.services.find(item => item.key === key)
  const compute = environment.compute.find(item => item.key === key)
  return capabilityLabel(key, protocol?.name || service?.name || compute?.name)
}

export function executorTypeLabel(type: string) {
  switch (type) {
    case "platform_tool": return $t("page.research.platformWorker")
    case "external_event": return $t("page.research.externalEvent")
    case "compute_runner": return $t("page.research.computeRunnerLabel")
    case "instrument_gateway": return $t("page.research.instrumentGatewayExecutor")
    case "service_provider": return $t("page.research.serviceProviderExecutor")
    case "human": return $t("page.research.humanExecutor")
    default: return type
  }
}

// A task can outlive the version that wrote its snapshot or event log.
// Resolve known values in the current locale and keep unknown IDs out of the copy.
export function useResearchLabels() {
  const { te } = useI18n({ useScope: "global" })

  function label(group: string, value: string, fallback: I18n.I18nKey) {
    const key = `page.research.${group}.${value}` as I18n.I18nKey
    return $t(/^[a-z][a-z0-9_]*$/.test(value) && te(key) ? key : fallback)
  }

  return {
    stageLabel: (stage: unknown) => typeof stage === "string" && stage
      ? label("airaStages", stage, "page.research.unknownStage")
      : $t("page.research.notStarted"),
    eventLabel: (kind: string) => label("event", kind.replaceAll(".", "_"), "page.research.otherEvent"),
    reservationLabel: (status: string) => label("reservationStatus", status, "page.research.unknownReservation"),
    actionKindLabel: (kind: string) => label("actionKind", kind, "page.research.otherAction"),
    dataAssetKindLabel: (kind: string) => label("dataAssetKind", kind, "page.research.dataAsset"),
  }
}

// The preview contract returns English sentences, including in older snapshots.
// Only translate recognized effects. Never discard unfamiliar audit information.
export function usePreviewEffectLabel() {
  const { getLocaleMessage } = useI18n({ useScope: "global" })
  const { previewEffects } = (getLocaleMessage("en-US") as unknown as I18n.Schema).page.research
  const keys = new Map(Object.entries(previewEffects).map(([key, text]) => [text, `page.research.previewEffects.${key}` as I18n.I18nKey]))
  return (text: string) => {
    const count = text.match(/\b\d+\b/)?.[0]
    const key = keys.get(count ? text.replace(count, "{count}") : text)
    if (!key)
      return text
    return count ? $t(key, { count }) : $t(key)
  }
}
