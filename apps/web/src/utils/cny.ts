export function money(fen: number | null) {
  return fen === null
    ? "—"
    : new Intl.NumberFormat("zh-CN", { style: "currency", currency: "CNY" }).format(fen / 100)
}
export function toFen(value: string | number) {
  const text = String(value)
  if (!/^\d{1,10}(?:\.\d{1,2})?$/.test(text))
    throw new Error("amount")
  const [whole, fraction = ""] = text.split(".")
  return Number(whole) * 100 + Number(fraction.padEnd(2, "0"))
}
