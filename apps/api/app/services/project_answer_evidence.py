"""Select bounded project evidence and recheck the entire model input on replay."""

from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import DateTime, String, and_, cast, func, or_, select, true
from sqlalchemy.dialects.postgresql import JSONB

from app.models.activity_time import activity_instant
from app.models.lab import Lab
from app.models.meeting import Meeting, MeetingWorkLink
from app.models.project_work import ProjectWork
from app.models.protocol import Protocol
from app.models.record import Record
from app.models.research import ResearchEvent, ResearchTask
from app.models.research_document import ResearchDocument
from app.models.research_log import ResearchLogEntry, ResearchLogRevision
from app.services.browser_paths import project_browser_path
from app.services.document_browse import date_bounds
from app.services.document_listing import project_location, updated_order, visible_documents
from app.services.meetings import meeting_read_condition
from app.services.project_people import organization_names, show_current_owners
from app.services.project_work_contracts import PUBLIC_STATES
from app.services.record_analyses import analysis_scope
from app.services.research_runtime import has_research_capability
from app.services.workflow_files import authorize_record_files

LIMIT = 12


def workload_summary(assignments):
    """Count each current task once, keeping people with the same name distinct."""
    groups = {}
    unassigned = []
    for owner, name, number, state in assignments:
        if not owner:
            unassigned.append(number)
            continue
        group = groups.setdefault(
            owner, {"assignee": name, "open": [], "done": [], "cancelled": []}
        )
        group[state if state in {"done", "cancelled"} else "open"].append(number)
    for group in groups.values():
        for key in ("open", "done", "cancelled"):
            group[key].sort(key=lambda n: n or 0)
        group["open_count"] = len(group["open"])
    maximum = max((g["open_count"] for g in groups.values()), default=0)
    leaders = [
        g["assignee"] for g in groups.values() if maximum and g["open_count"] == maximum
    ]
    return {
        "by_assignee": list(groups.values()),
        "unassigned": sorted(unassigned, key=lambda n: n or 0),
        "most_open": {"count": maximum, "assignees": leaders, "tie": len(leaders) > 1},
    }


def match_terms(query, terms, *columns):
    if terms:
        query = query.where(
            or_(
                *(
                    col.icontains(term, autoescape=True)
                    for term in terms
                    for col in columns
                )
            )
        )
    return query


def in_window(query, column, start, end):
    if start:
        query = query.where(column >= start)
    if end:
        query = query.where(column < end)
    return query


def entry_query(project_id, user_id):
    return select(ResearchLogEntry).where(
        ResearchLogEntry.project_id == project_id,
        ResearchLogEntry.archived_at.is_(None),
        meeting_read_condition(user_id),
    )


def work_query(project_id):
    return (
        select(ResearchTask, ProjectWork)
        .join(ProjectWork, ProjectWork.task_id == ResearchTask.id)
        .where(
            ResearchTask.project_id == project_id, ResearchTask.archived_at.is_(None)
        )
    )


def access_denied(exc):
    return exc.status_code in (403, 404) or (
        exc.status_code == 400 and exc.detail == "Permission denied"
    )


async def verify_sources(db, user, project, turns):
    """Include uncited evidence. Even paraphrases can disclose a withdrawn source."""
    refs = {tuple(ref) for turn in turns for ref in turn.get("guards", [])}
    if not refs:
        return
    unavailable = HTTPException(404, "Conversation unavailable")
    from app.services.project_library import KINDS, verify_library
    for kind, identity, version in refs:
        if kind in (KINDS - {"record"}) | {"pdf", "external"}:
            await verify_library(db, project, user, kind, identity, version)
    if any(
        kind not in KINDS | {"work", "entry", "project", "pdf", "external"}
        or (kind == "project" and identity != str(project.id))
        for kind, identity, _ in refs
    ):
        raise unavailable
    for kind, query in (
        ("work", work_query(project.id).with_only_columns(ResearchTask.id)),
        (
            "entry",
            entry_query(project.id, user.id).with_only_columns(ResearchLogEntry.id),
        ),
    ):
        ids = {UUID(i) for k, i, _ in refs if k == kind}
        if not ids:
            continue
        if kind == "entry" and not await has_research_capability(
            db, user=user, project=project, capability="log.read"
        ):
            raise unavailable
        column = ResearchTask.id if kind == "work" else ResearchLogEntry.id
        if set(await db.scalars(query.where(column.in_(ids)))) != ids:
            raise unavailable
    access = {}
    for kind, identity, version in refs:
        if kind != "record":
            continue
        record = await db.get(Record, (UUID(identity), version), populate_existing=True)
        if not record or record.deleted_at:
            raise unavailable
        try:
            if record.protocol_id not in access:
                access[record.protocol_id] = await analysis_scope(
                    db, record.protocol_id, user
                )
            _, parent, own = access[record.protocol_id]
            if parent.id != project.id or (own and record.user_id != user.id):
                raise unavailable
            await authorize_record_files(db, record.data, user)
        except HTTPException as exc:
            if access_denied(exc):
                raise unavailable from exc
            raise


class ProjectEvidence:
    def __init__(self, db, project, user, time_zone):
        self.db, self.project, self.user = db, project, user
        self.zone = ZoneInfo(time_zone)
        self.items = []
        self.coverage = {"time_zone": time_zone, "limited": []}
        self.base = ""
        self.related_work = set()
        self.additional_guards = set()
        self.anchor_guard = None

    def add(self, kind, identity, version, title, href, **facts):
        self.items.append(
            {
                "guard": (kind, str(identity), version),
                "title": title,
                "href": href,
                "facts": facts,
            }
        )

    def guards(self):
        refs = {item["guard"] for item in self.items}
        refs.update(self.additional_guards)
        refs.update(("work", str(i), None) for i in self.related_work)
        if self.anchor_guard:
            refs.add(self.anchor_guard)
        return sorted(refs)

    def stamp(self, value):
        return value.astimezone(self.zone).isoformat() if value else None

    async def rows(self, query, category):
        rows = (await self.db.execute(query.limit(LIMIT + 1))).all()
        if len(rows) > LIMIT:
            self.coverage["limited"].append(category)
        return rows[:LIMIT]

    def entry(self, entry, meeting, document, snapshot=None):
        data = snapshot or {}
        instant = (
            datetime.fromisoformat(data["occurred_at"])
            if data.get("occurred_at")
            else entry.occurred_at
        )
        occurred = self.stamp(instant)
        meeting_data = data.get("meeting") or {}
        status = meeting_data.get("status", meeting.status) if meeting else None
        scheduled = (
            meeting_data.get("scheduled_at", self.stamp(meeting.scheduled_at))
            if meeting
            else None
        )
        if meeting:
            link = f"{self.base}/meetings?meeting={entry.id}"
            if (
                data.get("meeting", {}).get("time_precision", meeting.time_precision)
                == "date"
            ):
                occurred = (
                    instant.astimezone(
                        ZoneInfo(
                            data.get("meeting", {}).get("time_zone", meeting.time_zone)
                        )
                    )
                    .date()
                    .isoformat()
                )
        elif document:
            link = f"/research-documents/{entry.id}?revision={data.get('revision', entry.revision)}"
        else:
            link = f"{self.base}/records?entry={entry.id}"
        self.add(
            "entry",
            entry.id,
            None,
            data.get("title", entry.title),
            link,
            type="meeting" if meeting else entry.kind,
            occurred=None if status in {"planned", "cancelled"} else occurred,
            meeting_status=status,
            scheduled=scheduled,
            recorded=self.stamp(entry.created_at),
            revised=data.get("revision_saved_at", self.stamp(entry.updated_at)),
            revision=data.get("revision", entry.revision),
            body=data.get("body", entry.body)[:1800],
            completed=[
                text[:400]
                for text in data.get("completed_items", entry.completed_items)[:5]
            ],
            next_steps=[
                text[:400] for text in data.get("next_steps", entry.next_steps)[:5]
            ],
            risks=[text[:400] for text in data.get("risks", entry.risks)[:5]],
        )

    def documents(self):
        return visible_documents([project_location([self.project.id])], self.user.id)

    async def recent_documents(self):
        # A listing needs only shared metadata, never bodies or personal edit drafts.
        lab = await self.db.get(Lab, self.project.lab_id)
        self.base = project_browser_path(lab.uid, self.project.uid)
        entry = ResearchLogEntry
        query = self.documents().with_only_columns(
            entry.id, entry.title, entry.updated_at,
        ).order_by(*updated_order())
        for key, title, updated in await self.rows(query, "documents"):
            self.add(
                "entry", key, None, title, f"{self.base}/documents?read={key}&standalone=1",
                type="document", revised=self.stamp(updated),
            )

    async def collect(self, plan, meeting_id, *, numbers=None):
        lab = await self.db.get(Lab, self.project.lab_id)
        self.base = project_browser_path(lab.uid, self.project.uid)
        start, end = date_bounds(plan.date_from, plan.date_to, self.zone.key)
        if plan.focus == "research" and not meeting_id and not plan.meeting_boundary and not plan.as_known_then and numbers is None:
            if plan.include_records:
                await self.records(plan.terms, start, end, False)
            return
        if (
            plan.focus == "workload"
            and not plan.as_known_then
            and not plan.meeting_boundary
            and not meeting_id
            and not start
            and not end
        ):
            # Workload is a snapshot, without unrelated notes or past transitions.
            # A status or assignee label is not a substring of the task title.
            self.coverage["scope"] = "current_work_only"
            if numbers is not None:
                self.coverage["work_numbers"] = numbers
            await self.work(plan.model_copy(update={"terms": []}), start, end, numbers=numbers)
            return
        log_access = await has_research_capability(
            self.db, user=self.user, project=self.project, capability="log.read"
        )
        entries = (
            entry_query(self.project.id, self.user.id)
            .outerjoin(Meeting, Meeting.document_id == ResearchLogEntry.id)
            .outerjoin(ResearchDocument, ResearchDocument.id == ResearchLogEntry.id)
            .add_columns(Meeting, ResearchDocument)
        )
        entries = entries.where(
            or_(Meeting.document_id.is_(None), Meeting.status == "held")
        )
        anchor = None
        if log_access and (plan.meeting_boundary or meeting_id):
            meetings = entries.where(Meeting.status == "held")
            if meeting_id and not plan.meeting_boundary:
                meetings = meetings.where(Meeting.document_id == meeting_id)
            if plan.meeting_title:
                meetings = match_terms(
                    meetings, [plan.meeting_title], ResearchLogEntry.title
                )
            latest = (
                await self.db.execute(
                    meetings.order_by(
                        ResearchLogEntry.occurred_at.desc(), ResearchLogEntry.id.desc()
                    ).limit(2)
                )
            ).all()
            if latest:
                anchor = latest[0]
            if plan.meeting_boundary and len(latest) == 2:
                first, second = latest
                same_day = (
                    first[0].occurred_at.astimezone(self.zone).date()
                    == second[0].occurred_at.astimezone(self.zone).date()
                )
                if first[0].occurred_at == second[0].occurred_at or (
                    same_day and any(row[1].time_precision == "date" for row in latest)
                ):
                    self.coverage["ambiguous_meeting_boundary"] = True
                    for row in latest:
                        self.entry(*row)
                    return
        if plan.meeting_boundary and not anchor:
            self.coverage["unresolved_meeting"] = True
            return
        if anchor:
            entry, meeting, _ = anchor
            boundary = entry.occurred_at
            if meeting.time_precision == "date":
                day = boundary.astimezone(ZoneInfo(meeting.time_zone)).date()
                day_start, day_end = date_bounds(day, day, meeting.time_zone)
                # Strictly before/since: same-day order cannot be inferred.
                boundary = day_start if plan.meeting_boundary == "before" else day_end
            if plan.meeting_boundary == "before":
                end = min(end, boundary) if end else boundary
            if plan.meeting_boundary == "since":
                start = max(start, boundary) if start else boundary
        self.coverage.update(
            start=self.stamp(start), end_exclusive=self.stamp(end), terms=plan.terms
        )
        historical = plan.as_known_then
        if historical and not end:
            self.coverage["missing_historical_cutoff"] = True
            return
        if numbers is not None:
            # Explicit issue references must never fall back to unrelated project data.
            self.coverage["work_numbers"] = numbers
            await self.work(plan.model_copy(update={"terms": []}), start, end, numbers=numbers)
            return
        if anchor:
            if historical and anchor[0].updated_at >= end:
                self.coverage["meeting_boundary_only"] = True
                # Guard even the derived date against later meeting ACL changes.
                self.anchor_guard = ("entry", str(anchor[0].id), None)
            else:
                self.entry(*anchor)
        documents = plan.focus == "documents"
        if documents and not log_access:
            self.coverage["document_access"] = False
            return
        if log_access and plan.focus != "record":
            query = self.documents() if documents else entries
            occurrence = ResearchLogEntry.updated_at if documents else ResearchLogEntry.occurred_at
            if documents:
                self.coverage["scope"] = "project_documents_by_update"
            if historical:
                revisions = (
                    select(ResearchLogRevision)
                    .where(
                        ResearchLogRevision.log_entry_id == ResearchLogEntry.id,
                        ResearchLogRevision.created_at < end,
                    )
                    .order_by(ResearchLogRevision.revision.desc())
                    .limit(1)
                    .lateral()
                )
                occurrence = cast(
                    revisions.c.snapshot["occurred_at"].as_string(),
                    DateTime(timezone=True),
                )
                query = query.join(revisions, true())
                if documents:
                    occurrence = revisions.c.created_at
                else:
                    query = query.where(
                        or_(
                            Meeting.document_id.is_(None),
                            revisions.c.snapshot["meeting"]["status"].as_string()
                            == "held",
                        )
                    )
                query = query.add_columns(
                    revisions.c.snapshot,
                    revisions.c.revision,
                    revisions.c.created_at.label("saved_at"),
                )
                query = match_terms(
                    query,
                    plan.terms,
                    revisions.c.snapshot["title"].as_string(),
                    revisions.c.snapshot["body"].as_string(),
                )
            else:
                query = match_terms(
                    query, plan.terms, ResearchLogEntry.title, ResearchLogEntry.body
                )
            query = in_window(query, occurrence, start, end)
            if anchor:
                query = query.where(ResearchLogEntry.id != anchor[0].id)
            order = updated_order() if documents and not historical else (
                occurrence.desc(), ResearchLogEntry.id.desc() if documents else ResearchLogEntry.id
            )
            for row in await self.rows(
                query.order_by(*order), "documents" if documents else "logs",
            ):
                source = (row[0], None, row[1]) if documents else row[:3]
                if historical:
                    self.entry(
                        *source,
                        snapshot={
                            **row.snapshot,
                            "revision": row.revision,
                            "revision_saved_at": self.stamp(row.saved_at),
                        },
                    )
                else:
                    self.entry(*source)
                if documents and plan.terms:
                    from app.services.project_library import excerpt
                    facts = self.items[-1]["facts"]
                    body = row.snapshot.get("body", "") if historical else row[0].body
                    spans = excerpt(body, plan.terms, 1800)
                    facts["body"] = "\n…\n".join(span["text"] for span in spans)
        if documents:
            return
        if plan.focus != "record":
            if log_access and plan.focus == "next" and not historical:
                upcoming = (
                    entry_query(self.project.id, self.user.id)
                    .join(Meeting, Meeting.document_id == ResearchLogEntry.id)
                    .add_columns(Meeting)
                    .where(Meeting.status == "planned")
                )
                upcoming = match_terms(
                    upcoming, plan.terms, ResearchLogEntry.title, ResearchLogEntry.body
                )
                upcoming = in_window(upcoming, Meeting.scheduled_at, start, end)
                for entry, meeting in await self.rows(
                    upcoming.order_by(
                        Meeting.scheduled_at.asc().nullslast(), ResearchLogEntry.id
                    ),
                    "planned meetings",
                ):
                    self.entry(entry, meeting, None)
            await self.work(plan, start, end)
            await self.meeting_links(end if historical else None)
        if plan.include_records or plan.focus in ("record", "progress"):
            await self.records(plan.terms, start, end, historical)

    async def meeting_links(self, cutoff):
        by_id = {
            UUID(item["guard"][1]): item
            for item in self.items
            if item["facts"]["type"] == "meeting"
        }
        if not by_id:
            return
        query = (
            select(MeetingWorkLink, ResearchTask)
            .join(ResearchTask, ResearchTask.id == MeetingWorkLink.task_id)
            .where(
                MeetingWorkLink.meeting_id.in_(by_id),
                ResearchTask.project_id == self.project.id,
                ResearchTask.archived_at.is_(None),
            )
        )
        if cutoff:
            query = query.where(MeetingWorkLink.created_at < cutoff)
        for link, task in await self.rows(
            query.order_by(MeetingWorkLink.created_at.desc(), ResearchTask.id),
            "meeting action links",
        ):
            self.related_work.add(task.id)
            facts = by_id[link.meeting_id]["facts"]
            facts.setdefault("linked_work", []).append(
                {
                    "task_id": str(task.id),
                    "title_now": None if cutoff else task.title,
                    "relation": link.relation,
                    "linked_meeting_revision": link.source_revision,
                    "linked_at": self.stamp(link.created_at),
                }
            )

    async def work(self, plan, start, end, *, numbers=None):
        base = work_query(self.project.id)
        if numbers is not None:
            base = base.where(ResearchTask.work_number.in_(numbers))
        if not plan.as_known_then:
            if not plan.terms and numbers is None:
                counts = await self.db.execute(
                    base.with_only_columns(ResearchTask.status, func.count()).group_by(
                        ResearchTask.status
                    )
                )
                self.add(
                    "project",
                    self.project.id,
                    None,
                    self.project.name,
                    f"{self.base}/work",
                    type="work_summary",
                    current_state_counts={
                        PUBLIC_STATES[state]: count for state, count in counts
                    },
                )
            query = match_terms(
                base,
                plan.terms,
                ResearchTask.title,
                ProjectWork.blocker,
                ProjectWork.next_step,
                ResearchTask.goal,
            )
            query = query.order_by(
                (ResearchTask.status == "paused").desc(),
                ResearchTask.updated_at.desc(),
                ResearchTask.id,
            )
            rows = await self.rows(query, "current work")
            if not plan.terms and plan.focus in {"progress", "next"}:
                nearest = (
                    await self.db.execute(
                        base.where(
                            ProjectWork.kind == "milestone",
                            ResearchTask.status.not_in(["completed", "cancelled"]),
                        )
                        .order_by(
                            func.coalesce(
                                ProjectWork.planned_end, ProjectWork.planned_start
                            )
                            .asc()
                            .nullslast(),
                            ResearchTask.id,
                        )
                        .limit(1)
                    )
                ).first()
                if nearest and all(task.id != nearest[0].id for task, _ in rows):
                    rows.append(nearest)
            names = await organization_names(
                self.db,
                self.project.lab_id,
                {w.assignee_user_id for _, w in rows if w.assignee_user_id},
            )
            assignments_info = [
                {"project_id": self.project.id, "assignee_person_id": w.assignee_person_id}
                for _, w in rows if w.assignee_person_id
            ]
            await show_current_owners(self.db, assignments_info)
            people = {i["assignee_person_id"]: i.get("assignee_name") for i in assignments_info}
            linked_accounts = {
                i["assignee_person_id"]: UUID(i["assignee_user_id"])
                for i in assignments_info if i.get("assignee_user_id")
            }
            if self.coverage.get("scope") == "current_work_only":
                assignments = []
                for task, work in rows:
                    name = people.get(work.assignee_person_id) or names.get(
                        work.assignee_user_id
                    )
                    state = PUBLIC_STATES[task.status]
                    # Count legacy account assignments with the same linked person.
                    owner = work.assignee_user_id or linked_accounts.get(
                        work.assignee_person_id, work.assignee_person_id
                    )
                    assignments.append((owner, name, task.work_number, state))
                    self.add(
                        "work",
                        task.id,
                        None,
                        task.title,
                        f"{self.base}/work?item={task.id}",
                        type=work.kind,
                        work_number=task.work_number,
                        current_state=state,
                        assignee=name,
                        planned_start=work.planned_start,
                        planned_end=work.planned_end,
                    )
                # A subset of rows cannot establish project-wide rankings.
                if numbers is None and "current work" not in self.coverage["limited"]:
                    self.coverage["workload"] = workload_summary(assignments)
                return
            dep_ids = {UUID(i) for _, w in rows for i in w.dependency_ids}
            dep_rows = (
                (await self.db.execute(base.where(ResearchTask.id.in_(dep_ids)))).all()
                if dep_ids
                else []
            )
            dependencies = {
                str(t.id): {"title": t.title, "state": PUBLIC_STATES[t.status]}
                for t, _ in dep_rows
            }
            self.related_work.update(t.id for t, _ in dep_rows)
            for task, work in rows:
                self.add(
                    "work",
                    task.id,
                    None,
                    task.title,
                    f"{self.base}/work?item={task.id}",
                    work_number=task.work_number,
                    type=work.kind,
                    id=str(task.id),
                    goal=task.goal[:600],
                    current_state=PUBLIC_STATES[task.status],
                    revised=self.stamp(task.updated_at),
                    blocker=work.blocker[:700] if task.status == "paused" else "",
                    next_step=work.next_step[:700],
                    assignee=people.get(work.assignee_person_id)
                    or names.get(work.assignee_user_id),
                    dependencies=[
                        dependencies[i]
                        for i in work.dependency_ids
                        if i in dependencies
                    ],
                    planned_start=work.planned_start,
                    planned_end=work.planned_end,
                )
        payload = ResearchEvent.payload
        occurred = func.coalesce(
            cast(payload["occurred_at"].as_string(), DateTime(timezone=True)),
            ResearchEvent.created_at,
        )
        events = (
            base.join(ResearchEvent, ResearchEvent.task_id == ResearchTask.id)
            .add_columns(ResearchEvent)
            .where(
                ResearchEvent.kind.in_(
                    [
                        "work.created",
                        "work.updated",
                        "work.progress",
                        "work.comment",
                        "work.decision",
                        "work.test",
                        "work.acceptance",
                    ]
                )
            )
        )
        events = in_window(events, occurred, start, end)
        if plan.as_known_then:
            events = events.where(ResearchEvent.created_at < end)
        title_column = (
            payload["snapshot"]["title"].as_string()
            if plan.as_known_then
            else ResearchTask.title
        )
        events = match_terms(
            events,
            plan.terms,
            title_column,
            payload["snapshot"]["title"].as_string(),
            payload["body"].as_string(),
            payload["snapshot"]["blocker"].as_string(),
            payload["reason"].as_string(),
        )
        for task, _, event in await self.rows(
            events.order_by(occurred.desc(), ResearchEvent.id), "work history"
        ):
            data = event.payload
            snap = data.get("snapshot") or {}
            title = snap.get("title") or (
                "Work activity" if plan.as_known_then else task.title
            )
            self.add(
                "work",
                task.id,
                None,
                title,
                f"{self.base}/work?item={task.id}",
                type=event.kind,
                task_id=str(task.id),
                recorded=self.stamp(event.created_at),
                occurred=data.get("occurred_at"),
                state_at_event=snap.get("state"),
                blocker=snap.get("blocker", "")[:700],
                next_step=snap.get("next_step", "")[:700],
                detail=(data.get("body") or data.get("reason") or "")[:900],
                outcome=data.get("outcome"),
                rationale=(data.get("rationale") or "")[:600],
            )

    async def records(self, terms, start, end, historical):
        from app.routers.records import build_record_search_document

        protocols = await self.db.scalars(
            select(Protocol.id).where(
                Protocol.project_id == self.project.id, Protocol.deleted_at.is_(None)
            )
        )
        all_records, own_only = [], []
        for identity in protocols:
            try:
                _, _, own = await analysis_scope(self.db, identity, self.user)
            except HTTPException as exc:
                if access_denied(exc):
                    continue
                raise
            (own_only if own else all_records).append(identity)
        submitted = activity_instant(Record)
        searchable = build_record_search_document()
        query = (
            select(Record, Protocol, submitted, searchable)
            .join(Protocol, Protocol.id == Record.protocol_id)
            .where(
                Record.deleted_at.is_(None),
                or_(
                    Record.protocol_id.in_(all_records),
                    and_(
                        Record.protocol_id.in_(own_only), Record.user_id == self.user.id
                    ),
                ),
            )
        )
        # A dated test may explicitly cite a Record submitted later. Resolve its
        # exact revision and keep test occurrence separate from Record submission.
        evidence = (
            func.json_array_elements(ResearchEvent.payload["evidence"])
            .table_valued("value")
            .lateral()
        )
        link = cast(evidence.c.value, JSONB)
        actual = cast(
            ResearchEvent.payload["occurred_at"].as_string(), DateTime(timezone=True)
        )
        tests = (
            select(actual.label("tested"), ResearchTask.id.label("task_id"))
            .select_from(ResearchTask)
            .join(ResearchEvent, ResearchEvent.task_id == ResearchTask.id)
            .join(evidence, true())
            .where(
                ResearchTask.project_id == self.project.id,
                ResearchTask.archived_at.is_(None),
                ResearchEvent.kind == "work.test",
                link["kind"].astext == "record",
                link["id"].astext == cast(Record.id, String),
                link["version"].astext == cast(Record.version, String),
            )
        )
        if historical:
            tests = tests.where(ResearchEvent.created_at < end)
            query = query.where(submitted < end)
        tests = (
            in_window(tests, actual, start, end)
            .order_by(actual.desc(), ResearchEvent.id)
            .limit(1)
            .correlate(Record)
            .lateral()
        )
        query = query.outerjoin(tests, true()).add_columns(
            tests.c.tested, tests.c.task_id
        )
        submitted_bounds = [submitted >= start] if start else []
        if end:
            submitted_bounds.append(submitted < end)
        if submitted_bounds:
            query = query.where(
                or_(and_(*submitted_bounds), tests.c.tested.is_not(None))
            )
        query = match_terms(query, terms, Protocol.name, searchable)
        # ACL on attached files must precede the result limit and any count.
        query = query.order_by(submitted.desc(), Record.version.desc(), Record.id)
        seen = set()
        stream = await self.db.stream(query.execution_options(yield_per=32))
        try:
            async for record, protocol, stamp, content, tested, task_id in stream:
                if record.id in seen:
                    continue
                try:
                    await authorize_record_files(self.db, record.data, self.user)
                except HTTPException as exc:
                    if access_denied(exc):
                        continue
                    raise
                if len(seen) == LIMIT:
                    self.coverage["limited"].append("records")
                    break
                seen.add(record.id)
                if task_id:
                    self.related_work.add(task_id)
                title = f"{protocol.name} · #{record.number} · v{record.version}"
                text = content or ""
                positions = [text.casefold().find(t.casefold()) for t in terms]
                offset = max(0, min((i for i in positions if i >= 0), default=0) - 150)
                self.add(
                    "record",
                    record.id,
                    record.version,
                    title,
                    f"{self.base}/protocols/{protocol.uid}/v{record.protocol_version}/record/{record.id}/v{record.version}",
                    type="Record",
                    submitted=self.stamp(stamp),
                    linked_test_occurred=self.stamp(tested),
                    protocol_version=record.protocol_version,
                    excerpt=text[offset : offset + 1000],
                )
        finally:
            await stream.close()
