import type { App, ComputedRef, InjectionKey, MaybeRefOrGetter } from 'vue'
import { computed, inject, provide, toValue } from 'vue'

export const AIRA_SUPPORTED_LOCALES = ['en-US', 'zh-CN'] as const

export type AiraLocale = typeof AIRA_SUPPORTED_LOCALES[number]

export interface AiraMessages {
  changeStatus: {
    applied: string
    viewChanges: string
    undo: string
    undoing: string
  }
  changeReview: {
    title: string
    summary: string
    technicalDiff: string
    close: string
    applyChanges: string
    applying: string
    safeHint: string
    reviewHint: string
    fileCount: string
    safe: string
    warning: string
    destructive: string
    created: string
    modified: string
    deleted: string
  }
  diff: {
    details: string
    modeHint: string
    inline: string
    sideBySide: string
    fallback: string
  }
  files: {
    aimd: string
    model: string
    assigner: string
    toml: string
  }
  fileSummary: {
    created: string
    modified: string
    deleted: string
  }
  common: {
    warnings: string
    executionLog: string
  }
}

export type DeepPartial<T> = {
  [Key in keyof T]?: T[Key] extends object ? DeepPartial<T[Key]> : T[Key];
}

export type AiraMessageOverrides = Partial<Record<AiraLocale, DeepPartial<AiraMessages>>>
export type AiraMessageParams = Record<string, string | number>

type LeafPaths<T> = {
  [Key in keyof T & string]: T[Key] extends string
    ? Key
    : T[Key] extends object
      ? `${Key}.${LeafPaths<T[Key]>}`
      : never;
}[keyof T & string]

export type AiraMessageKey = LeafPaths<AiraMessages>

export interface AiraI18nOptions {
  locale?: MaybeRefOrGetter<string | null | undefined>
  messages?: MaybeRefOrGetter<AiraMessageOverrides | null | undefined>
}

export interface AiraI18n {
  locale: ComputedRef<AiraLocale>
  messages: ComputedRef<AiraMessages>
  t: (key: AiraMessageKey, params?: AiraMessageParams) => string
}

export interface AiraI18nPlugin extends AiraI18n {
  install: (app: App) => void
}

const EN_US_MESSAGES: AiraMessages = {
  changeStatus: {
    applied: 'AI changes applied',
    viewChanges: 'View changes',
    undo: 'Undo',
    undoing: 'Undoing…',
  },
  changeReview: {
    title: 'Review AI changes',
    summary: 'Change summary',
    technicalDiff: 'Technical diff',
    close: 'Close',
    applyChanges: 'Apply changes',
    applying: 'Applying…',
    safeHint: 'The change set passed deterministic checks.',
    reviewHint: 'This change set needs your attention before it is applied.',
    fileCount: '{count} file(s)',
    safe: 'Safe',
    warning: 'Warning',
    destructive: 'Destructive',
    created: 'Created',
    modified: 'Modified',
    deleted: 'Deleted',
  },
  diff: {
    details: 'View detailed differences',
    modeHint: 'Line changes are highlighted below',
    inline: 'Inline',
    sideBySide: 'Side by side',
    fallback: 'No diff is available.',
  },
  files: {
    aimd: 'Experimental flow and record fields',
    model: 'Data model and validation',
    assigner: 'Automatic calculation rules',
    toml: 'Protocol information',
  },
  fileSummary: {
    created: 'Created {file} with {added} added line(s).',
    modified: 'Updated {file}: {added} line(s) added and {removed} line(s) removed.',
    deleted: 'Deleted {file}, removing {removed} line(s).',
  },
  common: {
    warnings: 'Warnings',
    executionLog: 'Execution log',
  },
}

const ZH_CN_MESSAGES: AiraMessages = {
  changeStatus: {
    applied: '已自动应用 AI 修改',
    viewChanges: '查看变更',
    undo: '撤销',
    undoing: '正在撤销…',
  },
  changeReview: {
    title: '审核 AI 修改',
    summary: '变更摘要',
    technicalDiff: '技术差异',
    close: '关闭',
    applyChanges: '应用变更',
    applying: '正在应用…',
    safeHint: '这组变更已通过确定性检查。',
    reviewHint: '这组变更需要确认后才能应用。',
    fileCount: '{count} 个文件',
    safe: '安全',
    warning: '警告',
    destructive: '破坏性变更',
    created: '已新建',
    modified: '已修改',
    deleted: '已删除',
  },
  diff: {
    details: '查看详细差异',
    modeHint: '下方已高亮具体行变更',
    inline: '行内对比',
    sideBySide: '左右对比',
    fallback: '暂无可显示的差异。',
  },
  files: {
    aimd: '实验流程与记录字段',
    model: '数据模型与校验',
    assigner: '自动计算规则',
    toml: 'Protocol 基本信息',
  },
  fileSummary: {
    created: '新建 {file}，新增 {added} 行内容。',
    modified: '更新 {file}：新增 {added} 行，删除 {removed} 行。',
    deleted: '删除 {file}，共移除 {removed} 行内容。',
  },
  common: {
    warnings: '警告',
    executionLog: '执行日志',
  },
}

export const AIRA_MESSAGES: Readonly<Record<AiraLocale, AiraMessages>> = {
  'en-US': EN_US_MESSAGES,
  'zh-CN': ZH_CN_MESSAGES,
}

interface AiraI18nContext extends AiraI18n {
  overrides: ComputedRef<AiraMessageOverrides>
}

const AIRA_I18N_KEY: InjectionKey<AiraI18nContext> = Symbol('aira-i18n')

function isObject(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === 'object' && !Array.isArray(value)
}

function mergeObjects<T extends object>(base: T, override?: DeepPartial<T> | null): T {
  const result: Record<string, unknown> = {}
  for (const [key, value] of Object.entries(base)) {
    result[key] = isObject(value) ? mergeObjects(value) : value
  }
  if (!override)
    return result as T
  for (const [key, value] of Object.entries(override)) {
    const baseValue = result[key]
    result[key] = isObject(baseValue) && isObject(value)
      ? mergeObjects(baseValue, value)
      : value
  }
  return result as T
}

function mergeOverrides(
  base?: AiraMessageOverrides | null,
  override?: AiraMessageOverrides | null,
): AiraMessageOverrides {
  return {
    'en-US': mergeObjects(base?.['en-US'] ?? {}, override?.['en-US']),
    'zh-CN': mergeObjects(base?.['zh-CN'] ?? {}, override?.['zh-CN']),
  }
}

export function resolveAiraLocale(
  locale?: string | null,
  fallback: AiraLocale = 'en-US',
): AiraLocale {
  if (!locale)
    return fallback
  const normalized = locale.replace('_', '-').toLowerCase()
  if (normalized === 'zh' || normalized.startsWith('zh-'))
    return 'zh-CN'
  if (normalized === 'en' || normalized.startsWith('en-'))
    return 'en-US'
  return fallback
}

export function createAiraMessages(
  locale?: string | null,
  overrides?: AiraMessageOverrides | null,
): AiraMessages {
  const resolvedLocale = resolveAiraLocale(locale)
  return mergeObjects(AIRA_MESSAGES[resolvedLocale], overrides?.[resolvedLocale])
}

export function translateAiraMessage(
  messages: AiraMessages,
  key: AiraMessageKey,
  params: AiraMessageParams = {},
): string {
  const value = key.split('.').reduce<unknown>((current, segment) => {
    return isObject(current) ? current[segment] : undefined
  }, messages)
  if (typeof value !== 'string')
    return key
  return value.replace(/\{([^}]+)\}/g, (placeholder, name: string) => {
    const replacement = params[name]
    return replacement === undefined ? placeholder : String(replacement)
  })
}

function createContext(
  options: AiraI18nOptions = {},
  parent?: AiraI18nContext | null,
): AiraI18nContext {
  const locale = computed(() => {
    const requested = options.locale === undefined ? undefined : toValue(options.locale)
    return resolveAiraLocale(requested, parent?.locale.value ?? 'en-US')
  })
  const overrides = computed(() => {
    const local = options.messages === undefined ? undefined : toValue(options.messages)
    return mergeOverrides(parent?.overrides.value, local)
  })
  const messages = computed(() => createAiraMessages(locale.value, overrides.value))
  return {
    locale,
    overrides,
    messages,
    t: (key, params) => translateAiraMessage(messages.value, key, params),
  }
}

export function createAiraI18n(options: AiraI18nOptions = {}): AiraI18nPlugin {
  const context = createContext(options)
  return {
    ...context,
    install(app) {
      app.provide(AIRA_I18N_KEY, context)
    },
  }
}

export function provideAiraI18n(options: AiraI18nOptions = {}): AiraI18n {
  const context = createContext(options, inject(AIRA_I18N_KEY, null))
  provide(AIRA_I18N_KEY, context)
  return context
}

export function useAiraI18n(options: AiraI18nOptions = {}): AiraI18n {
  return createContext(options, inject(AIRA_I18N_KEY, null))
}
