import { documentRequest } from "@/service/api/research-documents"

const prefix = "/meeting-integrations/feishu"
export interface FeishuAccount { enabled: boolean, connected: boolean, name: string | null }
export interface Receipt { observed?: { title: string, start: string | null, end: string | null } | null, state: string, join_url: string | null, checked_at: string | null }
function org(id: string) {
  return `${prefix}/organizations/${id}`
}
export function account(id: string) {
  return documentRequest<FeishuAccount>({ url: org(id) })
}
export function disconnect(id: string) {
  return documentRequest({ url: `${org(id)}/disconnect`, method: "POST" })
}
export async function connect(id: string, signal: AbortSignal) {
  const popup = window.open("about:blank", "_blank", "popup,width=560,height=720")
  if (!popup)
    throw new Error("popup")
  popup.opener = null
  let channel: BroadcastChannel | undefined
  let timer: number | undefined
  try {
    const start = await documentRequest<{ url: string, state: string }>({ url: `${org(id)}/connect`, method: "POST", signal })
    const code = await new Promise<string>((resolve, reject) => {
      if (signal.aborted)
        return reject(new Error("cancelled"))
      channel = new BroadcastChannel(`airalogy-feishu-${start.state}`)
      channel.onmessage = ({ data }) => {
        if (data.state !== start.state)
          return
        if (data.code)
          resolve(data.code)
        else reject(new Error("cancelled"))
      }
      const until = Date.now() + 300000
      timer = window.setInterval(() => {
        // Some providers isolate the popup window object during login. The channel still works on return.
        if (Date.now() > until || signal.aborted)
          reject(new Error("cancelled"))
      }, 350)
      popup.location.replace(start.url)
    })
    await documentRequest({ url: `${org(id)}/finish`, method: "POST", data: { state: start.state, code }, signal })
  }
  finally {
    window.clearInterval(timer)
    channel?.close()
    popup.close()
  }
}

export async function meetingReceipt(id: string, action?: "sync" | "refresh") {
  return documentRequest<Receipt>({ url: `${prefix}/meetings/${id}${action ? `/${action}` : ""}`, method: action ? "POST" : "GET", timeout: 75000, metadata: { noRetry: true, showError: false } })
}

export const eligibleInvitees = (id: string) => documentRequest<{ id: string, name: string }[]>({ url: `${prefix}/meetings/${id}/invitees` })
export const invitePeople = (id: string, users: string[]) => documentRequest({ url: `${prefix}/meetings/${id}/invitations/send`, method: "POST", data: { users }, metadata: { noRetry: true } })
