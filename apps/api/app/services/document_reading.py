"""Five read-only tools over one authorized document snapshot. No ID or URL access."""

import re
from bisect import bisect_right
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from aira_engine.document_reading import (
    Ask, ReadOperation, ReadPlan, continuation_prompt, edit_batch, plan_read, read_batch, reduce_notes, requests_full_read,
)
from pydantic import BaseModel

from app.services.aira_history import PreviewHistory
from app.services.aira_progress import ReadingProgress, Report

BATCH_SIZE = 16000
EDIT_SIZE = 6000
MAX_CALLS = 48
Span = tuple[int, int]


class SectionLink(BaseModel):
    id: int
    title: str
    heading: int
    line: int
    complete: bool


class ReadingReceipt(BaseModel):
    continuation: str | None = None
    reused: bool = False
    total: int
    completed: int
    full: bool
    protected: bool
    sections: list[SectionLink]
    citations: list[int]


@dataclass(frozen=True)
class Section:
    id: int
    title: str
    level: int
    heading: int
    line: int
    start: int
    end: int


def _sections(body: str) -> list[Section]:
    headings = []
    offset = 0
    fence = ""
    previous = ""
    for line, text in enumerate(body.splitlines(keepends=True), 1):
        content = text.rstrip("\r\n")
        if fence:
            if re.fullmatch(r" {0,3}" + fence + fence[0] + r"*[ \t]*", content):
                fence = ""
            previous = ""
        elif opening := re.match(r"^ {0,3}([\x60]{3,}|~{3,})", content):
            fence = opening[1]
            previous = ""
        elif heading := re.match(r"^ {0,3}(#{1,6})[ \t]+(.+)", content):
            label = re.sub(r"\s+#+\s*$", "", heading[2]).strip()
            headings.append((offset, line, len(heading[1]), label[:120], len(headings) + 1))
            previous = ""
        elif previous.strip() and re.fullmatch(r" {0,3}(=+|-+)\s*", content):
            level = 1 if "=" in content else 2
            headings.append((offset - len(previous), line - 1, level, previous.strip()[:120], len(headings) + 1))
            previous = ""
        else:
            previous = text
        offset += len(text)
    if not headings or headings[0][0] > 0:
        headings.insert(0, (0, 1, 0, "", 0))
    return [
        Section(i + 1, title, level, ordinal, line, start,
                headings[i + 1][0] if i + 1 < len(headings) else len(body))
        for i, (start, line, level, title, ordinal) in enumerate(headings)
    ]


def merge(spans: list[Span]) -> list[Span]:
    result: list[Span] = []
    for a, b in sorted(spans):
        if result and a <= result[-1][1]:
            result[-1] = (result[-1][0], max(result[-1][1], b))
        else:
            result.append((a, b))
    return result


class DocumentTools:
    def __init__(self, body: str):
        self.body = body
        self.sections = _sections(body)
        self.starts = [s.start for s in self.sections]

    def get_document_outline(self):
        return {
            "length": len(self.body), "count": len(self.sections),
            "sections": [
                {"id": s.id, "title": s.title, "level": s.level, "start": s.start, "end": s.end}
                for s in self.sections[:160]
            ],
        }

    def read_document(self) -> Span:
        return 0, len(self.body)

    def read_range(self, start: int, end: int) -> Span:
        if not 0 <= start < end <= len(self.body):
            raise ValueError("Invalid document range")
        return max(0, start - 400), min(len(self.body), end + 400)

    def read_section(self, section: int) -> Span:
        if not 1 <= section <= len(self.sections):
            raise ValueError("Unknown section")
        first = self.sections[section - 1]
        end = next((s.start for s in self.sections[section:] if s.level <= first.level), len(self.body))
        return first.start, end if first.level else first.end

    def search_document(self, query: str) -> list[Span]:
        spans = []
        for m in re.finditer(re.escape(query), self.body, re.I):
            spans.append((max(0, m.start() - 1000), min(len(self.body), m.end() + 1000)))
            if len(spans) > 24:
                return [self.read_document()]
        return merge(spans)

    def execute(self, op: ReadOperation) -> list[Span]:
        if op.tool == "read_document":
            return [self.read_document()]
        if op.tool == "read_section" and op.section:
            return [self.read_section(op.section)]
        if op.tool == "search_document" and op.query and op.query.strip():
            return self.search_document(op.query.strip())
        if op.tool == "read_range" and op.start is not None and op.end is not None:
            return [self.read_range(op.start, op.end)]
        raise ValueError("Missing read parameters")

    def batches(self, spans: list[Span], size: int):
        for start, end in spans:
            while start < end:
                stop = min(end, start + size)
                # Bound outline metadata as well as the text for heading-dense pages.
                boundary = bisect_right(self.starts, start) + 159
                if boundary < len(self.starts):
                    stop = min(stop, self.starts[boundary])
                if stop < end:
                    newline = self.body.rfind("\n", start + size * 3 // 4, stop)
                    if newline >= 0:
                        stop = newline + 1
                    else:
                        token = self.body.rfind("⟦keep:", max(start, stop - 16), stop + 4)
                        if start < token < stop and "⟧" not in self.body[token:stop]:
                            stop = token
                yield start, stop
                start = stop


# The UI owns coverage labels. Never trust a model to certify completeness.
_COMPLETE = re.compile(
    r"(?:已|我|经过|在).{0,8}(?:通读|读完|阅读了?|审阅了?|看完|检查了?|核对了?).{0,8}(?:全[文篇部]|整[篇份本]|所有章节)"
    r"|(?:全文|整篇文档).{0,6}(?:已读完|已阅读|审阅完毕|检查完毕)"
    r"|(?:已通读|通读.{0,6}(?:全文|整篇|整份|全篇)|全文阅读完毕)"
    r"|\b(?:read|reviewed|checked|analyzed|processed|scanned)\s+(?:through\s+)?"
    r"(?:(?:the|this|your)\s+)?(?:entire|whole|full|all)\b", re.I,
)


# A partial result cannot support an assertion about what the document lacks.
# The model can explicitly request verification. Also catch common unmarked
# negatives and echoed questions from providers that ignore that instruction.
_ABSENCE = re.compile(
    r"(?:未(?:能|有|曾|明确|直接|具体|详细|予以){0,2}|没有|并无|不曾|不)"
    r"(?:提[到及供]|包含|涉及|说明|记录|列[出明]|注明|指[出明]|写明|描述|给出|发现|找到|见|披露|明确)"
    r"|找不到|无法(?:从.{0,12}(?:找到|获知|得知)|找到|得知)|(?:文中|文档[中里]?|记录中|原文|资料中)(?:并无|没有|无|缺[少乏])"
    r"|^(?:并无|没有|未给出|无|no|none)[。！.!]?$"
    r"|\b(?:no (?:record|mention|data|details?|information|evidence|reference)\b|missing|absent|nowhere|"
    r"cannot find|could not find|(?:not|doesn['’]t|didn['’]t) (?:explicitly |directly )?"
    r"(?:mention\w*|specif\w*|state\w*|provided?|given|found|available|include\w*|list\w*|"
    r"in the|describ\w*|contain\w*|indicate\w*))\b", re.I,
)


def _reply_text(raw: dict) -> str:
    if isinstance(raw.get("message"), str):
        return raw["message"]
    findings = raw.get("findings")
    if not isinstance(findings, list):
        return ""
    return "\n".join(str(f.get("text", "")) for f in findings if isinstance(f, dict))


def _echo(question: str, text: str) -> bool:
    def clean(value):
        return re.sub(r"[\W_]+", "", value.casefold())

    question = clean(question)
    return bool(question) and question == clean(text)


class Reading:
    def __init__(self, body: str, task: dict, ask: Ask, report: Report, *, protected=False):
        self.tools = DocumentTools(body)
        self.task = task
        self._ask = ask
        self.report = report
        self.protected = protected
        self.calls = 0
        self.seen: list[Span] = []
        self.previous: list[Span] = []
        self.reused = False
        self.edit_requested = False
        self.plan: ReadPlan | None = None
        self.evidence: set[int] | None = None
        self.batch = 0
        self.batches = 0

    async def ask(self, prompt: str, limit: int):
        self.calls += 1
        if self.calls > MAX_CALLS:
            raise ValueError("Document call limit")
        return await self._ask(prompt, limit)

    def refs(self):
        for s in self.tools.sections:
            if any(a < s.end and s.start < b for a, b in self.seen):
                yield SectionLink(
                    id=s.id, title=s.title, heading=s.heading, line=s.line,
                    complete=any(a <= s.start and b >= s.end for a, b in self.seen),
                )

    def progress(self, stage, title=""):
        self.report(ReadingProgress(
            stage=stage, total=len(self.tools.sections), title=title,
            completed=sum(s.complete for s in self.refs()),
            batch=self.batch, batches=self.batches,
        ))

    async def follow_up(self, history: PreviewHistory, token, *, force=False, writing=False, sources=None):
        """Never accept coverage, evidence or earlier assistant text as proof from a client."""
        state = await history.resume(token, self.ask)
        if not state:
            return None
        self.task["history"] = history.messages()
        self.previous = [tuple(span) for span in state["spans"]]
        if force or requests_full_read(self.task["instruction"]):
            return None
        # Rehydrate from this authorized revision. A partial or old handoff
        # never counts as complete coverage, even on a short document.
        complete = self.fits_context and merge(self.previous) == [self.tools.read_document()]
        if not self.previous or (self.fits_context and not complete):
            return None
        evidence = []
        for a, b in self.previous:
            section = self.tools.sections[bisect_right(self.tools.starts, a) - 1]
            evidence.append({
                "section": section.id, "text": self.tools.body[a:b],
                "complete": (a, b) == (section.start, section.end),
            })
        prompt = continuation_prompt(
            self.task, self.tools.get_document_outline(), evidence, writing=writing, sources=sources,
            complete=complete,
        )
        raw = await self.ask(prompt, 80000)
        if raw.get("intent") == "edit" or raw.get("action") == "replace":
            self.edit_requested = writing
            return None
        if "operations" in raw:
            try:
                self.plan = ReadPlan.model_validate(raw)
            except ValueError:
                self.plan = ReadPlan(operations=[ReadOperation(tool="read_document")])
            return None
        # Only the normal answer validator can accept a response. If it points
        # outside the supplied excerpts, verify that section before answering.
        fields = [raw] if writing else raw.get("findings")
        if not isinstance(fields, list) or not fields:
            return None
        ids = set()
        for field in fields:
            if not isinstance(field, dict) or not isinstance(field.get("sections", []), list):
                raise ValueError("Invalid document section references")
            for index in field.get("sections", []):
                if not re.fullmatch(r"[1-9][0-9]{0,5}", str(index)):
                    raise ValueError("Invalid document section reference")
                ids.add(int(index))
        text = _reply_text(raw)
        if not text.strip() or _echo(self.task["instruction"], text):
            return None
        if not complete and (not ids or _ABSENCE.search(text.strip())):
            # Plan against the whole outline instead of treating old snippets
            # as the only place to look. Verify any remaining negative below.
            return None
        if not complete:
            # If the question explicitly names a section outside the evidence,
            # do not let a citation to an unrelated old section substitute for it.
            named = {s.id for s in self.tools.sections if len(s.title) >= 3
                     and s.title.casefold() in self.task["instruction"].casefold()}
            if named - {e["section"] for e in evidence if e["complete"]}:
                return None
        if not ids <= {e["section"] for e in evidence}:
            if len(ids) <= 10:
                self.plan = ReadPlan(operations=[
                    ReadOperation(tool="read_section", section=i) for i in sorted(ids)
                ])
            return None
        self.reused = True
        return raw

    @property
    def fits_context(self):
        return len(self.tools.body) <= BATCH_SIZE and len(self.tools.sections) <= 160

    async def remember(self, history, receipt, reply):
        if self.fits_context and (
            receipt.full or (receipt.reused and merge(self.previous) == [self.tools.read_document()])
        ):
            spans = [(s.start, s.end) for s in self.tools.sections]
        else:
            spans = self._excerpts(receipt)
        receipt.continuation = await history.advance(self.task["instruction"], reply, spans=spans)

    def _excerpts(self, receipt):
        # Keep long-document prompts bounded, prioritizing cited sections.
        spans = []
        remaining = 2400
        cited = set(receipt.citations)
        for section in sorted(self.tools.sections, key=lambda s: s.id not in cited):
            if remaining <= 0 or len(spans) >= 12:
                break
            if self.evidence is not None and section.id not in self.evidence:
                continue
            for a, b in self.seen:
                left = max(section.start, a)
                right = min(section.end, b, left + min(300, remaining))
                if left < right:
                    spans.append((left, right))
                    remaining -= right - left
                    break
        for a, b in self.previous:
            if remaining <= 0 or len(spans) >= 12:
                break
            if not any(x <= a < y for x, y in spans):
                spans.append((a, min(b, a + remaining)))
                remaining -= b - a
        return spans

    async def choose(
        self, *, full=False, writing=False, selection: Span | None = None,
    ) -> tuple[list[Span], bool]:
        tools = self.tools
        outline = tools.get_document_outline()
        self.progress("outline")
        full = full or requests_full_read(self.task["instruction"])
        if selection:
            self.task["selection"] = selection
        if not full and selection and selection[1] - selection[0] <= BATCH_SIZE:
            a, b = selection
            return [(max(0, a - 1200), min(len(tools.body), b + 1200))], False
        if self.plan is None and len(tools.body) <= BATCH_SIZE:
            return [tools.read_document()], False
        if not self.plan:
            self.progress("planning")
        plan = self.plan or await plan_read(
            self.ask, self.task, outline, full=full or len(tools.sections) > 160, writing=writing
        )
        spans = [selection] if selection else []
        for op in plan.operations:
            if op.tool == "search_document":
                self.progress("searching")
            try:
                matches = tools.execute(op)
            except ValueError:
                matches = []
            # A missing term is not proof of absence. Widen instead of guessing.
            if not matches or op.tool == "read_document":
                spans = [tools.read_document()]
                break
            spans.extend(matches)
        spans = merge(spans)
        if len(spans) > 12:
            spans = [tools.read_document()]
        return spans, plan.intent == "edit"

    def part(self, span: Span):
        a, b = span
        ids = [s.id for s in self.tools.sections if s.start < b and a < s.end]
        if not ids:
            return {"text": "", "sections": []}, set()
        sections = [self.tools.sections[i - 1] for i in ids]
        self.progress("reading", sections[0].title)
        batch = {
            "start": a,
            "text": self.tools.body[a:b],
            "sections": [
                {"id": s.id, "title": s.title, "offset": max(0, s.start - a)}
                for s in sections
            ],
        }
        if selection := self.task.get("selection"):
            left, right = max(a, selection[0]), min(b, selection[1])
            if left < right:
                batch["selected_range"] = (left - a, right - a)
                if right - left <= 2000:
                    batch["selected_text"] = self.tools.body[left:right]
        return batch, set(ids)

    def mark(self, span: Span):
        self.seen = merge([*self.seen, span])
        self.batch += 1
        self.progress("read")

    async def context(self, spans: list[Span]) -> dict:
        batches = list(self.tools.batches(spans, BATCH_SIZE))
        self.batches = len(batches)
        full = spans == [self.tools.read_document()]
        if sum(b - a for a, b in spans) <= BATCH_SIZE and len(self.tools.sections) <= 160:
            # The final answer call itself reads these passages. Mark only after it returns.
            return {"full": full, "passages": [self.part(span)[0] for span in batches]}
        notes = []
        for span in batches:
            batch, ids = self.part(span)
            notes.extend(await read_batch(self.ask, self.task, batch, ids))
            self.mark(span)
        self.progress("synthesizing")
        notes = await reduce_notes(self.ask, self.task, notes)
        self.evidence = {note["section"] for note in notes}
        return {
            "full": full,
            "sections": [{"id": i, "title": self.tools.sections[i - 1].title} for i in sorted(self.evidence)],
            "batch_notes": notes,
        }

    async def answer(self, spans: list[Span], respond: Callable[[dict], Awaitable[dict]]) -> dict:
        """Verify an incomplete answer at most once, with the same source and call budget."""
        context = await self.context(spans)
        raw = await respond(context)
        text = _reply_text(raw)
        if not context["full"] and not self.task.get("selection") and (
            raw.get("needs_verification") is True or _ABSENCE.search(text.strip())
            or _echo(self.task["instruction"], text)
        ):
            # Discard first-pass notes and citation IDs. The final receipt
            # describes only the evidence used in the replacement answer.
            self.seen = []
            self.evidence = None
            self.batch = self.batches = 0
            spans = [self.tools.read_document()]
            context = await self.context(spans)
            raw = await respond(context)
            if not self.seen:
                self.mark(spans[0])
        if _echo(self.task["instruction"], _reply_text(raw)):
            raise ValueError("Echoed instruction")
        return raw

    async def revise(self, spans: list[Span], target: Span):
        body = self.tools.body
        # For a long selection, read requested context first. The patch writer
        # can then use it, but can never target text outside the selection.
        context = {}
        if self.task.get("selection"):
            context = await self.context(spans)
            spans = [target]
        batches = list(self.tools.batches(spans, EDIT_SIZE))
        self.batches = self.batch + len(batches)
        result = []
        cursor, end = target
        for span in batches:
            a, b = span
            self.part(span)
            if not cursor <= a < b <= end:
                raise ValueError("Out of bounds edit")
            result.append(body[cursor:a])
            result.append(await edit_batch(self.ask, self.task, body[a:b], {
                **context,
                "before": body[max(0, a - 500):a],
                "after": body[b:b + 500],
            }))
            cursor = b
            self.mark(span)
        result.append(body[cursor:end])
        return "".join(result)

    def restore_source_lines(self, original: str, receipt: ReadingReceipt):
        lines = {s.heading: s.line for s in _sections(original)}
        for section in receipt.sections:
            section.line = lines.get(section.heading, section.line)

    def finish(self, spans: list[Span], citations: list[int], text: str) -> ReadingReceipt:
        if self.reused:
            if _COMPLETE.search(text):
                raise ValueError("Unsupported reading claim")
            ids = {bisect_right(self.tools.starts, a) for a, _ in self.previous}
            if not set(citations) <= ids:
                raise ValueError("Unknown document citation")
            sections = [
                SectionLink(id=s.id, title=s.title, heading=s.heading, line=s.line, complete=False)
                for s in self.tools.sections if s.id in citations
            ]
            return ReadingReceipt(
                total=len(self.tools.sections), completed=0, full=False, reused=True,
                protected=self.protected, sections=sections, citations=list(dict.fromkeys(citations)),
            )
        if not self.seen:
            for span in spans:
                self.mark(span)
        refs = list(self.refs())
        full = bool(self.tools.body) and self.seen == [self.tools.read_document()]
        valid = {s.id for s in refs}
        if self.evidence is not None:
            valid &= self.evidence
        if any(type(i) is not int or i not in valid for i in citations):
            raise ValueError("Unknown document citation")
        if (not full or self.protected) and _COMPLETE.search(text):
            raise ValueError("Unsupported reading claim")
        self.progress("checking")
        return ReadingReceipt(
            total=len(self.tools.sections), completed=sum(s.complete for s in refs),
            full=full, protected=self.protected, sections=refs, citations=list(dict.fromkeys(citations)),
        )
