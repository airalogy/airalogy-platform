"""Synthetic project evidence tests with no external requests."""
import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import select, update

from app.models.knowledge import (
    KnowledgeItem, Paper, PaperFileLink, PaperLibraryEntry, ResearchFile, ResearchFileAccessAudit, ResearchFileBlob,
)
from app.models.protocol_version import ProtocolVersion
from app.routers import meetings, research_documents as docs
from app.routers.depends import create_access_token
from app.services import project_answers, project_library as lib
from tests.test_meetings import client, integration
from tests.test_record_analysis_postgres import add_record, confirm, database, execute_job, preview, seed_analysis


def test_bounded_extracts_and_commands():
    text = "start" + "x" * 9800 + "low drift" + "y" * 8500 + "repeatability"
    spans = lib.excerpt(text, ["drift", "repeatability"], 900)
    assert all(text[s["offset"]:].startswith(s["text"]) for s in spans)
    assert "drift" in spans[0]["text"] and "repeatability" in spans[1]["text"]
    assert sum(len(s["text"]) for s in spans) <= 900
    assert lib.command("/检索文献 温度") == lib.command("/papers temperature") == "paper"
    assert not lib.command("review /external confidential")
    assert not lib.command("/externalize sample")
    assert not lib.command(" ")
    with pytest.raises(ValueError):
        lib.Reference(kind="paper", id=uuid4(), version=3)
    with pytest.raises(ValueError):
        lib.Reference(kind="record", id=uuid4())


def test_authorized_candidate_ranking(monkeypatch):
    monkeypatch.setattr(type(lib.config), "effective_embeddings_enabled", property(lambda _: True))
    items = [{"title": t, "facts": {}} for t in ("unrelated", "match")]

    async def embeddings(texts, usage_context):
        assert texts == ["term", "unrelated {}", "match {}"]
        return [[1, 0], [0, 1], [1, 0]]

    monkeypatch.setattr(lib, "text_embeddings", embeddings)
    assert asyncio.run(lib.rank_candidates(items, ["term"], None, fallback=True)) == [items[1]]

    async def failure(*args, **kwargs):
        raise TimeoutError()

    monkeypatch.setattr(lib, "text_embeddings", failure)
    assert not asyncio.run(lib.rank_candidates(items, ["term"], None, fallback=True))
    assert asyncio.run(lib.rank_candidates(items, ["term"], None, fallback=False)) == items


async def paper_fixture(sessions, seed, scope="project", visibility=None):
    fields = {"scope_type": scope, "visibility": visibility or ("private" if scope == "personal" else scope)}
    if scope == "personal":
        fields["owner_user_id"] = seed.owner.id
    else:
        fields["lab_id"] = seed.lab.id
        if scope == "project":
            fields["project_id"] = seed.project.id
    async with sessions() as db:
        paper = Paper(title=f"{scope} {visibility or ''} reference", abstract="Calibration comparison",
                      candidate_fingerprint=uuid4().hex)
        text = "Outline. " * 1900 + "Measurement drift is linked to a loose cable in the test rig." + " Appendix." * 1800
        blob = ResearchFileBlob(checksum_sha256=uuid4().hex * 2, size_bytes=len(text), content_type="application/pdf",
                                extracted_text=text, storage_object_key=str(uuid4()))
        db.add_all([paper, blob])
        await db.flush()
        entry = PaperLibraryEntry(paper_id=paper.id, imported_by_user_id=seed.owner.id, source_type="pdf", **fields)
        file = ResearchFile(blob_id=blob.id, filename="synthetic.pdf", uploaded_by_user_id=seed.owner.id, **fields)
        db.add_all([entry, file])
        await db.flush()
        db.add(PaperFileLink(library_entry_id=entry.id, research_file_id=file.id))
        await db.commit()
        return entry, file


@integration
def test_research_sources_authorization_and_replay(monkeypatch):
    monkeypatch.setattr(meetings.config, "AI_ENABLED", True)
    monkeypatch.setattr(meetings.config, "DASHSCOPE_API_KEY", "synthetic-unused")
    monkeypatch.setattr(type(lib.config), "effective_embeddings_enabled", property(lambda _: False))
    packets = []

    async def model(**kwargs):
        packet = await kwargs["search"](project_answers.SearchPlan(
            focus="research", terms=["measurement", "drift", "synthetic"],
            libraries=["paper", "knowledge", "document", "protocol", "analysis", "record"],
        ))
        packets.append(packet["evidence"])
        return project_answers.ProjectAnswer(parts=[
            project_answers.AnswerPart(kind="finding", text="Synthetic", sources=list(range(1, len(packet["evidence"]) + 1)))
        ])

    monkeypatch.setattr(project_answers, "aira_grounded_answer", model)

    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            other = await seed_analysis(sessions)
            entry, file = await paper_fixture(sessions, seed)
            private, _ = await paper_fixture(sessions, seed, "personal")
            hidden, _ = await paper_fixture(sessions, seed, visibility="restricted")
            outside, _ = await paper_fixture(sessions, other)
            record = await add_record(sessions, seed, 42)
            plan = await preview(sessions, seed, user=seed.owner)
            analysis = await confirm(sessions, seed, plan, user=seed.owner)
            await execute_job(sessions, analysis)
            async with sessions() as db:
                await db.execute(update(ProtocolVersion).where(
                    ProtocolVersion.protocol_id == seed.protocol.id
                ).values(aimd="A distinct appendix keyword Midline829."))
                db.add(KnowledgeItem(scope_type="lab", lab_id=seed.lab.id, visibility="lab", kind="note",
                                     title="Measurement", body="Check cables", state="reviewed",
                                     created_by_user_id=seed.owner.id, reviewed_by_user_id=seed.owner.id))
                await db.commit()
                await docs.create_document(docs.DocumentCreate(
                    scope_type="project", project_id=seed.project.id, title="Synthetic report",
                    body="Results in the middle. " * 1300 + "Drift reached 2 units."), seed.owner, db)
            pid = str(seed.project.id)
            owner = {"Auth-Token": create_access_token(seed.owner)}
            async with client(sessions) as http:
                async def ask(message, refs=(), auth=owner):
                    return await http.post("/meetings/aira/answer", headers=auth, json={
                        "message": message, "project_id": pid, "references": list(refs),
                        "conversation_id": str(uuid4()), "request_id": str(uuid4()), "expected_turns": 0,
                    })
                async def pick(kind, area="current"):
                    r = await http.get("/meetings/aira/references", headers=owner, params={
                        "kind": kind, "project_id": pid, "area": area,
                    })
                    assert r.status_code == 200, r.text
                    return r.json()
                body_search = await http.get("/meetings/aira/references", headers=owner, params={
                    "kind": "protocol", "project_id": pid, "q": "Midline829",
                })
                assert [row["id"] for row in body_search.json()] == [str(seed.protocol.id)]
                assert [p["id"] for p in await pick("paper")] == [str(entry.id)]
                assert [p["id"] for p in await pick("paper", "personal")] == [str(private.id)]
                for kind in ("record", "knowledge", "document", "protocol", "analysis"):
                    assert len(await pick(kind)) == 1, kind
                for key in (outside.id, hidden.id):
                    assert (await ask("read", [{"kind": "paper", "id": str(key)}])).status_code == 404
                assert (await ask("read", [{"kind": "paper", "id": str(private.id), "current": True}])).status_code == 404
                document = (await pick("document"))[0]
                assert (await ask("read", [{"kind": "document", "id": document["id"], "current": True, "revision": 999}])).status_code == 409
                assert not packets
                res = await ask("Why is there drift?", [{"kind": "record", "id": str(record.id), "version": 1}])
                assert res.status_code == 200, res.text
                result = res.json()
                turn = result["turns"][0]
                assert set(turn["retrieval"]["counts"]) == lib.KINDS
                assert "loose cable" in str(packets[0]) and "Drift reached" in str(packets[0])
                assert "loose cable" not in res.text and "_file" not in str(packets[0])
                assert all(str(x.id) not in res.text for x in (outside, private, hidden))
                assert sum(p["type"] == "Record" for p in packets[0]) == 1
                metrics = next(p for p in packets[0] if p["type"] == "analysis")["metrics"]
                assert metrics["groups"][0]["row_count"] == 1 and metrics["fields"]
                queries = []

                class Provider:
                    async def search(self, query, limit):
                        queries.append(query)
                        return [{"title": "Found", "doi": "10.1234/synthetic", "abstract": "Matched."},
                                {"title": "Invalid", "doi": "https://invalid.example"}]

                monkeypatch.setattr(lib, "get_literature_provider", lambda: None)
                assert (await ask("/external optics")).status_code == 503
                monkeypatch.setattr(lib.config, "LITERATURE_PROVIDER", "scholar")
                monkeypatch.setattr(lib, "get_literature_provider", Provider)
                external = await ask("/站外文献 optics", [{"kind": "paper", "id": str(private.id)}])
                assert external.status_code == 200, external.text
                links = external.json()["turns"][0]["sources"]
                assert [s["href"] for s in links if s["kind"] == "external"] == ["https://doi.org/10.1234/synthetic"]
                assert queries == ["optics"]
                selected = await ask("/papers compare", [{"kind": "paper", "id": str(private.id)}])
                assert selected.status_code == 200, selected.text
                assert {x["type"] for x in packets[-1]} == {"paper"}
                assert {x["scope"] for x in packets[-1]} == {"personal", "project"}
                assert (await ask("read", [{"kind":"paper", "id":str(private.id)}],
                                  {"Auth-Token": create_access_token(seed.analyst)})).status_code == 404
                assert queries == ["optics"]
                path = "/meetings/aira/conversations/" + result["id"]
                assert (await http.get(path, headers=owner)).status_code == 200
                async with sessions() as db:
                    assert await db.scalar(select(ResearchFileAccessAudit.id).where(
                        ResearchFileAccessAudit.research_file_id == file.id, ResearchFileAccessAudit.action == "aira_research"))
                    await db.execute(update(ResearchFile).where(ResearchFile.id == file.id).values(visibility="restricted"))
                    await db.commit()
                assert (await http.get(path, headers=owner)).status_code == 404

    asyncio.run(run())



@integration
def test_multi_protocol_results_stay_separate(monkeypatch):
    from tests.test_project_analyses_postgres import computed_project, project_scope

    monkeypatch.setattr(lib.config, "LAB_STRUCTURE_MODE", "flat")

    async def run():
        async with database() as sessions:
            fixture = await project_scope(sessions)
            result = await computed_project(sessions, fixture)
            scope = fixture.scope
            async with sessions() as db:
                ref = lib.Reference(kind="analysis", id=result["id"], current=True)
                item = await lib.describe(db, scope.project, scope.analyst, ref)
                metrics = item["facts"]["metrics"]
                assert metrics["total_reports"] == 2
                assert {r["slot"]: r["groups"][0]["fields"]["value"]["mean"]
                        for r in metrics["reports"]} == {"first": 3, "second": 15}
                assert "scope=project" in item["href"]
                assert "source_digest" not in str(item)
                with pytest.raises(lib.HTTPException) as failure:
                    await lib.describe(db, scope.project, scope.owner, ref)
                assert failure.value.status_code == 404

    asyncio.run(run())
