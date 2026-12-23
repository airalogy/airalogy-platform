"""Optional, owner-approved work preview. Only positional references cross the wire."""
from datetime import date
from secrets import token_hex
from typing import Literal
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, NaiveDatetime

from structure import Index, Kind, Priority, Structure


class Row(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class Plan(Row):
    plan_week: date | None = None
    long_term: bool = False
    planned_end: date | None = None


class WorkFields(Plan):
    title: str = Field(max_length=255)
    goal: str
    revision: Index
    completed_at: AwareDatetime | None = None
    deadline_note: str = ""
    blocker: str = ""
    next_step: str = ""
    collaborators: list[Index] = Field(default_factory=list)
    person: Index | None = None
    other_people: list[Index] = Field(default_factory=list)
    dependencies: list[Index] = Field(default_factory=list)
    follow_up: Index | None = None


class Item(WorkFields):
    number: Index
    creator: Index | None
    owner: Index | None
    criteria: list[str]


class Revision(WorkFields):
    # Earlier work snapshots had no deadline note. Keep that absence rather
    # than backfilling a later version's note on the history timeline.
    deadline_note: str | None = None
    state: Literal["pending", "in_progress", "blocked", "in_review", "done", "cancelled", "on_hold"]
    acceptance: str = ""
    priority: Priority
    kind: Kind
    assignee: Index | None
    planned_start: date | None = None
    updated_at: AwareDatetime | None = None


class Event(Row):
    item: Index
    actor: Index | None
    kind: Literal["created", "updated", "comment", "progress", "decision", "test", "acceptance"]
    at: AwareDatetime
    snapshot: Revision | None = None
    previous_plan: Plan | None = None
    state_changed: bool | None = None
    schedule_changed: bool | None = None
    reason: str | None = None
    body: str | None = None
    occurred_at: AwareDatetime | None = None
    outcome: str | None = None
    rationale: str | None = None
    scope: str | None = None
    source_revision: Index | None = None
    supersedes: Index | None = None


class PrivateSnapshot(Row):
    version: Literal[2]
    structure: Structure
    organization: tuple[str, Literal["company", "university", "laboratory", "institution", "other"], str]
    names: list[tuple[str, str | None]]
    unit_names: list[str]
    project_info: list[tuple[str, str, NaiveDatetime, NaiveDatetime, int]]
    people: list[tuple[Index, str, str, Index | None]]
    content: list[Item]
    events: list[Event]

    def check(self):
        s = self.structure
        s.check()
        if any(len(a) != len(b) for a, b in (
            (self.names, s.members), (self.unit_names, s.units),
            (self.project_info, s.projects), (self.content, s.items),
        )):
            raise ValueError("incomplete projection")

        def member(i):
            if i and i > len(s.members):
                raise ValueError("unknown member")

        def fields(i, row):
            project = s.items[i - 1][0]
            for index in row.collaborators:
                member(index)
            for index in [row.person, *row.other_people]:
                if index and (index > len(self.people) or self.people[index - 1][0] != project):
                    raise ValueError("invalid participant")
            for index in [row.follow_up, *row.dependencies]:
                if index and (index > len(s.items) or s.items[index - 1][0] != project):
                    raise ValueError("invalid related item")

        for project, _, _, account in self.people:
            if project > len(s.projects):
                raise ValueError("unknown project")
            member(account)
        numbers = set()
        for i, row in enumerate(self.content, 1):
            member(row.owner)
            member(row.creator)
            fields(i, row)
            key = (s.items[i - 1][0], row.number)
            if key in numbers:
                raise ValueError("duplicate number")
            numbers.add(key)
        for i, event in enumerate(self.events, 1):
            if event.item > len(s.items):
                raise ValueError("unknown item")
            member(event.actor)
            if event.snapshot:
                member(event.snapshot.assignee)
                fields(event.item, event.snapshot)
            if event.supersedes and (
                event.supersedes >= i or self.events[event.supersedes - 1].item != event.item
            ):
                raise ValueError("invalid decision reference")


async def add_work(db, data, projects, users, owner, details):
    """Rebuild history with new local IDs. Never insert source payloads as-is."""
    from app.models.project_person import ProjectPerson
    from app.models.research import ResearchEvent
    from app.services.project_work import work_snapshot

    people = {}
    for i, (project, name, org, account) in enumerate(data.people, 1):
        person = ProjectPerson(id=uuid4(), name=name, organization=org,
                               project_id=projects[project].id, user_id=users.get(account),
                               create_digest=token_hex(32), created_by_user_id=owner.id)
        people[i] = person.id
        db.add(person)
    await db.flush()

    def links(row):
        return dict(
            collaborator_ids=[str(users[x]) for x in row.collaborators],
            assignee_person_id=people.get(row.person),
            collaborator_person_ids=[str(people[x]) for x in row.other_people],
            people_snapshot=[
                dict(id=str(people[x]), name=data.people[x-1][1], organization=data.people[x-1][2])
                for x in [row.person, *row.other_people] if x
            ],
            dependency_ids=[str(details[x-1][0].id) for x in row.dependencies],
            next_work_id=details[row.follow_up-1][0].id if row.follow_up else None,
        )

    for row, (_, detail) in zip(data.content, details, strict=True):
        for key, value in links(row).items():
            setattr(detail, key, value)

    await db.flush()
    ids = [uuid4() for _ in data.events]
    for event_id, event in zip(ids, data.events, strict=True):
        task, detail = details[event.item - 1]
        payload = event.model_dump(mode="json", exclude_none=True, exclude={
            "item", "actor", "kind", "at", "snapshot", "supersedes",
        })
        if event.supersedes:
            payload["supersedes"] = str(ids[event.supersedes - 1])
        if row := event.snapshot:
            snapshot = work_snapshot(task, detail)
            snapshot.update(row.model_dump(mode="json", exclude={
                "assignee", "collaborators", "person", "other_people", "dependencies", "follow_up",
            }))
            refs = links(row)
            for key in ("assignee_person_id", "next_work_id"):
                if refs[key]:
                    refs[key] = str(refs[key])
            snapshot.update(refs)
            snapshot["assignee_user_id"] = str(users[row.assignee]) if row.assignee else None
            if not row.updated_at:
                snapshot["updated_at"] = event.at.isoformat()
            payload["snapshot"] = snapshot
        db.add(ResearchEvent(id=event_id, task_id=task.id, kind=f"work.{event.kind}",
                             created_at=event.at, actor_user_id=users.get(event.actor), payload=payload))
