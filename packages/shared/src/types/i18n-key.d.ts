/// <reference path="./i18n.schema.d.ts" />

type MessageKeys<T> = {
  [K in keyof T & string]: T[K] extends object ? `${K}.${MessageKeys<T[K]>}` : K
}[keyof T & string]

export type I18nKey = MessageKeys<I18n.Schema>
