import type { AiraChatSkill } from "@airalogy/shared/utils/aira-skills"
import { chatEntries } from "@airalogy/shared/utils/aira-skills"

export type ChatScene = "workspace" | "project"

function keepInConversation(text: string) {
  return /(?:保密|合作|采购|租赁|用户|许可|投资|股权|离职|劳动|商业)协议/.test(text)
    || /^请?(?:不要|别|记住|忘记)|^(?:please )?(?:do not|don't|remember|forget)\b/i.test(text)
    || /^(?:请(?:问|解释|介绍|告诉我)?\s*)?(?:什么是|如何(?:使用|打开|创建)|怎么(?:使用|打开|创建))|^(?:what (?:is|are)|how (?:do|can|would) (?:i|we)|explain (?:how|what))\b/i.test(text)
    || /(?:怎样|如何|怎么)(?:才能|可以|更好地?)?\s*(?:整理|梳理|汇报|总结|撰写)|\bhow (?:should|can|do|would) (?:i|we) (?:organize|summari[sz]e|report|write up)\b/i.test(text)
    || /项目(?:整体|总体|最近|这周|本周|上周)都?(?:做了什么|完成了什么)|(?:our|the) (?:whole )?project['’]?s? (?:recent )?(?:progress|status)\b/i.test(text)
    || /项目的?(?:整体|总体)进展|项目(?:最近|本周|上周)的?进展|overall project progress|project.status report/i.test(text)
    || /(?:起草|写一份|拟一份).{0,10}(?:纪要|通知)|(?:draft|write) (?:a |the )?(?:meeting|minutes)/i.test(text)
}

function requestsActivityReview(text: string) {
  return /工作回顾|工作复盘|活动热力图|我的工作进展|工作(?:做得|做的)?怎么样|我的?(?:工作|任务).{0,8}(?:困难|卡住|需要帮助)|activity review|activity heatmap|how (?:is|am) .{0,20}(?:work|doing at work)/i.test(text)
    || (/最近|近[一二三两七十\d]+[天周月]|这[周月]|上[个周月]|本[周月]|过去|近期|last|this week|this month|recent|past|since|yesterday|today|昨天|今天|\d{4}-\d\d-\d\d/i.test(text)
      && /进[展度]|推进|工作|做了|做过|做得|困难|求助|排期|卡在|阻塞|需要.*帮|活动|参与|参加|完成|worked|working|activit(?:y|ies)|progress|blocked|blockers|help|did .+ do|accomplish/i.test(text))
}

const explicitRequests = {
  "research-task-draft": (text: string) => /^(?:(?:[请想先再你来]|帮我|麻烦|能否|可以|给我|我想|为我)\s*)*(?:规划|起草|创建|新建|设计|拟定|拟|制定|生成|写).{0,18}(?:研究|科研)任务/.test(text)
    || /^(?:(?:can|could|would) you |please |help me |let['’]s )*(?:draft|create|plan|prepare|design|write) (?:me )?(?:(?:a|an|the|new) )*research task\b/i.test(text),
  "protocol-draft": (text: string) => /^(?:(?:请|帮我|麻烦|我想|为我|给我)\s*)*(?:起草|新建|创建|生成|编写|设计|拟定|写).{0,14}(?:实验协议|实验方案|科研协议|协议(?!书)|protocol)/i.test(text)
    || /^(?:(?:can|could|would) you |please |help me )*(?:draft|create|prepare|design|write) (?:me )?(?:(?:a|an|the|new|experimental|lab) )*protocol\b/i.test(text),
  "activity-heatmap": (text: string) => /热力图|heat\s?map|团队(?:成员)?的?活跃(?:情况|分布)|team activity (?:calendar|distribution)/i.test(text),
  "activity-review": requestsActivityReview,
} satisfies Record<AiraChatSkill, (text: string) => boolean>

/** A plain calendar request can open the current week without inference. */
export function defaultHeatmap(text: string) {
  const stripped = text.trim().replace(/[。！？.!?]+$/u, "").trim()
  return !stripped
    || /^(?:(?:请|帮我|打开|想看|查看|显示|看一下|看看|[看的]|一下|本项目|本组织|我们|我的|团队|成员|项目|组织|活动|工作|最近一周|过去一周|最近[7七]天|过去[7七]天)\s*)*热力图$/.test(stripped)
    || /^(?:(?:please|show|open|view|me|my|our|the|team|activity|work|project|organization)\s+)*heat\s?map$/i.test(stripped)
}

export function teamHeatmap(text: string) {
  return !text.trim() || /团队|成员们|全员|大家|所有人|每个人|team|everyone|all members/i.test(text)
}

export type ChatAction = AiraChatSkill

export function chatActions(scene: ChatScene, aiEnabled: boolean) {
  return chatEntries(scene, aiEnabled)
}

export function matchChatAction(text: string, available: ReturnType<typeof chatActions>) {
  const request = text.trim()
  if (keepInConversation(request))
    return undefined
  const candidates = available.map(action => action.id)
  return (Object.keys(explicitRequests) as ChatAction[]).find(id => candidates.includes(id) && explicitRequests[id](request))
}

/** Only a standalone request to do work needs the optional model selection step. */
export function needsSkillSelection(text: string) {
  return text.length <= 4000 && !keepInConversation(text.trim()) && /^(?:请|帮我|麻烦|替我|能否帮|可以帮|我想|我需要|给我|help me|please|could you|can you|i want to|i need to)\s*/i.test(text.trim())
}
