// Handle explicit authoring requests before literature search or meeting routing.
export function documentRequestIntent(text: string) {
  const q = text.trim()
  if (/^\/|不用|不要|别帮|请勿|怎么|如何|是否|取消|撤销|在哪|\b(?:don['’]t|do not|cancel|how (?:to|do|can)|where)\b/i.test(q))
    return false
  if (/^(?:please )?summari[sz]e (?:this|the|my) (?:report|document)\b(?!.+\b(?:as|into)\b)/i.test(q))
    return false
  return /(?:整理|汇总|[写做转]|撰写|生成|起草|输出|编制|形成|创建|拟定).{0,40}(?:文档|报告|方案|周报|月报|简报|计划书|会议总结|调研笔记|研究笔记|备忘录)|\b(?:draft|create|write|compile|produce|generate|turn|convert|summari[sz]e|put together|make)\b.{1,85}\b(?:document|report|proposal|memo|brief|weekly update|project plan|meeting summary|research note)\b/i.test(q)
}

export function enrichDocument(text: string) {
  return /(?:结合|查找|补充|对照|检索|查询|调取|查阅|参考|加入|纳入|找出|分析).{0,24}(?:记录|论文|文献库|知识库|实验数据|项目文档|分析结果|协议)|\b(?:incorporate|include|look up|use|search|consult|check|compare)\b.{1,64}\b(?:records|papers|library|documents|analyses|protocols|experimental data)\b/i.test(text)
}

export function meetingRequest(text: string, editing = false) {
  const q = text.trim()
  if (/无需|不用|不要|不想|别帮|请勿|怎么|如何|是否|能否介绍|取消|撤销|(?:会议|周会).{0,8}(?:有什么|有哪些|做了什么|说了什么|怎么了|了吗|的吗)|\b(?:don['’]t|do not|cancel|how to|how do|what is|explain|what did|when is|did we)\b/i.test(q))
    return false
  if (/(?:起草|拟定|准备|安排|预约|整理|生成|写|制作|创建|设计|制定|列出|编制|补充|修改|调整).{0,32}(?:议程|纪要|会议草稿)|(?:预约|安排|组织|筹备|准备|创建|召开).{0,15}(?:周会|开会|会议)|(?:议程|纪要|会议草稿).{0,12}(?:改为|改成|加上|调整|补充)|\b(?:draft|prepare|schedule|write|create|organize|revise|update|plan|book)\b.{1,48}\b(?:meeting|minutes|agenda|standup)\b/i.test(q))
    return true
  return editing && !projectRequest(q) && /^(?:请(?:帮我)?|帮我|please )?(?:[把再加补删改换0-9]|调整|继续|保留|精简|去掉|定在|时间|明天|下周|参加|参会|keep |make |add |change |remove |move |on |next |shorten |include )/i.test(q)
}

export function researchRequest(text: string) {
  return /^\/(?:文献|检索文献|文档|搜索文档|知识|协议|分析|记录|站外文献|literature|papers|documents|knowledge|protocols|analyses|records|external)(?:\s|$)/i.test(text.trim())
    || /文献库|参考文献|研究背景|已有研究|相关论文|科研依据|分析结果|实验数据|(?:相关|搜索|检索|查找|查阅|对照|查一?下|查一查|结合|比较|参考|哪些|有无|有没有|找找|找一?下|找出).{0,10}(?:文献|论文|实验记录|项目文档|知识条目)|文献依据|知识库|\b(?:literature|papers|scientific background|research evidence|knowledge base|analysis results|experimental data)\b/i.test(text)
}

export function projectRequest(text: string) {
  return /(?:哪些|列出|查找|最近|近期).{0,18}项目文档|项目文档.{0,12}(?:最近|更新了哪些)|\b(?:which|list|find|show|what)\b.{1,32}\bproject (?:docs|documents)\b/i.test(text)
    || /(?:项目|团队).{0,12}(?:进展|状态|阻塞|完成|负责|待办)|(?:查找|检索|查看|对照|结合|查询|比较).{0,14}(?:项目|事项|周会|会议|实验记录)|\b(?:project (?:progress|status|tasks|blockers)|(?:look up|compare with|search for|check) (?:the )?(?:project|tasks|meetings|records))\b/i.test(text)
}

export function sceneQuestions(page: string, meeting: boolean, zh: boolean) {
  const prompts = {
    "project-meetings": meeting
      ? [["总结这次会议的主要结论", "Summarize this meeting’s decisions"], ["有哪些待办还没完成？", "Which action items are still open?"], ["准备下次会议的议程", "Draft the next meeting agenda"]]
      : [["最近的会议有哪些决定？", "What did we decide in recent meetings?"], ["汇总会议中尚未完成的事项", "List outstanding meeting actions"], ["根据近期进展起草下次会议议程", "Draft an agenda based on recent progress"]],
    "project-work": [["哪些事项被阻塞了？", "Which tasks are blocked?"], ["本周有哪些事项到期？", "Which tasks are due this week?"], ["建议优先跟进哪些事项？", "Which tasks should we prioritize?"]],
    "project-documents": [["最近更新了哪些项目文档？", "Which project documents changed recently?"], ["项目有哪些重要的计划？", "What are the key project plans?"], ["找出文档中的待办事项", "Find action items in the documents"]],
    "project-protocols": [["起草协议", "Draft protocol"], ["查找项目中已有的协议", "Find existing protocols"], ["最近有哪些实验记录？", "What experiments were recorded recently?"]],
    "project-literature": [["文献库里有哪些论文？", "What papers are in our library?"], ["比较近期论文的主要结论", "Compare the findings of recent papers"], ["哪些论文与项目文档有关？", "Which papers relate to project documents?"]],
    "project-knowledge": [["有哪些已审核的知识条目？", "What reviewed knowledge is available?"], ["对照知识库和项目文档", "Compare our knowledge base with project documents"]],
    "project-analysis": [["结合文献解读分析结果", "Interpret the analysis results with literature"], ["有哪些实验记录可以对照？", "Which experimental records can we compare?"], ["哪些结论还缺少依据？", "Which claims lack evidence?"]],
    "project-overview": [["概括当前项目进展", "Summarize project progress"], ["哪些工作存在风险？", "Which work is at risk?"], ["建议下一步做什么？", "What should we do next?"]],
  }
  return (prompts[page as keyof typeof prompts] || prompts["project-overview"]).map(pair => pair[zh ? 0 : 1])
}
