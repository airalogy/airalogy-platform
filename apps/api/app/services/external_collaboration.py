"""Daily coordination within one explicit project grant; no membership changes."""

import re
from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import Field

from app.services.external_research_contracts import Strict
from app.services.meetings import MeetingContent
from app.services.project_people import PersonContent
from app.services.project_work_contracts import WorkActivity, WorkContent, WorkStateChange, WorkUpdate


class Empty(Strict):
    pass


class Browse(Strict):
    q: str = Field(default="", max_length=200)
    page: int = Field(default=1, ge=1, le=100000)


class MeetingSearch(Browse):
    status: Literal["held", "planned", "cancelled"] | None = None
    date_from: date | None = None
    date_to: date | None = None
    time_zone: str = Field(default="UTC", max_length=64)
    participant_id: UUID | None = None
    person_id: UUID | None = None


class WorkSearch(Browse):
    person_id: UUID | None = None
    assignee_id: UUID | None = None
    mine: bool = False
    active_only: bool = False


class TranscriptSearch(Strict):
    q: str = Field(min_length=1, max_length=200, pattern=r"\S")
    meeting_id: UUID | None = None
    date_from: date | None = None
    date_to: date | None = None
    time_zone: str = Field(default="UTC", max_length=64)
    offset: int = Field(default=0, ge=0, le=1000000)


def excerpt(text, keyword):
    match = re.search(re.escape(keyword), text, re.IGNORECASE)
    if not match:
        return None
    start, end = max(0, match.start() - 90), match.end() + 110
    return ("…" if start else "") + text[start:end] + ("…" if end < len(text) else "")


async def transcript_matches(db, access, args, base):
    from sqlalchemy import JSON, column, func, or_, select, true

    from app.models.meeting import Meeting
    from app.models.meeting_workspace import MeetingSpace, MeetingTranscript
    from app.models.research_log import ResearchLogEntry as Entry
    from app.services.document_browse import date_bounds
    from app.services.external_access import scope
    from app.services.meetings import attending_account, meeting_day, meeting_read_condition

    scope(access, "transcripts:search")
    start, end = date_bounds(args.date_from, args.date_to, args.time_zone)
    cue = func.json_array_elements(MeetingTranscript.cues).table_valued(
        column("value", JSON), with_ordinality="ordinality"
    ).lateral()
    text = cue.c.value["text"].as_string()
    query = (
        select(Entry.id, Entry.title, Entry.occurred_at, MeetingTranscript.revision,
               cue.c.ordinality, cue.c.value)
        .select_from(Entry)
        .join(Meeting, Meeting.document_id == Entry.id)
        .join(MeetingSpace, (MeetingSpace.id == Entry.id) & (MeetingSpace.project_meeting_id == Entry.id))
        .join(MeetingTranscript, MeetingTranscript.meeting_id == Entry.id)
        .join(cue, true())
        .where(
            Entry.project_id == access.project.id, Entry.archived_at.is_(None),
            meeting_read_condition(access.user.id), Meeting.status == "held",
            or_(Entry.created_by_user_id == access.user.id, attending_account(Entry.id, access.user.id)),
            text.icontains(args.q, autoescape=True),
        )
    )
    if args.meeting_id:
        query = query.where(Entry.id == args.meeting_id)
    if start:
        query = query.where(meeting_day(args.time_zone) >= args.date_from)
    if end:
        query = query.where(meeting_day(args.time_zone) <= args.date_to)
    rows = (await db.execute(query.order_by(
        Entry.occurred_at.desc(), Entry.id.desc(), cue.c.ordinality
    ).offset(args.offset).limit(21))).all()
    return {
        "items": [
            {"meeting_id": identity, "title": title, "occurred_at": when,
             "revision": revision, "segment": position, "speaker": segment.get("speaker"),
             "start_ms": segment.get("start"), "end_ms": segment.get("end"),
             "excerpt": excerpt(segment["text"], args.q),
             "url": f"{base}/meetings?meeting={identity}"}
            for identity, title, when, revision, position, segment in rows[:20]
        ],
        "next_offset": args.offset + 20 if len(rows) > 20 else None,
    }


class Identity(Strict):
    id: UUID


class PersonDraft(PersonContent):
    id: UUID


class WorkDraft(WorkContent):
    id: UUID


class WorkEdit(WorkUpdate):
    id: UUID


class WorkHistory(Identity):
    page: int = Field(default=1, ge=1, le=100000)


class DocumentReference(Strict):
    kind: Literal["document"]
    id: UUID
    version: str = Field(pattern=r"^[1-9][0-9]{0,8}$")


class WorkNote(Identity):
    request_id: UUID
    expected_revision: int = Field(ge=1)
    kind: Literal["comment", "progress"]
    body: str = Field(min_length=1, max_length=20000, pattern=r"\S")
    reply_to: UUID | None = None
    evidence: list[DocumentReference] = Field(default_factory=list, max_length=50)


class WorkReviewState(Identity):
    request_id: UUID
    expected_revision: int = Field(ge=1)
    state: Literal["in_review", "done"]
    change_reason: str = Field(min_length=1, max_length=4000, pattern=r"\S")


class MeetingComments(Strict):
    meeting_id: UUID
    page: int = Field(default=1, ge=1, le=100000)


class MeetingComment(Strict):
    meeting_id: UUID
    id: UUID
    kind: Literal["comment", "review"] = "comment"
    body: str = Field(min_length=1, max_length=10000, pattern=r"\S")
    reply_to: UUID | None = None


class MeetingInput(Identity):
    content: MeetingContent


class MeetingDraft(MeetingInput):
    previous_id: UUID | None = None


class MeetingEdit(MeetingInput):
    expected_revision: int = Field(ge=1)


class Actions(Strict):
    meeting_id: UUID
    request_id: UUID
    expected_revision: int = Field(ge=1)
    actions: list[WorkDraft] = Field(default_factory=list, max_length=50)
    existing_work_ids: list[UUID] = Field(default_factory=list, max_length=50)


class MeetingAndActions(MeetingDraft):
    request_id: UUID
    actions: list[WorkDraft] = Field(default_factory=list, max_length=50)
    existing_work_ids: list[UUID] = Field(default_factory=list, max_length=50)


COLLABORATION_TOOLS = {
    "create_project_person": (
        "Create a reusable project name with a stable UUID; account association must use project administration.",
        PersonDraft,
        False,
    ),
    "list_projects": (
        "Read the single project explicitly authorized by this connection; never organization-wide discovery.",
        Empty,
        True,
    ),
    "list_project_people": (
        "List project people and eligible members. Reuse person IDs, or use user IDs for members without a person yet. Never infer identity from a name or grant access.",
        Empty,
        True,
    ),
    "list_meetings": (
        "Search visible project meetings by title or minutes. Newest first, 20 per page. "
        "Use status=held for recent meetings, inclusive local dates and IANA time_zone. "
        "Read get_meeting for minutes and linked work.",
        MeetingSearch,
        True,
    ),
    "search_meeting_transcripts": (
        "Find quoted speech in accessible held project meeting transcripts by literal keyword. "
        "Returns matching segments and original timestamps when available, not minutes or audio.",
        TranscriptSearch,
        True,
    ),
    "get_meeting": (
        "Read saved meeting content, revision and current linked work.",
        Identity,
        True,
    ),
    "list_meeting_comments": (
        "Read meeting discussion and retrospectives, oldest first, 50 per page. Excludes private notes.",
        MeetingComments,
        True,
    ),
    "add_meeting_comment": (
        "Post to meeting readers with a stable comment id. Use kind=review for a held meeting retrospective, "
        "or kind=comment with reply_to from list_meeting_comments to reply. Never share private notes.",
        MeetingComment,
        False,
    ),
    "create_meeting": (
        "Create a meeting with a stable UUID. Set previous_id to a held meeting for its planned follow-up. "
        "Do not invent dates or participants.",
        MeetingDraft,
        False,
    ),
    "update_meeting": (
        "Read get_meeting first. Update the same id with expected_revision and full content. "
        "Only when the organizer confirms it took place, set status=held and occurred_at to the actual start. "
        "Keep scheduled_at, booking, participants and existing minutes unless explicitly changed. "
        "Omit agenda to preserve it. Never infer attendance. Audience/access changes must use the platform.",
        MeetingEdit,
        False,
    ),
    "create_meeting_with_actions": (
        "For a planned follow-up, pass previous_id and carry forward existing_work_ids without copying tasks. "
        "Atomically save minutes and explicit action rows. Reuse UUIDs on retries. dependency_ids can reference other rows in any order or existing work in this project. Never copy private minutes into project-visible tasks.",
        MeetingAndActions,
        False,
    ),
    "save_meeting_actions": (
        "Atomically create/link action rows with stable IDs and source revision. dependency_ids may reference the same batch in any order. Tasks are project-visible.",
        Actions,
        False,
    ),
    "list_project_work": (
        "Search project work by title or number, newest updates first. Use active_only "
        "for unfinished items and mine for assignments to this account. 40 per page.",
        WorkSearch,
        True,
    ),
    "get_project_work": ("Read current task content and revision.", Identity, True),
    "list_project_work_activity": (
        "Read visible work history and discussion, newest first, 30 events per page.",
        WorkHistory,
        True,
    ),
    "add_project_work_note": (
        "Append a project-visible comment or progress note the user asked to share. "
        "Never copy a private chat. Use the current revision and a stable request ID. "
        "To reply, set kind=comment and reply_to to a comment or progress event id from list_project_work_activity. "
        "With documents:read, attach evidence as a list of same-project document references "
        "with exact version strings. Does not change assignment, status or acceptance.",
        WorkNote,
        False,
    ),
    "set_project_work_review_state": (
        "Only when the user explicitly directs a status change, mark an item in_review or done. "
        "Review requests alone are read-only. Does not provide formal approval. "
        "Requires a reason, current revision and stable request ID. Never invent criteria.",
        WorkReviewState,
        False,
    ),
    "create_project_work": (
        "Create a work item idempotently using a stable UUID, without a Protocol or AI run.",
        WorkDraft,
        False,
    ),
    "update_project_work": (
        "Update work with an exact revision, request ID and change reason.",
        WorkEdit,
        False,
    ),
}


async def tool_call(db, access, name, args):
    from app.config import config
    from app.models.lab import Lab
    from app.routers import meetings, project_work
    from app.services.browser_paths import project_browser_path
    from app.services.external_access import fail, scope
    from app.services.project_people import list_people
    from app.services.project_work import project_context, work_context

    readonly = COLLABORATION_TOOLS[name][2]
    scope(access, "collaboration:read" if readonly else "collaboration:write")
    project = await project_context(
        db, access.user, access.project.id, write=not readonly
    )
    lab = await db.get(Lab, project.lab_id)
    base = config.SITE_URL.rstrip("/") + project_browser_path(lab.uid, project.uid)
    if name == "list_projects":
        return {
            "items": [
                {
                    "id": str(project.id),
                    "uid": project.uid,
                    "name": project.name,
                    "url": base + "/overview",
                }
            ],
            "scope": "authorized_project_only",
        }
    if name == "create_project_person":
        if args.user_id:
            fail("associate_account_in_platform", 403)
        from app.services.project_people import PersonCreate, create_person

        result = await create_person(
            db, access.user, PersonCreate(project_id=project.id, **args.model_dump())
        )
        return {**result, "saved": True, "url": base + "/work"}
    if name == "list_project_people":
        result = await list_people(db, access.user, project.id)
        members = await meetings.meeting_members(access.user, db, project.id)
        linked = {p["user_id"]: p["id"] for p in result["people"] if p["user_id"]}
        result["members"] = [
            {"user_id": m["id"], "person_id": linked.get(m["id"]),
             "display_name": m["display_name"], "username": m["username"],
             "can_assign": m["can_write"]}
            for m in members["members"]
        ]
        # Account administration is never delegated to an agent.
        result["can_manage_accounts"] = False
        return result
    if name == "search_meeting_transcripts":
        return await transcript_matches(db, access, args, base)
    if name == "list_meetings":
        result = await meetings.list_meetings(
            access.user,
            db,
            project.id,
            q=args.q,
            participant_id=args.participant_id,
            person_id=args.person_id,
            status=args.status,
            date_from=args.date_from,
            date_to=args.date_to,
            time_zone=args.time_zone,
            page=args.page,
            page_size=20,
        )
        if args.q and result["items"]:
            from sqlalchemy import select

            from app.models.research_log import ResearchLogEntry as Entry
            from app.services.meetings import meeting_read_condition

            bodies = dict((await db.execute(select(Entry.id, Entry.body).where(
                Entry.id.in_([item["id"] for item in result["items"]]),
                Entry.project_id == project.id, Entry.archived_at.is_(None),
                meeting_read_condition(access.user.id),
            ))).all())
            for item in result["items"]:
                item["minutes_excerpt"] = excerpt(bodies.get(item["id"], ""), args.q)
    elif name == "list_project_work":
        result = await project_work.list_work(
            access.user,
            db,
            project_id=project.id,
            state=None,
            mine=args.mine,
            person_id=args.person_id,
            assignee_id=args.assignee_id,
            active_only=args.active_only,
            q=args.q,
            page=args.page,
            page_size=40,
        )
    else:
        identity = args.meeting_id if isinstance(args, (Actions, MeetingComments, MeetingComment)) else args.id
        if name in {"get_meeting", "update_meeting", "save_meeting_actions", "list_meeting_comments", "add_meeting_comment"}:
            _, _, target = await meetings.context(db, access.user, identity)
            if target.id != project.id:
                fail("object_outside_authorized_project", 404)
        if name in {
            "get_project_work", "update_project_work",
            "list_project_work_activity", "add_project_work_note",
            "set_project_work_review_state",
        }:
            _, _, target = await work_context(db, access.user, identity)
            if target.id != project.id:
                fail("object_outside_authorized_project", 404)
        if name == "get_meeting":
            result = await meetings.get_meeting(identity, access.user, db)
        elif name == "list_meeting_comments":
            page = await meetings.list_comments_impl(identity, access.user, db, args.page)
            # Keep comment IDs distinct from the parent URL and paginate only public discussion.
            result = {"id": identity, "comments": page["items"], "total": page["total"]}
        elif name == "add_meeting_comment":
            comment = meetings.Comment(**args.model_dump(exclude={"meeting_id"}))
            receipt = await meetings.add_comment_impl(identity, comment, access.user, db)
            result = {"id": identity, "comment_id": receipt["id"], "kind": args.kind, "reply_to": args.reply_to}
        elif name == "get_project_work":
            result = await project_work.get_work(identity, access.user, db)
        elif name == "list_project_work_activity":
            history = await project_work.activity(identity, access.user, db, page=args.page)
            result = {"id": str(identity), **history}
        elif name == "add_project_work_note":
            if args.evidence:
                scope(access, "documents:read")
            note = WorkActivity(**args.model_dump(mode="json", exclude={"id"}))
            receipt = await project_work.add_activity_impl(identity, note, access.user, db, external_grant=access.grant)
            result = {
                "id": str(identity),
                "event_id": receipt["id"],
                "reply_to": args.reply_to,
                "revision": receipt["revision"],
                "replayed": receipt["replayed"],
            }
        elif name == "set_project_work_review_state":
            change = WorkStateChange(**args.model_dump(exclude={"id"}))
            result = await project_work.move_work_impl(identity, change, access.user, db, external_grant=access.grant)
        elif name == "create_meeting":
            result = await meetings.create_meeting_impl(
                meetings.Create(
                    id=args.id, project_id=project.id, previous_id=args.previous_id,
                    **args.content.model_dump(),
                ),
                access.user,
                db,
            )
        elif name == "update_meeting":
            current = await meetings.get_meeting(identity, access.user, db)
            # Daily content scopes do not delegate access management.
            incoming = args.content.model_dump(mode="json")
            from fastapi.encoders import jsonable_encoder

            current = jsonable_encoder(current)
            if (
                incoming["visibility"] != current["visibility"]
                or incoming["access"] != current["access"]
            ):
                fail("manage_meeting_access_in_platform", 403)
            result = await meetings.update_meeting_impl(
                identity,
                meetings.Update(
                    expected_revision=args.expected_revision,
                    **args.content.model_dump(),
                ),
                access.user,
                db,
            )
        elif name == "create_meeting_with_actions":
            data = meetings.MeetingWithActions(
                meeting=meetings.Create(
                    id=args.id, project_id=project.id, previous_id=args.previous_id,
                    **args.content.model_dump(),
                ),
                actions=meetings.ActionBatch(
                    request_id=args.request_id,
                    expected_revision=1,
                    actions=[a.model_dump() for a in args.actions],
                    existing_work_ids=args.existing_work_ids,
                ),
            )
            result = await meetings.create_with_actions_impl(data, access.user, db)
        elif name == "save_meeting_actions":
            result = await meetings.action_batch_impl(
                identity,
                meetings.ActionBatch(**args.model_dump(exclude={"meeting_id"})),
                access.user,
                db,
            )
        elif name == "create_project_work":
            result = await project_work.create_work_impl(
                project_work.WorkCreate(project_id=project.id, **args.model_dump()),
                access.user,
                db, external_grant=access.grant,
            )
        elif name == "update_project_work":
            result = await project_work.update_work_impl(
                identity, WorkUpdate(**args.model_dump(exclude={"id"})), access.user, db, external_grant=access.grant
            )
        else:
            raise HTTPException(404, "Unknown collaboration tool")
    meeting_tool = "meeting" in name

    def attach(item):
        return {
            **item,
            "url": base
            + (
                f"/meetings?meeting={item['id']}"
                if meeting_tool
                else f"/work?item={item['id']}"
            ),
        }

    if "items" in result:
        return {**result, "items": [attach(item) for item in result["items"]]}
    return {**attach(result), "saved": not readonly, "project_id": str(project.id)}
