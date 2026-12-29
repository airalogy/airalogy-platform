"""Resolve explicit Canvas edits against the authorized snapshot, never a chat excerpt."""

import re
from difflib import SequenceMatcher

from app.services.document_reading import DocumentTools, Span


_VERB = r"(?:润色|精简|改写|重写|缩短|扩写|翻译|修改|改成|改为|整理成|拆成)"
_COMMAND = re.compile(
    r"^(?:(?:请|帮我|麻烦|再|直接|继续|只|仅)\s*)*"
    rf"(?:{_VERB}|(?:把|将)[^，,。；;\n]{{1,150}}?{_VERB})"
    r"|^(?:please\s+)?(?:(?:only|just)\s+)?"
    r"(?:polish|shorten|rewrite|rephrase|translate|condense|expand|revise|reformat|turn\s+.+?\s+into)\b",
    re.I,
)


def rewrite_request(instruction: str) -> bool:
    """Classify the command separately from constraints on *other* sections."""
    text = instruction.strip()
    first = re.split(r"[，,。；;\n]", text, maxsplit=1)[0]
    if re.search(r"[?？]|先别|能否|怎么|如何|是否|只(?:讨论|回答)|不(?:要)?改(?:正文|原文)"
                 r"|\b(?:how|should|discuss only|do not edit the document)\b", text, re.I):
        return False
    if re.search(r"不要|不改|建议|\b(?:don't|not)\b", first, re.I):
        return False
    return bool(_COMMAND.match(first))


def rewrite_target(instruction: str, body: str) -> Span | None:
    """Resolve a single named section. Empty span means ask, never widen."""
    text = instruction.strip()
    match = re.match(
        rf"^(?:(?:请|帮我|麻烦|再|直接|继续|只|仅)\s*)*(?:把|将|{_VERB})\s*"
        r"([^，,。；;\n]{1,140}?)\s*(?:这(?:一)?(?:章节|小节|节|章|部分)|章节|一节)"
        r"|^(?:please\s+)?(?:(?:just|only)\s+)?[a-z]+\s+(?:(?:only|just|the)\s+)*"
        r"([^,;.\n]{1,140}?)\s+(?:section|chapter)\b",
        text, re.I,
    )
    if not match:
        return None
    name = _heading_key(match[1] or match[2])
    tools = DocumentTools(body)
    matches = [s for s in tools.sections if s.heading and _heading_key(s.title) == name]
    if len(matches) != 1:
        return (0, 0)
    section = matches[0]
    start, end = tools.read_section(section.id)
    # Keep the heading (including Setext underlines) and separator whitespace
    # out of inference. The proposal is spliced back into the original source.
    lines = body[start:end].splitlines(keepends=True)
    header = 1 if re.match(r"^ {0,3}#{1,6}[ \t]", lines[0]) else 2
    content = "".join(lines[header:])
    if not content.strip():
        return (0, 0)
    return end - len(content.lstrip()), end - len(content) + len(content.rstrip())


def _heading_key(title: str) -> str:
    return re.sub(r"[\s#*_“”‘’「」『』《》`\u0022']+", "", title.casefold())


def _removal_name(instruction: str) -> str | None:
    text = instruction.strip().rstrip("。.!！ ")
    if re.search(r"[?？\n]|不要|不用|不删|别删|先别|是否|怎么|如何|能否|建议|\b(?:not|don't|should)\b", text, re.I):
        return None
    match = re.fullmatch(
        r"(?:(?:请|帮我|麻烦|直接)\s*)*(?:(?:把|将)\s*)?"
        r"(?:(?P<before>.+?)\s*(?:删除|删掉|移除|去掉)|(?:删除|删掉|移除|去掉)\s*(?P<after>.+))",
        text,
    )
    if match:
        name = re.sub(r"\s*(?:这(?:一)?(?:个|节|章|部分|小节|章节)|这个章节|这一章节|一节|章节)$", "",
                      match["before"] or match["after"]).strip()
        if re.search(r"句|这段话|这行|这几个字|标题|引用|[，。；,;]", name):
            return None
        return _heading_key(name)
    match = re.fullmatch(
        r"(?:please\s+)?(?:remove|delete|drop)\s+(?:the\s+)?"
        r"(?:(?:section|chapter)(?:\s+(?:called|titled))?\s+(.+)|(.+?)\s+(?:section|chapter))",
        text, re.I,
    )
    return _heading_key(match[1] or match[2]) if match else None


def removal_target(instruction: str, body: str) -> tuple[str, Span] | None:
    """None delegates to normal writing. An empty title asks the user to disambiguate."""
    name = _removal_name(instruction)
    if not name:
        return None
    tools = DocumentTools(body)
    headings = [(s, _heading_key(s.title)) for s in tools.sections if s.heading and s.title]
    matches = [s for s, key in headings if name == key]
    if not matches and 4 <= len(name) <= 120:
        # A slightly misremembered heading may form a proposal, never an automatic write.
        ranked = sorted(
            ((SequenceMatcher(None, name, key, autojunk=False).ratio(), s.id) for s, key in headings),
            reverse=True,
        )
        if ranked and ranked[0][0] >= 0.72:
            if len(ranked) > 1 and ranked[0][0] - ranked[1][0] < 0.12:
                return "", (0, 0)
            matches = [tools.sections[ranked[0][1] - 1]]
    if len(matches) == 1:
        section = matches[0]
        return section.title, tools.read_section(section.id)
    if matches or re.search(r"(?:这(?:一)?(?:部分|章|节|小节)|章节|\b(?:section|chapter)\b)", instruction, re.I):
        return "", (0, 0)
    return None
