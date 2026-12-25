// A clock can suggest an action, never certify attendance or change status.
export function recordingPhase(status: string | null | undefined, start: string | null | undefined, end: string | null | undefined, now: number) {
  if (status !== "planned" || !start || !(Date.parse(start) <= now))
    return null
  return end && Date.parse(end) <= now ? "backfill" : "recordNow"
}

export function needsConfirmation(row: { status: string, at: string | null, confirmation_due_at?: string | null }, now: number) {
  return recordingPhase(row.status, row.at, row.confirmation_due_at, now) === "backfill"
}
