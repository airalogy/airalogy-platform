# Project meetings and research activity

A meeting is a project-owned specialization of one ResearchDocument/ResearchLogEntry. The existing entry remains the sole owner of title, AIMD body, actual occurrence time and revision. One meeting is one activity; edits and participant changes do not add activity counts. Planned/cancelled meetings are excluded from occurred activity. Scheduling is optional; recording a completed meeting is the default.

Meeting participants are historical attendance facts, not access grants. Account references retain display-name snapshots; external people may be recorded without accounts. Audience is either authorized project readers or selected authorized project members. The author manages audience; explicit editors can revise, commenters can comment, and project permissions are always rechecked. No project membership or external invitations are created implicitly. Restricted meeting access applies to document reads, history, browsing/counts, source selection and work evidence. Existing project files keep their own audience; a meeting reference never changes file permissions.

Meeting work links reference existing ProjectWork/ResearchTask identities, with origin/review semantics and the exact meeting revision. Creating an action and linking it is one transaction with a persistent retry key. Work titles and states are read live; historical meeting text and work evidence remain versioned. A restricted meeting can originate a project-visible work item only through an explicit UI action explaining that audience; the meeting body is never copied into the task.

The activity summary and timeline use the same authorized event query, category, actor and local-calendar date boundaries. Counts cover the complete result, independent of pagination. Record/Protocol/Knowledge permissions are enforced before counting. Meeting documents are not double counted. Material revisions remain in their own source history; autosave is not an extra research event.

First delivery includes project meeting list/detail, recording/optional preparation, account/external participants, audience, minutes, comments, task create/link and project overview activity plus full timeline. Recurring scheduling, notifications, external sharing, real-time collaborative text and transcription are future work.

Migration 0087 adds meeting metadata/participant/access/comment/work-link tables without changing existing research content. A populated downgrade is forbidden. Deployment must rehearse 0086 -> 0087 on an independently restored source database. Old application revisions do not enforce meeting ACL: rollback to a pre-meeting application is allowed only before any meeting exists; after writes, use a verified meeting-aware recovery build or forward fix, never restore over new writes automatically.

## Project people and atomic action batches

`ProjectPerson` is a reusable, project-scoped contact with an optional account association. It does not create a User, LabUser, ProjectUser or meeting audience entry. Writers may record names; only project administrators may associate or reassociate an account. The account must already have project access. Names are not unique identifiers and are never merged automatically. Association changes record actor, time, prior/new account and revision. One account can be associated with at most one contact within a project. Historical participant names and work revision snapshots are retained.

Work retains existing account assignments and additionally supports a responsible contact and contact collaborators. `mine` includes direct account assignments and contacts currently associated with that account, then applies current project permissions. Revoking access hides those tasks again without rewriting history. A timing note preserves relative requirements without inventing a calendar date.

`POST /meetings/with-actions` creates minutes and up to 50 action rows in one transaction. `POST /meetings/{id}/actions/batch` creates and/or links existing work at an exact saved revision. A stable batch UUID, actor and content digest make repeated calls idempotent; changed reuse conflicts. Any invalid row rolls back the entire batch. Each action remains one canonical ResearchTask and links the source meeting revision. An explicit action title/goal is project-visible; the service never copies private meeting text into task content.

Migration `0088_project_people` is additive and does not infer contacts from old free-text minutes or rewrite existing tasks. It also stores participant order. A downgrade refuses to discard populated people, batch receipts, participant order or timing notes. Deploy only after rehearsing the actual 0087-to-0088 transition and confirming a recoverable backup. After using the new fields, recovery requires a build that understands them; switching images is not a database rollback.

## Organization meetings and private sources

Organization meetings have their own identity and ACL. They can reference zero or more projects. The legacy document/log/search endpoints continue to cover project meetings only. Organization meetings are merged into the permission-filtered personal agenda before pagination. The organizer's revision-checked edits produce minutes editions. An explicit share points to one edition and conveys no participant roster, project information, recording or transcript. Current organization membership is checked on every read.

A project meeting can attach a private source record under its existing identity. Access requires both current project/meeting read access and a non-absent attendee account or the organizer. The source retains the original caption bytes alongside the editable segments. Optional speaker account IDs and display-name snapshots have no role in authorization. Original transcripts and audio are streamed or downloaded through authorized routes. The import uses webvtt-py for timed text. Untimed imports keep null timestamps.

A personal or selected-audience action lives outside the project work list. Only named recipients, the creator and the assignee can read it while their organization membership or linked guest grant is active. An explicit project-wide action uses the canonical ProjectWork identity. A source link is resolved against the current viewer's meeting access separately from task access. Migration 0102 is additive and refuses to discard populated meeting spaces on downgrade.

## Design issue · follow an action from the minutes to closure

A weekly review needs a visible owner, a next step and a durable result for each action. Keep project actions on ProjectWork so meetings, the workbench and My Work share one revision and one activity stream. The meeting shows progress and filters by owner and planning period. Open a lightweight activity panel in place for feedback, schedule changes, resolution or reopening. Retain the full editor for assignment, evidence and dependencies. Review unfinished items at a later meeting by linking their existing identities.

A target week is an absolute local Monday, separate from the optional due date. A long-term flag and a target week are mutually exclusive. With neither, use the due date for grouping, otherwise show unscheduled. Do not interpret old free-text timing notes or invent deadlines. Moving a plan records a reason and leaves execution status unchanged. Closed and cancelled items stay accessible in meeting history, outside the active inbox.

Private and selected-reader follow-ups keep the original access boundary. Only the owner and assignee can update them. Their history is stored separately and is never mirrored to project events. Recheck current access and expected revision on every change. No account is created or invited by assigning a name.

## Meeting continuity

Migration `0123_meeting_continuity` adds a predecessor on project meetings, sparse agenda revisions, comment kinds and reply targets, and a project document pin flag. Existing comments remain shared comments. Downgrade is blocked once these fields contain user data. Back up the database and rehearse the migration on a restored copy first. Never run a pre-migration reader against populated personal notes because it does not apply the author filter.

The project lock serializes creation of follow-ups. The organizer starts a planned successor to a held meeting in that project. A cancelled successor can be replaced. Both navigation directions apply the viewer's current meeting access. The original task identity and its current progress remain in project work.

A meeting revision reads the last agenda at or before that revision. Older clients that omit the agenda preserve it. Resolve each material at read time using project evidence checks, including historical reads. Project references store only source identity and revision. The optional AIMD body replaces topic forms. Historical goals, topics and index-based references remain readable. Explicit text edits flatten the old outline while preserving its referenced materials and earlier revisions. Pins are shortcuts to the current document and do not create document revisions.

Discussion reads and counts filter private entries by author. Replies must target a shared entry in the same meeting. Aira preparation requires edit access, validates structured output, and rechecks access and source consistency before returning a draft. It reads up to 16,000 characters of minutes, at most 50 linked project items and their three latest progress, acceptance, test or decision updates. The request excludes discussion, personal notes and raw media.

## Meeting-owned files

Migration `0124_meeting_assets` adds logical meeting files backed by the existing deduplicated research blobs. The project file and document libraries query the same rows. No project-wide file grant or document entry is created. Each logical attachment counts against its uploader’s quota. A downgrade refuses to discard a populated table.

Require current project and meeting access on listing, download and search. Apply the same audience predicate before pagination and counts. A material can be visible to current invited or attending accounts, all meeting readers or named accounts. The meeting author and uploader retain access within the current meeting audience. Unlinking hides the attachment on the meeting without deleting or widening access to the original. Archived meetings are excluded. Original file names and bytes are excluded from agenda suggestions, meeting exports and public minutes.

Upload after meeting creation, using the saved revision to guard audience changes and a stable request UUID per file for retries. Preserve failed items in the current browser tab. Downloads verify integrity and use attachment disposition. Existing resource references continue to use their own live permissions and version checks.

## Attendance and restricted materials

Migration `0125_meeting_attendance` adds a non-null `attendance_only` flag to meeting participants. It defaults to false for existing rows, preserving the previous access rules. Recording a walk-in can count toward attendance without granting access through the participant list to restricted files, recordings or transcripts. Check meeting visibility and any separate access grants on every read.

Downgrade refuses to remove this flag when any participants depend on the restriction. Keep the pre-upgrade database and paired object backup available. Protect subsequent writes before any rollback.
