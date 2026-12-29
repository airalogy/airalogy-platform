"""Read-only sources for project questions. A model can choose kinds and search terms,
never a principal, an organization, an arbitrary file, an external query or a URL.
"""
import asyncio
import json
import math
import re
from typing import Literal
from urllib.parse import quote
from uuid import UUID

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import and_, exists, or_, select

from app.config import config
from app.libs.aira_engine import text_embeddings
from app.models.analysis import AnalysisRun
from app.models.knowledge import (
    KnowledgeItem, KnowledgeState, Paper, PaperFileLink, PaperLibraryEntry,
    ResearchFile, ResearchFileAccessAudit, ResearchFileBlob,
)
from app.models.lab import Lab
from app.models.project import Project
from app.models.protocol import Protocol, ProtocolStatus
from app.models.protocol_version import ProtocolVersion
from app.models.record import Record
from app.models.research_log import ResearchLogEntry
from app.routers.permission import check_user_permission
from app.services.analysis_compute_contracts import COMPUTE_ENGINE_VERSION
from app.services.browser_paths import project_browser_path
from app.services.document_listing import visible_documents
from app.services.knowledge import (
    authorize_knowledge_item, authorize_library_entry, authorize_research_file,
)
from app.services.literature_provider import get_literature_provider
from app.services.organization_modules import require_module
from app.services.project_work import project_context
from app.services.record_analyses import analysis_scope, authorize_snapshot
from app.services.workflow_files import authorize_record_files

Library = Literal["paper", "knowledge", "document", "protocol", "analysis", "record"]
KINDS = {"paper", "knowledge", "document", "protocol", "analysis", "record"}
COMMANDS = {
    "/文献": "paper", "/检索文献": "paper", "/papers": "paper", "/literature": "paper",
    "/文档": "document", "/搜索文档": "document", "/documents": "document",
    "/知识": "knowledge", "/knowledge": "knowledge", "/协议": "protocol",
    "/protocols": "protocol", "/分析": "analysis", "/analyses": "analysis",
    "/记录": "record", "/records": "record", "/站外文献": "external", "/external": "external",
}


class Reference(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    kind: Library
    id: UUID
    version: int | None = Field(default=None, strict=True, ge=1, le=2147483647)
    current: bool = Field(False, strict=True)
    revision: int | None = Field(default=None, strict=True, ge=0)

    @model_validator(mode="after")
    def record_version(self):
        if (self.kind == "record") != (self.version is not None):
            raise ValueError("Only a Record requires a version")
        if self.revision is not None and self.kind != "document":
            raise ValueError("Revision is only supported for documents")
        return self


def command(text):
    words = text.split(maxsplit=1)
    return COMMANDS.get(words[0].lower()) if words else None


def unavailable():
    return HTTPException(404, "Source unavailable")


def excerpt(text, terms, budget=1200):
    """Prefer dense, distinct hits anywhere in a source. Offsets refer to extracted text."""
    if not text:
        return []
    pattern = re.compile("|".join(re.escape(t) for t in terms), re.I) if terms else None
    windows = {}
    if pattern:
        for m in pattern.finditer(text):
            pos = m.start()
            region = pos // budget
            _, hits = windows.setdefault(region, (pos, set()))
            hits.add(m.group().casefold())
    ranked = sorted(windows.values(), key=lambda v: (-len(v[1]), v[0]))[:2]
    size = budget // max(1, len(ranked))
    spans = []
    for at, _ in ranked or [(0, set())]:
        start = max(0, min(len(text) - size, at - size // 3))
        if spans and abs(spans[0]["offset"] - start) < size:
            continue
        spans.append({"offset": start, "text": text[start:start + size]})
    return spans


def _scope(model, project, user, area):
    if area == "personal":
        return and_(model.scope_type == "personal", model.owner_user_id == user.id)
    if area == "other":
        return and_(model.scope_type == "project", model.lab_id == project.lab_id,
                    model.project_id != project.id)
    return or_(
        and_(model.scope_type == "project", model.project_id == project.id),
        and_(model.scope_type == "lab", model.lab_id == project.lab_id),
    )


def _visible(model):
    # Restricted transfers require the explicit confirmation flow in Knowledge.
    return or_(
        and_(model.scope_type == "project", model.visibility == "project"),
        and_(model.scope_type == "lab", model.visibility == "lab"),
        and_(model.scope_type == "personal", model.visibility == "private"),
    )


def _pdf_query():
    return (
        select(ResearchFile.id, ResearchFileBlob.extracted_text)
        .select_from(PaperFileLink)
        .join(ResearchFile, ResearchFile.id == PaperFileLink.research_file_id)
        .join(ResearchFileBlob, ResearchFileBlob.id == ResearchFile.blob_id)
        .where(
            PaperFileLink.library_entry_id == PaperLibraryEntry.id,
            ResearchFile.archived_at.is_(None), _visible(ResearchFile),
            ResearchFile.scope_type == PaperLibraryEntry.scope_type,
            ResearchFile.owner_user_id.is_not_distinct_from(PaperLibraryEntry.owner_user_id),
            ResearchFile.project_id.is_not_distinct_from(PaperLibraryEntry.project_id),
            ResearchFile.lab_id.is_not_distinct_from(PaperLibraryEntry.lab_id),
            ResearchFileBlob.extracted_text != "",
        ).correlate(PaperLibraryEntry)
    )


def _matches(terms, *cols):
    return or_(*(col.icontains(term, autoescape=True) for term in terms for col in cols))


def _query(project, user, kind, area, terms, ref=None, start=None, end=None):
    """Only candidate keys leave this function. Recheck each object before disclosure."""
    if kind == "paper":
        model = PaperLibraryEntry
        stmt = select(model.id).join(Paper, model.paper_id == Paper.id).where(
            _visible(model), model.archived_at.is_(None))
        if terms:
            stmt = stmt.where(or_(
                _matches(terms, Paper.title, Paper.abstract, Paper.doi, Paper.first_author, model.notes),
                exists(_pdf_query().where(_matches(terms, ResearchFileBlob.extracted_text))),
            ))
    elif kind == "knowledge":
        model = KnowledgeItem
        state = KnowledgeState.DRAFT if area == "personal" else KnowledgeState.REVIEWED
        stmt = select(model.id).where(_visible(model), model.state == state.value)
        if terms:
            stmt = stmt.where(_matches(terms, model.title, model.body))
    elif kind == "document":
        model = ResearchLogEntry
        stmt = visible_documents([_scope(model, project, user, area)], user.id).with_only_columns(model.id)
        if terms:
            stmt = stmt.where(_matches(terms, model.title, model.body))
    elif kind == "analysis":
        model = AnalysisRun
        stmt = select(model.id).where(
            model.status == "succeeded", model.created_by_user_id == user.id,
            model.engine_version != "external-research-v1")
        if terms:
            stmt = stmt.where(_matches(terms, model.question))
    elif kind == "protocol":
        model = Protocol
        stmt = select(model.id).where(model.deleted_at.is_(None), model.status == ProtocolStatus.ACTIVE)
        if terms:
            stmt = stmt.where(or_(
                _matches(terms, model.name, model.description),
                exists(select(ProtocolVersion.id).where(
                    ProtocolVersion.protocol_id == model.id,
                    ProtocolVersion.version == model.latest_version,
                    _matches(terms, ProtocolVersion.aimd),
                )),
            ))
    else:
        raise ValueError("Use the versioned Record reader")
    if kind in {"paper", "knowledge"}:
        stmt = stmt.where(_scope(model, project, user, area))
    if kind in {"protocol", "analysis"}:
        if area == "other":
            stmt = stmt.where(model.project_id.in_(select(Project.id).where(
                Project.lab_id == project.lab_id, Project.id != project.id, Project.deleted_at.is_(None))))
        else:
            stmt = stmt.where(model.project_id == project.id)
    if ref:
        stmt = stmt.where(model.id == ref.id)
    stamp = model.finished_at if kind == "analysis" else model.updated_at
    if start:
        stmt = stmt.where(stamp >= start)
    if end:
        stmt = stmt.where(stamp < end)
    return stmt.order_by(stamp.desc(), model.id.desc())


async def _record(db, project, user, ref):
    if not ref.version:
        raise unavailable()
    record = await db.get(Record, (ref.id, ref.version), populate_existing=True)
    if not record or record.deleted_at:
        raise unavailable()
    protocol, parent, own = await analysis_scope(db, record.protocol_id, user)
    if parent.id != project.id or (own and record.user_id != user.id):
        raise unavailable()
    await authorize_record_files(db, record.data, user)
    return record, protocol


async def _locate(db, project, user, ref):
    if ref.kind == "record":
        return await _record(db, project, user, ref)
    model = {"paper": PaperLibraryEntry, "knowledge": KnowledgeItem,
             "document": ResearchLogEntry, "analysis": AnalysisRun, "protocol": Protocol}[ref.kind]
    obj = await db.get(model, ref.id, populate_existing=True)
    if obj is None or (ref.current and obj.project_id != project.id):
        raise unavailable()
    area = "current"
    parent = project
    if getattr(obj, "scope_type", None) == "personal":
        area = "personal"
        if obj.owner_user_id != user.id:
            raise unavailable()
    elif obj.project_id and obj.project_id != project.id:
        area = "other"
        parent = await project_context(db, user, obj.project_id)
        if parent.lab_id != project.lab_id:
            raise unavailable()
    if not await db.scalar(_query(project, user, ref.kind, area, [], ref)):
        raise unavailable()
    if ref.kind == "paper":
        await require_module(db, project.lab_id, "literature")
        await authorize_library_entry(db, user, obj)
    elif ref.kind == "knowledge":
        await authorize_knowledge_item(db, user, obj)
    elif ref.kind == "document":
        from app.routers.research_documents import _context
        await _context(db, user, obj.id)
        if ref.revision is not None and obj.revision != ref.revision:
            raise HTTPException(409, "Document changed")
    elif ref.kind == "protocol":
        await check_user_permission(db, project=parent, user=user, action="read_protocol", protocol=obj)
    elif ref.kind == "analysis":
        if obj.engine_version == COMPUTE_ENGINE_VERSION:
            from app.services.analysis_compute import owned_compute
            await owned_compute(db, obj.id, user)
        else:
            await authorize_snapshot(db, obj, user)
    return obj, parent


async def check_reference(db, project, user, ref):
    try:
        await _locate(db, project, user, ref)
    except HTTPException as exc:
        if exc.status_code == 409 and exc.detail == "Document changed":
            raise
        raise unavailable() from None


async def _file(db, user, entry_id, file_id):
    stmt = _pdf_query().join(PaperLibraryEntry, PaperLibraryEntry.id == PaperFileLink.library_entry_id)
    if not await db.scalar(stmt.with_only_columns(ResearchFile.id).where(
        PaperLibraryEntry.id == entry_id, ResearchFile.id == file_id)):
        raise unavailable()
    file = await db.get(ResearchFile, file_id, populate_existing=True)
    await authorize_research_file(db, user, file)
    return file


async def verify_library(db, project, user, kind, identity, version):
    try:
        if kind == "pdf":
            await _file(db, user, UUID(version), UUID(identity))
        elif kind == "external":
            await require_module(db, project.lab_id, "literature")
            if not get_literature_provider() or identity != config.LITERATURE_PROVIDER:
                raise unavailable()
        else:
            await _locate(db, project, user, Reference(kind=kind, id=identity, version=version))
    except HTTPException:
        raise unavailable() from None


def _metrics(report, size):
    from app.services.analysis_ai import interpretation_result_context
    result = interpretation_result_context(report)
    # Preserve complete values, units and denominators for every included group.
    fields = result["fields"][:size]
    names = {f["key"] for f in fields}
    groups = [
        {"key": g["key"], "row_count": g["row_count"],
         "fields": {k: v for k, v in g["fields"].items() if k in names}}
        for g in result["groups"][:size]
    ]
    return {"fields": fields, "groups": groups, "group_by": result.get("group_by"),
            "warnings": (result.get("warnings") or [])[:4], "total_fields": len(result["fields"]),
            "total_groups": len(result["groups"]),
            "partial": len(fields) < len(result["fields"]) or len(groups) < len(result["groups"])}


def analysis_facts(run):
    from app.services.analysis_engine import AnalysisError
    try:
        if run.source_scope == "project":
            # Synthesis is separate evidence, never an implicit join or a pooled statistic.
            local = run.result["local_results"]
            reports = [{"slot": r["slot_id"], "label": r["label"], **_metrics(r["report"], 2)}
                       for r in local[:4]]
            return {"mode": run.result["mode"], "reports": reports, "total_reports": len(local),
                    "warnings": run.result["warnings"], "join_included": False,
                    "partial": bool(run.result.get("join")) or len(local) > len(reports)
                               or any(r["partial"] for r in reports)}
        if run.engine_version == COMPUTE_ENGINE_VERSION:
            from app.services.analysis_compute_ai import compute_interpretation_result_context
            projection = compute_interpretation_result_context(run.result)
            if len(json.dumps(projection, ensure_ascii=False)) > 6000:
                return {"partial": True, "status": "Computed output too large. Open the report."}
            return projection
        return _metrics(run.result, 4)
    except (AnalysisError, KeyError, TypeError):
        raise unavailable() from None


async def describe(db, project, user, ref, terms=(), *, preview=False):
    obj, parent = await _locate(db, project, user, ref)
    lab = await db.get(Lab, project.lab_id)
    kind = ref.kind
    scope = getattr(obj, "scope_type", "project")
    base = project_browser_path(lab.uid, project.uid if kind == "record" else parent.uid)
    library = {
        "personal": "/knowledge",
        "lab": "/organization/knowledge" if config.is_single_lab else f"/orgs/{quote(lab.uid, safe='')}/knowledge",
        "project": base + ("/literature" if kind == "paper" else "/knowledge"),
    }[scope]
    facts = {"type": kind, "scope": scope}
    if scope == "project":
        facts["project"] = project.name if kind == "record" else parent.name
    key = obj.id
    if kind == "paper":
        paper = await db.get(Paper, obj.paper_id, populate_existing=True)
        title, href = paper.title, f"{library}?paper={key}"
        if not preview:
            facts.update(doi=paper.doi, year=paper.publication_year, author=paper.first_author,
                         abstract=excerpt(paper.abstract, terms, 950), notes=excerpt(obj.notes, terms, 480),
                         basis="abstract" if paper.abstract else "metadata")
            # Favor a PDF containing the terms over another attachment of this paper.
            stmt = _pdf_query().join(PaperLibraryEntry, PaperLibraryEntry.id == PaperFileLink.library_entry_id)
            if terms:
                stmt = stmt.order_by(_matches(terms, ResearchFileBlob.extracted_text).desc())
            for file_id, text in await db.execute(stmt.where(PaperLibraryEntry.id == key)
                                                .order_by(PaperFileLink.id).limit(3)):
                try:
                    file = await _file(db, user, key, file_id)
                except HTTPException as exc:
                    if exc.status_code in (403, 404):
                        continue
                    raise
                spans = excerpt(text, terms, 2600)
                facts.update(basis="pdf", passages=spans, extracted_characters=len(text))
                facts["_file"] = file.id
                break
    elif kind == "knowledge":
        title, href = obj.title, f"{library}?view=items&item={key}"
        facts.update(state=obj.state, revision=obj.revision)
        if not preview:
            facts["passages"] = excerpt(obj.body, terms, 1600)
    elif kind == "document":
        title = obj.title
        href = (f"{base}/documents?read={key}&standalone=1" if scope == "project"
                else f"/research-documents?read={key}&standalone=1")
        facts.update(revision=obj.revision, revised=obj.updated_at.isoformat())
        if not preview:
            facts["passages"] = excerpt(obj.body, terms, 2600)
    elif kind == "protocol":
        title, href = obj.name, f"{base}/protocols/{quote(obj.uid, safe='')}/protocol"
        facts.update(version=obj.latest_version, description=(obj.description or "")[:500])
        if not preview:
            aimd = await db.scalar(select(ProtocolVersion.aimd).where(
                ProtocolVersion.protocol_id == key, ProtocolVersion.version == obj.latest_version))
            facts["passages"] = excerpt(aimd, terms, 1700)
    elif kind == "analysis":
        title = obj.question or "Analysis"
        href = f"{base}/analysis?runId={key}" + (
            "&scope=project" if obj.source_scope == "project" else f"&protocolId={obj.protocol_id}")
        facts.update(completed=obj.finished_at.isoformat() if obj.finished_at else None)
        if not preview:
            facts["metrics"] = analysis_facts(obj)
    else:
        from app.routers.records import build_record_search_document
        title = f"{parent.name} · #{obj.number} · v{obj.version}"
        href = f"{base}/protocols/{parent.uid}/v{obj.protocol_version}/record/{key}/v{obj.version}"
        facts.update(type="Record", protocol_version=obj.protocol_version)
        if not preview:
            text = await db.scalar(select(build_record_search_document()).where(
                Record.id == key, Record.version == obj.version))
            facts["passages"] = excerpt(text, terms, 2000)
    return {"guard": (kind, str(key), ref.version if kind == "record" else None),
            "title": title, "href": href, "facts": facts}


async def candidates(db, project, user, kind, terms, *, area="current", preview=False,
                     limit=5, start=None, end=None):
    if area == "personal" and kind in {"protocol", "record", "analysis"}:
        return []
    if kind == "record":
        if area != "current":
            return []
        from app.routers.records import build_record_search_document
        query = (select(Record.id, Record.version).join(Protocol, Protocol.id == Record.protocol_id)
                 .where(Protocol.project_id == project.id, Record.deleted_at.is_(None),
                        Protocol.deleted_at.is_(None)).order_by(Record.id.desc(), Record.version.desc()))
        if terms:
            query = query.where(_matches(terms, Protocol.name, build_record_search_document()))
    else:
        query = _query(project, user, kind, area, terms, start=start, end=end)
    items = []
    for row in await db.execute(query.limit(48)):
        ref = Reference(kind=kind, id=row[0], version=row[1] if kind == "record" else None)
        try:
            item = await describe(db, project, user, ref, terms, preview=preview)
        except HTTPException as exc:
            if exc.status_code in (403, 404, 409) or exc.detail == "Permission denied":
                continue
            raise
        items.append(item)
        if len(items) == limit:
            break
    return items


def _similarity(a, b):
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / max(1e-12, math.hypot(*a) * math.hypot(*b))


async def rank_candidates(items, terms, usage, *, fallback):
    """Rerank a small authorized set. Embeddings are transient and never shared across users."""
    if not terms or not items:
        return items
    query = " ".join(terms)
    if config.effective_embeddings_enabled and (fallback or len(items) > 1):
        texts = [query, *(i["title"] + " " + json.dumps(
            {k: i["facts"][k] for k in ("abstract", "description", "passages") if k in i["facts"]},
            ensure_ascii=False)[:640] for i in items)]
        try:
            async with asyncio.timeout(6):
                vec, *vectors = await text_embeddings(texts, usage_context=usage)
            scored = [(_similarity(vec, v), item) for v, item in zip(vectors, items, strict=True)]
            return [item for score, item in sorted(scored, key=lambda x: -x[0])
                    if not fallback or score >= 0.55]
        except (HTTPException, httpx.HTTPError, TimeoutError, ValueError):
            # Never silently substitute unrelated candidates when semantic search is unavailable.
            pass
    return [] if fallback else items


async def external_papers(project, db, text):
    await require_module(db, project.lab_id, "literature")
    provider = get_literature_provider()
    parts = text.split(maxsplit=1)
    if provider is None:
        raise HTTPException(503, "No LiteratureProvider is configured")
    if len(parts) != 2 or len(parts[1]) > 500:
        raise HTTPException(422, "Provide an external search query of 1–500 characters")
    # Only the explicitly typed query leaves the platform. No model-generated search terms.
    async with asyncio.timeout(12):
        rows = await provider.search(parts[1], 6)
    result = []
    for row in rows[:6]:
        if not isinstance(row, dict):
            continue
        doi = str(row.get("doi") or "").strip()
        title = str(row.get("title") or "").strip()[:400]
        if not title or not re.fullmatch(r"10\.\d{4,9}/[^\s]{1,200}", doi):
            continue
        result.append({
            "guard": ("external", config.LITERATURE_PROVIDER, doi),
            "title": title, "href": "https://doi.org/" + quote(doi, safe="/"),
            "facts": {"type": "external", "doi": doi,
                      "abstract": str(row.get("abstract") or "")[:1200],
                      "basis": "abstract" if row.get("abstract") else "metadata"},
        })
    return result


async def _audit_files(db, user, items):
    from sqlalchemy.ext.asyncio import AsyncSession
    files = {item["facts"].get("_file") for item in items} - {None}
    if not files:
        return
    # Keep the conversation's advisory lock and retain the audit on model failure/cancel.
    async with AsyncSession(bind=db.bind) as audit:
        for key in files:
            file = await db.get(ResearchFile, key)
            audit.add(ResearchFileAccessAudit(research_file_id=key, lab_id=file.lab_id,
                      actor_user_id=user.id, action="aira_research", outcome="authorized"))
        await audit.commit()


async def collect_library(evidence, plan, references, forced, message, report, usage, start, end):
    db, user, project = evidence.db, evidence.user, evidence.project
    kinds = list(dict.fromkeys(plan.libraries))
    if forced:
        kinds = [forced]
    elif plan.focus == "research" and not kinds:
        kinds = ["paper", "knowledge", "document", "analysis", "protocol"]
    selected = []
    for ref in references:
        try:
            item = await describe(db, project, user, ref, plan.terms)
        except HTTPException as exc:
            if exc.status_code in (403, 404, 409) or exc.detail == "Permission denied":
                raise unavailable() from None
            raise
        item["facts"]["selected"] = True
        selected.append(item)

    if plan.as_known_then or plan.meeting_boundary:
        if selected:
            # Explicit live references are allowed for comparison, never as past evidence.
            for item in selected:
                item["facts"]["current_reference_only"] = True
        # A current PDF or protocol must never be presented as a historical snapshot.
        if kinds:
            evidence.coverage["limited"].append("current library excluded for historical question")
        kinds = []
    checked = {}
    for kind in kinds:
        report("literature" if kind in {"paper", "external"} else "research")
        if kind == "external":
            rows = await external_papers(project, db, message)
        elif kind == "record":
            if not any(i["guard"][0] == "record" for i in evidence.items):
                await evidence.records(plan.terms, start, end, False)
            checked[kind] = sum(i["guard"][0] == "record" for i in evidence.items)
            continue
        else:
            rows = await candidates(db, project, user, kind, plan.terms, start=start, end=end)
            fallback = False
            if not rows and plan.terms and config.effective_embeddings_enabled and kind in {"paper", "knowledge", "document"}:
                rows = await candidates(db, project, user, kind, [], start=start, end=end)
                fallback = True
            if kind in {"paper", "knowledge", "document"} and rows:
                await _audit_files(db, user, rows)
                rows = await rank_candidates(rows, plan.terms, usage, fallback=fallback)
        if len(rows) > 3:
            evidence.coverage["limited"].append(kind)
        checked[kind] = len(rows[:3])
        selected.extend(rows[:3])
    await _audit_files(db, user, [i for i in selected if i["facts"].get("selected")])
    if checked:
        evidence.coverage["libraries"] = checked
    # Keep pinned sources first. Never expose internal file keys to either model.
    unique = {}
    for item in [*selected, *evidence.items]:
        file_id = item["facts"].pop("_file", None)
        if file_id:
            evidence.additional_guards.add(("pdf", str(file_id), item["guard"][1]))
        metrics = item["facts"].get("metrics")
        if metrics and metrics.get("partial"):
            evidence.coverage["limited"].append("analysis")
        key = item["guard"]
        if key[0] == "document":
            key = ("entry", key[1], None)
        unique.setdefault(key, item)
    evidence.items = list(unique.values())
