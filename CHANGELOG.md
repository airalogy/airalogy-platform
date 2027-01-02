# Changelog

All notable changes to Airalogy Platform Community Edition are documented in this file.

Airalogy Platform uses a product version plus component versions:

- Product release version: tracked in [VERSION](./VERSION), used to describe one deployable platform release.
- Backend component version: tracked in [apps/api/pyproject.toml](./apps/api/pyproject.toml).
- JavaScript workspace version: tracked in [package.json](./package.json) and [apps/web/package.json](./apps/web/package.json).

Component versions may differ when only the backend or frontend changes. The product changelog should still record what shipped in each release.

中文更新日志见 [CHANGELOG.zh-CN.md](./CHANGELOG.zh-CN.md)。

## [Unreleased]

## [0.9.0] - 2027-01-02

- Show the member’s name in the resource’s organization across teams, discussions, assignments, meetings, research records and approvals. Profile links retain the originating organization. Personal and public views use the personal display name or username.
- Work history offers snapshots for earlier item versions only. Adding a note or progress update no longer repeats the current item.
- Single-organization invitations with a name no longer require a second display name at registration. Account settings distinguish names managed by the organization from the personal display name.

- Members can authorize external AI clients to create project documents and update their own documents independently. Updates check the current revision, preserve earlier versions and stop for unfinished private edits.
- Work activity and replies use organization display names. Select a name to check the account. Select **Via external AI** in work activity or document history to see the source. Authors can open their own connection settings from there. Both views show the author’s current name in the organization and preserve the original audit snapshot.

## [0.8.0] - 2026-12-29

- Protocol drafts stay in Canvas when validation fails. A separate message now indicates when the checker is unavailable so you can retry without losing edits.

- Fixed Aira missing details from other sections on follow-up questions. Short documents keep all readable text available. Aira checks more of a long document when evidence is insufficient. Review a named section in full before accepting a rewrite that leaves the rest untouched.

- Fixed Aira Canvas offering a summary instead of an edit after a follow-up. Polish and Shorten now request revisions directly. Preview removal of a named section with its inline citations, and check whether a suggestion was applied or undone.

- Review and edit Aira document and Protocol drafts in one Canvas. Compare private versions, accept or reject a proposed passage, and undo an accepted edit. Protocols are checked again before opening the unpublished editor.
- **Breaking change for integrations.** The Python import is now `aira_engine`. Use `@airalogy/aira-client`, `@airalogy/aira-vue`, `pnpm aira:*`, prompt ID `aira` and header `X-Aira-Operation-Id`. The [upgrade procedure](docs/en/single-lab-deployment.md#upgrade) migrates existing Aira settings after a successful health check. Update separately hosted AI services in the same maintenance window.

- Aira privately autosaves document, meeting, research task and protocol drafts in chat. Resume a draft or restore an earlier version within 30 days of the last change. Sharing, creation and execution still require separate confirmation.

- Ask Aira for a document or select **Turn into document** to preview, copy, edit and revise a draft in chat. Trim the discussion, add sources and check citations. Confirm the destination and audience to create the document and get a link in the same conversation.

- The home page’s “Ask Aira” button uses the same sparkle icon as the sidebar, shows when Aira is open and provides a larger touch target on phones.

- Aira can compare papers, knowledge, documents, protocols, Records and saved analysis results in project answers. Pin sources with `@` or choose a search with `/`. Citations distinguish PDF passages, abstracts and metadata. Reopening a conversation rechecks access.

- Aira lists recently updated project documents in the same order as the Documents tab. Each result links to the document and shows its last update. Empty searches no longer display a verified source badge.

- Aira can answer follow-ups using prior findings from the same document version and read more when needed. Section links are collapsed below each answer. Project questions and meeting drafts can continue beyond eight turns. Aira summarizes older exchanges as conversations grow and preserves saved messages.

- Aira adapts its conversation to the open document, meeting, work or protocol page. Draft and revise protocols in chat, then open the editor explicitly. A compact ring shows the last reported model input relative to its configured budget. Hover, focus or tap for details.

- Work reviews, interactive activity heatmaps and research task drafts now stay in Aira chat. Inspect sources, save a personal report or preview and confirm task creation. Reopening tool history checks access again.

- Document questions send with one click and preserve other unsent text. Aira chooses what to read in both the reader and editor, and you can ask it to read the entire document.

- Start research keeps the current Aira chat and unsent text in both workspace and project conversations.

- Aira document replies and revisions use a copy icon with feedback on just the selected message.

- Document conversations and co-writing in Aira can read relevant sections or the entire document in batches. Follow live reading progress, jump to cited sections, and preview targeted revisions to long documents.

- Aira controls now require an available model in the active workspace. Removed placeholder sources from the chat reference menu.
- Continue working shows up to three recent Record drafts, documents in progress and open issues you have worked on and still own or collaborate on. It hides when empty. Sidebar shortcuts and to-dos remain independent.

- Project Aira now reports search and verification progress, supports stopping and retrying requests, and groups citations alongside work summaries. Ask Aira about a document in the side panel, add optional references, and preview additions before saving them to your private draft. Document details now live in the reader toolbar.

- Switching panels within the same issue after a reload now preserves unsent progress without prompting to leave.

- Keep edits to shared and submitted documents private until Done editing. Finishing or discarding removes the working copy immediately. Inactive copies expire after 30 days.

- Read long documents in one column, return to the same document after editing, and open the latest project document from a linked revision. AIMD Editor 1.19.1 adds per-diagram editing and removes read-only drag handles.

- With explicit single-project permission, MCP clients can create an AIMD document and optionally submit its first revision. Work notes can link an exact document version. Document reads no longer require Protocol access.

- Cancel new issues and meeting action items from the form. Empty forms close immediately, and discarding entered details requires confirmation.

- Confirm project meeting attendance with checkboxes, add walk-ins without granting access to restricted materials, and keep absent and unconfirmed people separate in the meeting record.

- Organizers can record a meeting from its booking, list or work calendar. Elapsed bookings await confirmation, keep their agenda and linked work, and allow minutes to be added later.

- Fixed oversized meeting links in issue details when navigating from a meeting.

- Edit meeting details, the agenda or the minutes separately. Save and Cancel stay together as you scroll. Cancelling only asks for confirmation if that section has unsaved changes.

- Switch between linked items and dependencies in place while reading meeting minutes. Expand the graph and return with the same issue and chain selected.

- The project Gantt chart now shows due-only and start-only issues with dependency arrows, distinguishes milestones and overdue work, and keeps names and dates visible when scrolling. Moving a marker preserves the missing date until you add it.

- Gantt charts now use the selected time scale on first load, show live dates and resize grips, keep proposed changes visible until confirmation and avoid clipping the last row on systems with scrollbars.

- Meetings and issues now share project people. Add assignees and collaborators before registration, distinguish matching names, review assignments in Team and link accounts later. MCP can filter meetings and work by project person.

- Moved the active project tab underline closer to its label while keeping each tab at least 44 pixels tall.
- The sidebar now groups pinned projects under Frequent projects and other pins under Quick access. Both sections support search, ordering within the section and touch menus while keeping existing pins in order.

- Work items now have a single Follow up tab for comments, progress, status changes and history. More groups rescheduling, decisions, test results and authorized acceptance. Project issues, meetings and My Work share the same composer and timeline.

- Work items now show the source meeting and follow-up meetings under the title. Open a meeting to see its revision history. Other attachments and records appear in the Links tab.

- Meeting and project work items now show “Due date” for the deadline. Meeting forms stack fields in narrow spaces and let you keep a timing note after clearing the date.

- Meeting tabs mark the active section with a blue underline. Project meeting replies and their editor stay with the original discussion, with links back to individual replies.

- Project and meeting tasks use a single, keyboard-accessible schedule selector that highlights only the active plan and wraps on small screens.

- Single-organization workspaces show project names without the redundant organization prefix. The project literature and knowledge pages can switch projects directly. Shared and private destinations remain distinct.

- Narrow project headers keep the title readable and move actions above the tabs. Clipped sections remain accessible from More, with larger touch targets and visible keyboard focus.

- Split local, PR, main and release verification. Nightly regression includes dedicated single-organization and single-lab browser coverage.
- Keep the English organization label readable on 320 px screens with Aira enabled.
- Aira can summarize current project work by owner and status without counting earlier updates again. The summary identifies ties and omits rankings for incomplete lists.
- Aira now uses Pydantic AI for streaming chat, project search and structured writing, with the OpenAI SDK for compatible services. Each model round records usage separately. Platform still checks access and verifies references.
- Rebuild the API and Protocol executor together. LiteLLM, LangChain and LangGraph are no longer included. Migrate custom Protocols that import those packages before upgrading. Existing conversations and usage records are preserved.

- AIMD Editor and Recorder share a collapsible **Aa** formatting toolbar. Comments, reviews and work updates start with compact tools hidden. Documents and meeting notes start expanded on larger screens. The browser remembers the choice for each writing context and screen size. Work descriptions now support AIMD formatting. A version-specific Milkdown listener patch prevents delayed updates from accessing a disposed view after a quick mode switch. Meeting documents capture the last edit before upload, and the retry button waits for the upload to finish.

- Post meeting comments, replies and retrospectives over MCP. Schedule a linked follow-up with existing work items. Single-project grants combining collaboration read/write and direct meeting uploads can attach original files. Reply to specific work comments and progress notes on the web and over MCP.

- Share the AIMD visual and source editor with writing tips across meeting minutes, agendas, meeting documents, discussions, work updates, review reports, document templates and guest Protocol revisions.

- Use Airalogy Markdown (AIMD) for native writing and downloads. Markdown imported through the web or MCP becomes AIMD with literal field examples. Preserve original attachments, historical revisions and shared editions. Editing legacy Markdown saves a new AIMD revision.

- Fix a stray vertical scrollbar in the project work view switcher while keeping horizontal scrolling on narrow screens.

- Upgrade AIMD Renderer to 2.18.0, Editor to 1.18.0 and Recorder to 1.34.0. Keep research inputs visible and editable alongside Mermaid previews. Protocol source editing opens the document preview first. Protocols with record fields also offer a form preview that retains examples when switching tabs.
- Use the shared AIMD renderer for Mermaid diagrams in Markdown, AIMD, meeting history, protocol previews, recording forms and saved reports. Chinese labels are preserved in SVG and PNG exports. Narrow screens can toggle between a fitted view and the original size.

- Project meetings have separate tabs for the optional AIMD agenda, minutes, materials and recordings. Add files, write a document or reference an existing revision while scheduling or after the meeting. New materials default to invitees and appear in project documents or files only for authorized readers.
- Schedule a follow-up from a held meeting and continue tracking existing items. Submit document revisions with progress updates and pin live documents to the project overview.
- Reply to meeting comments, publish retrospectives or keep personal notes. Use Aira to draft an agenda or retrospective from minutes and linked progress without sending discussion or personal notes.

- Explore dependencies in meetings and project work, including undated items. Select an item to highlight upstream and downstream work or narrow the graph to one chain. Personal to-dos also link to the open items they affect.
- Fixed off-center initials in assignee avatars in meeting actions and personal to-dos.
- Meeting actions can depend on existing project work or other drafts in any order. Meetings, project work, personal to-dos and Gantt details show live prerequisites. Shifting successor dates requires an explicit selection.

- Work → Calendar combines meetings, dated work and private personal events across projects. Switch between day, week and month, select multiple projects or pin Calendar in the sidebar.
- Meeting details combine shared and restricted items in one list. Choose the audience when creating an item, link existing work, revisit earlier meetings and add comments in Discussion.

- Codex and other authorized MCP clients can search project meeting minutes, separately authorized transcripts, Protocols, permitted Record fields and context assets. Work review and document handoffs support source-linked personal report drafts and user-confirmed edits with revision checks.
- Activity review and team heatmaps use the shared Aira panel for questions, follow-ups, source checks and report drafts. Opening the panel or choosing a suggested question leaves it unsent. Review prompts distinguish unstarted items from ongoing work. Reports separate recorded plans from Aira suggestions.
- Added organization feature management for work items, meetings, literature, inventory, procurement, research automation, work reports and Feishu meetings. Home, sidebar, project, work and Aira entry points follow these settings. Disabling preserves existing data, permissions and personal pins. Inventory and procurement can be pinned separately.
- Document center now searches all visible documents or selected projects, identifies each document’s location and saves new work to one explicit destination. Templates have a single tab in the center.
- Shared primary buttons use a deeper blue for clearer white labels and a visible keyboard focus outline.

- Open Work for to-dos grouped by urgency and schedule, meetings and shared minutes, activity review and private reports. Pin Reports from More for direct access. Reports stay in the original personal documents across languages.

- Write with Aira in editable documents. Discuss text, refine a selection, compare proposed changes and undo edits. The AIMD editor retains source formatting when the visual document is unchanged.
- Create private weekly, monthly, annual and custom reports from Activity review with cited activities. Start with Aira, an activity list or a blank outline.

- Shortened workspace labels in English and Chinese. Pin entries from More to the main navigation across devices, separately from pinned resources.
- Home brings recent work, personal to-dos, review deadlines and upcoming meetings together. The sidebar adds frequent projects and cross-project shortcuts. Aira can prepare an editable plan or meeting prompt without sending it.
- Single-organization setup and settings support University as a display type. Existing memberships, permissions and project assignments stay unchanged.

- Private local previews can opt into Aira and show a model data notice. New conversations wait until streaming finishes before loading memory controls, avoiding a premature request for an unsaved chat.

- Project issues open on unfinished work and remember the view, filters and sort per project and account. The list aligns timestamps and assignee avatars in compact columns, supports filtering by creation, update or due date, and groups on-hold items at the bottom.
- Follow up in the issue drawer, put work on hold, resume it and undo quick completion for issues and meeting tasks. The research log, heatmap and Aira review now distinguish progress from ordinary edits, schedule changes and discussion.

- Added an isolated, single-organization development preview with offline structural imports. Authorized checkouts can also import private project and issue history using an external provider. Private copies use a separate local login and a dated sidebar label.

- Back and Forward now restore the project filter when switching between a unit and all accessible projects.

- Hover over a collapsed sidebar icon or focus it with the keyboard to see its name.

- Browse projects and subprojects in one expandable list with branch lines across all three levels. Project lists hide pagination when everything fits on one page.

- Keep the English Organization shortcut on one line, aligned with the other sidebar labels. The tooltip and accessible name retain the full management label.

- Find units by name or ID, navigate to a parent, and create a subunit in place. On phones the directory collapses after selection and long paths keep the selected unit visible.

- Preserve inventory search and pagination when filtering by unit. Single-organization deployment checks now test the configured depth limit.

- Expose the disabled state of the organization AI switch to assistive technology.

- Open the exact project knowledge entry from a unit workspace even when several notes share a title.

- Report visible activity and authorized ledger cash flows by responsible unit. Scope the existing activity calendar and Aira review to a unit and its subunits.

- Switch unit workspaces from the sidebar to browse authorized projects, knowledge, meetings and inventory. Assign purchase requests independently.

- Preserve the original casing of interface labels in the workspace, editor and file previews.

- The signed-in workspace now uses the full page height. Open **About Airalogy** at the bottom of the sidebar or phone menu for version details, diagnostics, help, the product website and company information. Public and sign-in pages keep their footers. Platform no longer lists partners.

- Support deeper organizational units, custom type labels and optional project responsibility. Filter by branch or directly managed work and navigate three project levels without changing existing grants.

- Navigate the workspace from a collapsible sidebar or a drawer on phones. When AI is enabled, use the persistent Aira button beside New to toggle the current page’s assistant. Resume unfinished issues and Record drafts. Pin and reorder projects, Protocols, documents, issues, drafts and Records together. A pinned draft keeps its place and opens the Record after submission.

- Localized Aira stages, research environments, timelines, approvals and operation previews in Research Automation. Task drafts follow the interface language, allow time for the model to respond and keep edits on failure. The creation preview shows the goal, success criteria and stop conditions before confirmation.

- Open Issues and Research Automation directly from the project navigation. Switch between list, board, Gantt and people views, search research tasks by title or goal and status, and jump to execution history and results. Saved navigation layouts and existing links still work. The list also works without a search term when called from other Platform features.
- Fix a first-use error when passing a file between Workflow steps before the server has handled any asset inputs.

- Continue from a meeting, work item or external analysis report in a prefilled local Codex chat. MCP clients can read item history, append notes and submit work for review or completion without replacing its details.

- On narrow screens, switch between the Protocol editor and preview to keep the source visible when opening a draft.
- Browse Protocol releases, inspect accessible Records, export sources, start a local draft from an older version and add release notes. Compare fields, calculations and source changes in either direction.
- All Protocol versions now reuse identical source files within a Project and generate ZIPs on download. Editors can open storage details from the version history menu. Before migration `0116`, back up the database and object storage together and follow the [offline upgrade and recovery guide](docs/en/product/protocol-releases.md). Original ZIP cleanup requires a separate verified restore and a seven-day wait.

- Open a project meeting from anywhere on its row, visit the timeline from the header or clear an empty search and its filters in one step. Transcript review and Aira drafting controls wrap on small screens.

- Internal deployment checks can verify disk headroom and both recovery archives. Retention now honors revoked receipts and skips cleanup during backups.
- Internal deployments can preview or remove archived API and Web images and verified transfer files. The cleanup tool protects running and rollback versions, mounted paths and pending candidates.

- Task details use a short timing label on narrow screens. The example remains available when editing.

- Internal deployment planning identifies build inputs and migration gates. Git hooks, CI and internal builds check for private deployment files and common key formats.

- Saved project tasks open in a reading view. Use Edit to change details or Follow up for feedback and status updates. Migration 0115 assigns stable project-local numbers. Use #12 in search, meeting notes, feedback or project Aira questions.

- The development server shares one editor runtime for visual edits and document fields. Preview loads the source editor on demand. Manual draft saving waits for draft initialization.

- Meeting actions now group by planned week, long-term work and unscheduled items. Filter by assignee, review completion separately from cancellation, and follow the same task in Meetings, Project Work or My Work.
- Post feedback, explain a change of plan, close or reopen a task and review its history. Personal and selected-recipient tasks keep their own access-controlled history. Migration 0114 adds optional planning fields and a follow-up event table.

- Preview release downloads and database revisions with `platformctl upgrade --plan`. Prefetch and verify images while services run, then use `--no-pull` during maintenance.
- Release builds reuse unchanged API dependencies, Protocol Executor and object storage layers. CI reports compressed upgrade sizes for Intel/AMD and Arm hosts.

- Aira renders fenced code in project and meeting replies and preserves literal reasoning tags inside code examples.
- Aira chat shortcuts have labeled icon buttons. History distinguishes meeting, project and general conversations, and guide links follow the interface language. Opening guides displays documentation links. Sample prompts in contextual chat fill the input for editing before sending. The first request waits for organization AI settings before selecting a skill.
- Documents and Literature follow Protocols in each project. Literature opens the existing project library, and knowledge items link back to their source papers.
- My Protocols supports searching by name within a project. Filters apply across all pages and keep matching pins first.
- Project teams can switch between the member list and the activity heatmap within the Team tab.
- Team activity and member reviews open within the project’s Team tab. They share the workspace heatmap and keep dates, members, and source drill-downs scoped to the current project.
- Project managers can copy a guest invitation link after the team list refreshes and replace a lost link from the pending invitation.
- Work reviews offer calendar weeks, months, years and custom ranges. Monthly totals open the corresponding sources.
- Managers can analyze the selected team or individual. Reviews and project activity lists share source rows.
- The AIMD editor collapses embedded Base64 image URLs in Markdown and figure blocks and lets authors expand or copy the complete data.
- Recorder 1.32.1 uses the shared AIMD editor in visual mode. Embedded images can be expanded or copied there as well.
- Organization management opens the people directory under People and teams. Departments and teams share this entry and offer a single creation action when empty.
- Activity review shows the current scope above a responsive daily heatmap. Selecting a day highlights it and opens its sources alongside the counts.
- Project creation shows the required ID beside its link preview, with optional parent and scenario settings in a separate section.

- Hosted CI balances browser tests by duration, selects suites for mapped PR changes and verifies full-run evidence before reuse on main. Single-lab smoke tests cache build layers while retaining recovery checks.

## [0.7.0] - 2026-12-11

- Dragging on the meeting-room timeline now highlights the full interval and shows the room, start and end times, duration and availability before release.

- Room timeline selections can be redrawn from the highlighted interval. Overlapping a booking clears the selection and shows the busy room and time. Long room names leave space for the time grid.

- Meeting organizers can compare room availability on a timeline or choose a free start time from a mobile list. Both fill the existing project or organization booking form.

- Meetings use the current organization automatically in single-organization installations. Members can reserve shared rooms or enter a one-off location alongside online participation.

- Organizations can enable delegated Feishu calendar bookings with explicit invitations, rescheduling, cancellation and on-demand status checks.

- Project and organization meetings can be scheduled with a location or participant link, then opened from My Work. Shared minutes exclude reservation details.

## [0.6.1] - 2026-12-08

### Changed

- Single-organization invitations can switch to a member invitation without email before granting administrator access to the confirmed account. Ownership handover now lives in the settings Danger Zone. Only a nominated successor sees a pending decision in the member directory.

## [0.6.0] - 2026-12-07

- Single-organization owners can transfer ownership to an existing administrator. The successor confirms using their own account. Host operators can initiate a documented recovery, and completed handovers retain both account identities.

- Single-organization owners and invited members can create an account without email and sign in with their username or linked email and password. Host operators can recover an owner account by username.

- Project details now include ledger availability so the mobile More menu can show Operations even when a separate network request would fail.
- Project navigation supports per-project personal pins, ordering and shared defaults. More includes hidden and overflowing sections.
- Explore registered Aira skills by area in global chat, with category icons and a live breakdown of read, draft and run skills and inspect each skill’s inputs, results and location. Meeting chat can route a transcript drafting request into its meeting editor.
- Aira transcript drafts can link decisions and action items to verified transcript passages. A minutes share keeps its existing source access rules.
- Transcript rows no longer show a citation button. In the minutes editor, Document tools groups the format, import, and citation controls.

- Single-project MCP connections can opt in to publish validated new Protocols in one call. Protocol review shows file changes with line numbers, additions and deletions.

## [0.5.0] - 2026-12-02

- Aira keeps questions about how to summarize progress in the conversation.

- Project meeting details bring minutes and transcripts to the top, group document actions, and keep project follow-up forms collapsed until needed. Organization meetings link back to the meeting list in My work.
- The activity calendar supports project search. Protocol ratings explain how participating organizations contribute, and the discussion filter follows the workspace terminology.

- Minutes editors can cite a transcript statement at the cursor. Readers with source access can open the statement and play its recording when available.

- Protocol links identify the displayed version. Record reports show authorized attachments with a retry action when a file cannot be loaded.

- Project Aira can answer questions about visible work and Records. Citations open the source, and replay checks the viewer’s current access.

- Personal, project and organization activity share a calendar with daily source links. New Protocol versions record their publisher. Activity counts and detail pages exclude knowledge sources the viewer cannot open.

- Restoring a Protocol editor draft preserves its source and metadata when publishing. Narrow screens keep the workspace navigation and Record actions within view.

- Customer installation bundles now pull Redis and all bundled services from GHCR by digest. Generating local settings retains the exact release identity.

- The online handbook follows a drug-discovery case from project setup to evidence review and includes a guide to reviewing a week of work with Aira.

- Project managers can invite external collaborators by email or privately share a single-use link. Opening meeting tasks with no project selected now loads correctly.
- Single-project MCP connections can explicitly opt in to validating and saving meeting materials in one call.

- Meeting uploads validate subtitle timing and show the format, segment count and timeline. A separately authorized single-project connection can save validated materials directly.

- Project meeting setup and material uploads can share one MCP authorization. Clients can check the permissions needed for the whole meeting task before sending files.

- Schedule versioned Protocols and follow-up work in a project, browse assignments, and preview dependency shifts on the Gantt chart. Open the resulting Record from its work item.
- Recording drafts sync between a user's devices and support local recovery offline. Organization inventory now tracks purchase requests through receipt.

- Owners and finance staff can view reconciled organization cash and outstanding commitments. Owners can grant read-only access to these totals independently of claim and payment roles.

- Organizations can opt into funding and reimbursements with scoped roles, grant receipts, shared and project expenses, split or combined bank payments, accounting vouchers and a portable reconciliation package. Verified costs and confirmed payments flow into the respective project books.

- Opening a published Protocol in the editor displays the source of the selected version. If the package cannot be loaded, the editor keeps the saved AIMD visible and offers a retry.

- Aira can turn a conversation and selected sources into a personal or project research note. Authors can preview and append follow-up findings to a new revision.

- Open Research automation from Work in a project. Home shows assignments and reviews across projects, with links to the relevant work.

- Switch between English and Chinese directly in the workspace header. Switching keeps the current page open and updates its language for screen readers.

- Project tabs keep Protocols and team activities up front, followed by Documents, Materials and Knowledge. The project and resource library tab bars include a help button explaining when to use each destination.

- The workspace navigation and the organization, project and resource library tabs now pair icons with their labels. Shared destinations use the same icon in navigation menus and tabs.

- Single-organization home opens searchable container stock directly. Project usage shows reservations, actual consumption and readable Record revisions. New lots can be dedicated to a project.

- The standalone `@airalogy/shared` build now includes its documented Markdown entry, Aira skill helpers and TypeScript declarations. It builds without application-specific icon settings. The packed Markdown entry also includes plugins used internally by the AIMD renderer.

- Workspace and project Aira use one skill catalog. Chat can open an individual review or team activity heatmap, prepare a research task brief or take instructions to the current project's Protocol editor. The available entries follow the member's permissions.

- Review your activity or a managed team by project, organization and date. Questions can select a member and time period. Aira cites visible Records, meetings and work history and distinguishes explicit requests for help from suggested follow-up.

- Meeting archives preserve SRT point timestamps and identify invalid cues. My Work separates attendance from shared minutes, and meeting minutes and document previews use the shared AIMD Renderer. Ordinary Markdown keeps field examples literal. On small screens, long code lines scroll within the minutes.

- External tools can submit transcripts and minutes to existing meetings for user confirmation. Saved materials retain the meeting and original-source access rules.
- Organization owners can manage and delegate single-organization backups. Project owners inherit contract and cash permissions for enabled books. Project teams can grant protocol revision and record submission independently.

- Single-organization operators can bind a data disk and schedule encrypted, deduplicated backups with daily/weekly retention, per-destination status, readback verification and portable recovery.
- Fresh single-organization source installs use the bundled object storage image for both the server and backup client.
- Fresh API containers initialize the local Protocol runner log with the runtime user’s permissions, so importing the first Protocol works on a clean deployment.
- Source upgrades can verify the running storage engine after a rebuild replaces its image tag.

- Record submission accepts optional notes with an empty text default. Server validation identifies the affected field by name. Read-only reports display saved calculations without rerunning them. The project log shows its project-specific title.

- Project teams share one roster for staff and external collaborators. Administrators can look up a person’s projects, open their team row and change collaborator permissions or expiry. Protocol editors can publish text revisions of shared protocols.

- Organization meetings can span projects, privately retain recordings and timed transcripts, and share a selected edition of minutes. Organizers can review speaker-to-account suggestions, track scoped follow-ups and import Markdown or AIMD documents.

- My work on Home brings together accessible meetings, follow-ups and their source meetings across projects. Single-organization directories use consistent avatars and menus. Administrators can issue collaborator password resets and confirm which projects to retain when converting a collaborator to an ordinary member.

- Organization administrators can filter a unified people directory and maintain external collaborators’ organization-specific names across projects. Member management actions share a compact row menu.

- Project managers can invite external collaborators by email. Organization administrators can review their projects and convert an employee to guest access while preserving authorship.

- Record photo fields align the upload area and the saved preview with the field header at every screen width. The shared AIMD field panel distinguishes group headings and indents numbered substeps in both entry and read-only views.

- Organization administrators can manage multiple model services and keys, test individual models, and set a default. Members can switch among the configured models in each Aira conversation.
- Organizations can select `qwen3.8-flash` for Aira. The model selector shows the configured Flash version.

- Aira answers Record questions in the language of the request. Field suggestions remain proposals in chat history. The live draft identifies which values were filled and which replacements await confirmation.

- Record field definitions show each equivalent constraint once. Expanding a definition keeps the field panel open. Required markers stay beside field titles, and the More inputs menu fits the viewport.

- Field references in the Aira composer show the Protocol field name in a readable badge. Sending the message uses the original field ID.

- Record entry uses one Aira conversation for Protocol questions and draft updates from typed, dictated, or attached observations. Replacements still require review.

- The Save Protocol dialog follows the interface language for protocol details, contributor fields, project selection, and TOML controls.

- Contextual Aira actions open the right-hand assistant for Protocol reading and revision, Record entry and saved report analysis, and meeting minutes. Analysis uses the displayed Record revision. Meeting proposals return to the current edit for review.

- Long Record drafts scroll to the last field on narrow screens. Desktop keeps its independently scrollable field list and entry pane. AIMD Recorder 1.31.0 keeps optional markers visible, wraps long labels and fits scalar inputs within the field panel. Expand a field to inspect its ID, type, examples, default and constraints separately from its recorded value.

- Record entry and saved reports share a grouped field panel with links to the matching field in the document. During entry, Field display switches the panel and document together between Detailed and Compact. Its preference is stored separately from the report style.

- Report style offers Highlighted (the default) and Compact. Reports retain earlier style preferences on this device. Highlighted emphasizes steps and recorded values. Both styles label checkpoints and show their saved state and title.

- Protocol reading, revision and Recording now share a right-hand Aira panel. Recorder field filling retains per-field replacement review and undo. Protocol edits can be reviewed before applying them to a draft.
- Record reports opened from the Record list now fit narrow screens. Saved Record detail pages scroll to the end with a wheel or touch on narrow screens. AIMD Renderer 2.14.2 labels structured steps with localized headings such as “Step 1.1” and preserves numbering written in Markdown. Untitled steps display their ID. Each checkpoint shows its saved state once.

- Single-organization projects default to project members. Teams can share the project introduction and inherited Protocols with signed-in organization members, or publish a reviewed project introduction or an exact Protocol version with selected materials. External publication is off by default. Withdrawing a publication disables its link and downloads.

- Shared links to projects, Protocols and Records offer sign-in and return to the original page. Unavailable links and temporary loading failures now have distinct recovery actions.

- MCP Record import accepts recorded steps, checks and notes, and can link authorized existing attachments. Optional photos can be left blank. The Record listing includes the saved execution states.

- The Record field panel uses AIMD Recorder 1.29.1 for full-width inputs, labeled photo uploads and authored step and checkpoint titles on desktop and mobile. Photo uploads stay mounted until the server returns a file reference. A required-field message now appears after the next click or tap has reached its target.

- Internal deployments can distribute verified application images through private GHCR and pull them by digest, or use the existing offline archive. The Protocol executor can build from a mirror of its pinned Python base.

- The API and Protocol executor now use Airalogy 0.19.0, with native titles for AIMD steps and checks. The default Engine image follows 0.19.0 with client 0.0.12. The web app uses AIMD Editor 1.13.1 and Recorder 1.27.2.

- Project creation can open an enabled scenario kit for review. Project overviews link to active kits, and catalog checks identify missing, conflicting or cyclic dependencies while preserving released manifest digests.
- Confirming the same Record import preview twice returns the original IDs, including concurrent retries. Import previews issued before upgrade retain their original expiry. The meeting and import migration histories join at `0103_merge_import_receipts`. The scenario kit guide includes downloadable valid and invalid CSVs and a pilot sign-off worksheet.

- MCP contract lookups now distinguish matching signed contracts from project totals. OAuth consent can keep the original connection’s permissions and select only those missing for contract and receipt work.

- MCP reports the exact connection scopes missing for contract registration and receipt linking. Supported OAuth clients can reauthorize the current connection, and a consent preset selects the four workflow permissions.

- Project owners inherit contract and cash access in enabled project books, subject to explicit view-only access. OAuth consent can select all available permissions for the chosen target in one step.

- Project ledger roles can combine contract management and cash posting. One project-scoped MCP connection can look up and register signed contracts, link an existing customer receipt, and check collections with separately approved scopes.

- Project operations opens on cash totals and entries. Projects with contracts also show signed tax-inclusive value, attributable receipts and remaining collections, with drill-downs by amount and contract.

- Project navigation now uses “Work items” and “Operations”, including “Operations” in the More menu.

- Project operations exposes cash entry and setup from project navigation. Finance can distinguish customer payments from other inflows such as returned deposits in the project and portfolio totals.

- External OAuth clients such as ChatGPT can open the consent page when they include optional interface language hints.

- Account settings distinguish SDK keys from external AI connections. Project selection can cover a fixed list or, by explicit consent, current and future accessible projects within one organization. The only eligible organization is selected as soon as the project list loads. Member directories show account handles consistently.

- External AI connections can find and register private projects or read and post project cash with separate, personal grants. HTTP and MCP enforce current roles, writes support safe retries, and setup links are available before authorization.

- Move R&D work across board columns by dragging a card or choosing its destination. Blockers, completion conditions and version conflicts are checked before the card moves.

- Project managers can browse the organization directory, select several accounts and confirm their individual project roles in one step.

- In single-organization deployments, owners and managers can open Research overview from Projects or beside All projects on Home. Existing overview bookmarks open the Projects tab.

- Aira shows the server-configured model name in the composer. On desktops and tablets, drag the panel’s left edge or use the arrow keys to resize it. The browser remembers the width, and phones keep a full-width drawer.

- Organization invitations require the member’s organization display name. Claiming the link applies it to their membership. Managers can distinguish the intended recipient, the claiming account, and an optional private note in invitation history. Existing links remain valid.

- Aira now lists general chats and private project meeting conversations in one account history. Meeting drafts resume across devices on the same deployment and check current access before reading or sending.

- Aira opens beside the workspace on wide screens and in a drawer on smaller screens. Project tabs share the open conversation and draft. Organization log titles, filters and record exports follow the deployment vocabulary.

- Personal memory summaries and automatic titles in existing Aira conversations now follow the interface language when switching languages or reopening history.

- Aira keeps conversation memory options in the header on Home and All chats. Explicit future preferences can be saved and undone. Repeated style requests offer a choice before saving.

- The workspace header groups project navigation on the left and creation, Aira, and account actions on the right. Aira opens in context and language selection is available in the account menu. Language options support direct taps in the account menu.

- Organization owners and managers can review current project owners, blockers, next steps and open milestones across projects, and select a heatmap day to inspect its authorized source activities.

- The workspace now has a compact mist-blue footer that shares the header palette. The sign-in footer uses the same copyright, filing links and version details.

- Organization member names can be set or cleared independently of roles and personal notes. Team lists, meeting participants and work assignees show each member’s organization display name. Member role dialogs use the interface language and offer role changes to authorized users. Narrow navigation keeps the current section readable, highlights Chat and Organization Management, and Home translates recent meeting and log destinations. The organization AI switch also announces its disabled state to assistive technology.

- Ask Aira opens a conversation beside Home, keeps the draft when closed and reopened, and links to All chats. Account history can be reopened and continued on another device. Device-only history is scoped to the signed-in account.

- The workspace header uses a compact pale-blue bar, the Airalogy wordmark and a distinct organization name and logo on private deployments. Selecting a logo in settings uploads it once.

- Single-organization owners and managers can privately invite members without knowing their email, review redemptions and revoke unused invitations. Administrator invitations remain email-bound. After copying the link, organizers can invite the next person from the same panel with fresh details and default roles.

- Weekly meeting preparation can select unfinished items from a previous meeting, review their current owner, blocker and next step, and discuss the original work again.

- Manual Record entry preserves a selected sample when the search field loses focus and includes seconds in date-time values for schema validation.

- Project journals again offer authorized Record export, including the selected day. Record entry keeps its CSV preview when resizing, and opening the Protocol drafting assistant waits for the active organization’s AI settings.

- Scenario kits can be installed on compatible alpha, beta and release candidate versions of Platform. Their declared lower and upper version bounds apply to prereleases as well.

- The PostgreSQL image installs pgvector and zhparser separately, preserving the built-in modules shipped with its server version so fresh databases can initialize after PGDG package updates.

- Mixed research activity now orders newly submitted Records, Protocol versions and manual logs by their actual instants. The diary calendar, heatmap and day details use the viewer’s timezone. Existing timestamps can be interpreted using the verified historical writer timezone.

- Organizations can enable commercial project accounting and grant project-specific roles for contracts, installments, costs, cash movements and forecasts. The portfolio links totals to audited records. Project owners, finance reviewers and posting history use organization display names. Overdue balances use the selected local date and exclude unsigned obligations on that date.

- The project Team tab follows Meetings and lists accounts with project access separately from participants recorded by name. Switching tabs while the project loads keeps the requested destination.

- Project documents keep standalone notes in the default list and open matching formal minutes directly in Meetings. Meeting search keeps participant and date filters in a compact expandable row.

- Organization owners and managers can enable AI, select a text model, test a provider connection and manage an encrypted organization API key. AI calls use the organization’s settings and the instance-wide shutdown remains available.

- Add a project Aira side panel for reviewing meeting minutes and actions before saving, and compact the activity filters. The panel header uses the same robot avatar as Aira chat.

- Project overviews show recent activity and day details first, group actions created together from a visible meeting, and preview three active work items.

- Reuse fresh, verified local source-check results for the same clean commit and environment; invalidate failed retries and changed evidence, retain fresh CI/artifact/recovery checks, and avoid unrelated frontend type builds for browser-test-only or Python AI edits. Limit hosted push checks to main while preserving affected PR/manual and formal release gates, and cancel superseded research/network runs.

- Maintain Masterbrain Python core, client and reusable Vue components in the Platform repository; use local source dependencies, shared verification and source-bound production images without a prerequisite Masterbrain publication. Preserve upstream provenance and Platform AI contracts; compare generated schemas independently of formatting. Studio stays in its original repository.

- Make project headers compact, localize project navigation and ID validation, open saved meetings in reading mode, and improve activity previews, calendar labels and loading feedback. Add reusable project people with administrator-controlled account association, permission-aware My tasks, detailed atomic meeting/action batches, and project-scoped collaboration MCP tools with revision/idempotency checks. Preserve participant order and add migration 0088 without inferring or rewriting existing business data.

- Keep project/organization Knowledge titles stable during context loading, withhold actions until their destination is resolved, and ignore stale list responses. Simplify the knowledge header and empty R&D work state; move the activity timezone into an accessible date-range popover.

- Preserve meeting time precision in activity lists: date-only meetings display a date without inventing midnight or a precise relative time.

- Keep authorized meetings visible when the legacy private-Protocol permission check denies access to other project activity.

- Internal additive-schema delivery accepts an exact-candidate migration/recovery plan and requires a separate successful migration receipt.

- Add project meeting notes with account/external participants, explicit audiences, comments and shared work actions; unify research activity heatmaps and day detail in Project Overview. Apply meeting permissions across document/history/evidence views and add an additive migration with recovery requirements.

- Add a private single-architecture application delivery workflow with exact-commit/image identities, checked executor reuse and mandatory source, artifact and recovery receipts, independent of GitHub Release publication. Block schema/infrastructure changes from this fast path.

## [0.5.0-beta.1] - 2026-11-14

Beta for deliberate evaluation of the cumulative R&D workspace, organization navigation and research workflows. See the [release scope and upgrade gates](docs/en/releases/v0.5.0-beta.1.md).

- Reserve `.private/ops/` for local operational configuration and evidence, exclude private directories and local caches from root Docker builds, and document independent encrypted backup and safe file transfer.

- Support explicitly versioned alpha, beta and rc releases with equivalent Python package identities, exact Gateway compatibility and a recorded release channel. Mark GitHub prereleases explicitly, preserve stable image aliases, and retain the full source-CI, artifact acceptance and recovery gates.

- Show actual organization membership and role instead of organization counts and lists on single-organization profiles, use organization terminology for multi-organization profiles, hide legacy groups in structured organizations, localize profile summaries and Protocol pages with reactive language switching, and skip community education Protocol queries on single-organization instances.

- Use short project URLs and `/organization` management paths on single-organization deployments, and `/orgs` on multi-organization deployments. Preserve legacy `/labs` bookmarks, login returns, query parameters and fragments; unify generated sharing and external Agent links without changing asset identities or permissions.

- Preserve root-level files when opening Protocol ZIP packages in the editor, including stable IDs and mixed root-file/subdirectory archives.

- Let administrators name the first private project during setup, defaulting to “通用项目” in Chinese or “General” in English; preserve existing project names, identifiers and permissions.

- Reorganize project Protocol search and filters into a responsive toolbar; correct search field labels, ID-search parameters and sorting refresh, distinguish empty projects from empty filtered results, and provide a clear-filters action.

- Localize breadcrumb dropdowns on language changes, display project names without changing their URL identifiers, and preserve the current project for every project menu destination. Breadcrumb menus now support click and keyboard activation.

- Explain the first administrator setup code and where to obtain it; add a persistent Chinese/English language switch to setup, sign-in and invitation pages without clearing form inputs.

- Include Pillow in locked production dependencies for research material image validation; import the API route tree without networking during image builds to catch missing runtime packages before deployment.

- Shorten reviewed AI waiting intervals in learning videos while preserving normal-speed actions, full narration and synchronized bilingual captions; retain editing provenance in production files and reject stale cuts after re-recording.

- Add opt-in, real-model Aira tutorials for Protocol creation, conversational Record filling and analysis, with Chinese narration and bilingual captions. Reject unterminated AIMD field literals during authoring, and reopen saved AI interpretations with their analysis report without another model call.

- Add a hands-on first-visit Platform walkthrough (save and reload a Record, then find document, Protocol and CSV entry points) and four complete, self-hosted workflow demos with synchronized Chinese AI narration in a consistent male voice, bilingual captions, synthetic Protocol/CSV examples, completion checks and contextual links. Keep the Home introduction dismissible, require a user action for audio playback, and keep tutorials available without a runtime AI service.

- Preserve the last visual document edit before saving, changing editor modes or leaving the page, and avoid a premature Saved indicator. Clarify Protocol document/form preview labels and add an explicit Replace file action after CSV preflight. Refresh the Protocol record count after imports/deletions and localize its Add Record action. Cover these flows in reproducible local browser acceptance recordings.

- Keep workspace navigation separate from creation: the header New menu now includes Protocol, Record and Document actions above Project/Lab creation. New document reuses the template dialog, inherits explicit Project/Lab/document scope, and defaults to private personal storage from Home. Check destination write access before opening, preserve navigation guards, and clear cancelled creation requests.

- Make daily R&D work easier to reach from Home and Project overview, with direct item creation, state filters, accurate no-results feedback and pagination for assigned items on Home. Separate item details from discussion/progress, keep save actions visible, focus missing required fields and retain activity drafts that contain only dates, outcomes or evidence.

- Keep external AI onboarding, write review, and private analysis reports inside each Project. Add purpose-based permission presets, project-scoped report pagination, and direct result/review links while retaining account-level connection management.

- Avoid redundant pagination URL updates cancelling a project tab switch while the next page loads.

- Include Protocol ratings and external research in affected PostgreSQL checks; keep migration and permission-revocation fixtures aligned with current tables and independent Protocol ownership.

- Accept non-empty, trimmed organization names of 1–64 characters consistently in setup, creation and settings. Promote single-organization management to a direct header/mobile entry, preserve role boundaries and refresh the header after renaming.

- Add a Protocol-independent Project R&D workbench (Issue #26 P0) on existing ResearchTask/ResearchEvent identities: requirements, tasks, issues, milestones, assignment, dependencies, list/board/plan views, project documents and versioned evidence, immutable discussion/decisions/test/acceptance, permission-aware Log activity and home assignment inbox. Add revision conflicts, local input recovery and migration `0086_project_work`; AI remains optional.

- Separate organization information from the administrator's personal account during initial setup. Show the deployment-defined organization UID, distinguish it from the editable name and internal UUID, validate the personal username separately, and reject stale UID confirmations before creating any account or organization. Keep existing bootstrap clients and read-only organization identifiers compatible.

- Add the compatible Organization foundation (Issue #25 P0): company/institution/laboratory types, single-organization setup, generic workspace terminology and contributor invitation defaults. Preserve Lab UUIDs, ownership, authorization, old routes/configuration and Protocol IDs; add organization APIs and migration `0085_organization_foundation`. Reuse the existing single-instance deployment scripts; no SDK or public-ID format change.

- Add account-private Aira communication preferences (Issue #24 P0): explicit save/forget commands, bilingual management, opt-out conversations, export, revision conflicts and content-free audit. Apply defaults to ordinary chat, Protocol prose and analysis explanations; keep Recorder values isolated. Requires migration `0084_aira_memory`. Automatic habit inference is not included.

- Add version-specific Protocol ratings, optional audited use feedback, permission-aware adoption metrics and an explainable trial recommendation (Issue #23). Keep author/reading opinions separate, preserve revisions, and support bilingual detail/list/Record entry points without AI or automatic private-data sharing.

- Show runtime Platform version in the main and sign-in footers, label local development builds, and provide copyable version diagnostics. Reuse the public version endpoint without hardcoded release numbers; failures leave the page usable.

- Add an opt-in local acceptance test using the real Codex MCP client: synthetic data analysis, browser-confirmed report persistence and Protocol publication, unchanged historical Records, and test-token revocation. The test refuses non-loopback targets and does not change global Codex configuration.

- Add the external research workflow (Issue #22): separately authorized immutable Record snapshots, private external analysis reports/files and versioned methods, reviewed Protocol candidates with exact source export, bounded context/file reads, PKCE browser authorization, and a local Python client plus official AIMD editor/Recorder preview. Preserve existing token scopes and Record versions; enforce source permissions and atomic confirmation receipts. Requires migration `0082_external_research`.

- Prioritize Protocols immediately after Home in the main navigation, followed by Projects and Documents, consistently across desktop and compact menus. Constrain long compact-menu labels so they cannot overlap adjacent header controls.

- Single-Lab deployments now keep the project-led home, inherit the fixed Lab during creation, and omit redundant Lab selection and breadcrumbs. Shared knowledge, resources and Lab logs remain directly accessible; Lab management is grouped separately, while member/delegated access and personal-document privacy retain API enforcement. Add isolated single-Lab browser coverage with AI disabled.

- Add a project-led home workspace with per-user visit history, direct document/Protocol/Record continuation, compatible device draft recovery, shared project pins, and a separate personal writing entry. Consolidate duplicate resource lists, lower activity priority, and retain compact real work/review actions. Recheck Project and Protocol permissions on history and pin reads; include migration `0081_project_visits`.

- Place Protocols immediately after Overview in Project navigation, followed by Documents, Materials and Knowledge. Retain the Overview landing page and existing access controls.

- Consolidate document lists into a compact creation toolbar with grouped template/import actions and a single search/sort/filter row. Remove the repeated Project Documents heading and distinguish a new workspace from empty search results, including a reset action.

- Simplified document writing around autosave, optional result submission and grouped actions; added a stable Documents navigation entry, compact filters, common and permission-checked recent templates, and expandable document details. Connect recent writing to the home continuation flow and remove duplicate Project navigation.

- Add explicit document audience notices, editable occurrence dates, timezone-aware date filters and calendar counts, day-grouped browsing and continuous read-only navigation across pages. Preserve filters when entering and leaving the editor; documents and Research Log retain the same occurrence time and permissions.

- Unify document creation around built-in and user-defined AIMD templates. Add reviewed Personal/Project/Lab sharing, independent template revisions, archive/restore, and source-version checks; exclude measured values and attachments when saving templates. Include migration `0080_document_templates` and member-permission/browser regression coverage.

- Upgrade to the official AIMD Recorder 1.27.1 package and remove the temporary styles patch. Its public styles entry includes the matching compiled Vue component CSS, restoring toolbar and dialog layouts; cover desktop and narrow-screen input controls in browser tests.

- Add AIMD research notes and a Project overview with recent work, author-controlled revisions, guarded definition changes and immutable one-off result snapshots. Archive original material without a Protocol/Task, attach it to notes, and export/restore current content with verified original bytes. Add Knowledge/method draft derivation, bilingual UI and migration `0079_research_documents`; existing strict Record imports remain unchanged. See [the guide](docs/en/user-guide/research-documents.md).

- Aira Protocol creation now checks generated AIMD and attempts at most one syntax repair before handing over a draft. Editor checks report file/line diagnostics; manual repairs require diff approval, invalid AI edits are blocked, and failed checks retain local drafts. Authoring checks support full Protocol source files and do not execute user code.

- Record entry, revision and Protocol preview use the native AIMD Recorder. Aira reviews, local drafts and Platform-authorized file and calculation actions use the same field values; ordinary text values are excluded from attachment lookups. The Protocol editor supports recorder-aware visual authoring and source editing.

- Opening a published Protocol preview waits for the editor to finish loading before opening its files.
- Resume the same local Recorder draft on reload and keep new entries separate. Aira enters observed values and supports per-field replacement and undo. The isolated Protocol editor preview uses the Airalogy SDK’s field-type policies to generate and validate example Records. Previously saved simulation labels are preserved.

## [0.4.1] - 2026-11-02

### Fixed

- Docker Protocol execution can use a preflighted, named private bridge. The runner pins the network ID and resolves the host callback on that bridge. An invalid or missing configured network prevents execution.

## [0.4.0] - 2026-11-02

Aira Record filling, Project-scoped external Agent access and composable scenario kits. See the [release overview and upgrade steps](docs/en/releases/v0.4.0.md).

### Added

- Add conversational Record filling with Aira. Ask about a Protocol, refer back to its fields, apply measured values, review overwrites or preview isolated synthetic examples in the same form.

- Add official, composable scenario kits: instance module allowlists, Lab enablement, Project workbenches, signed impact previews, idempotent confirmation, version provenance, upgrade-by-copy and safe deactivation. Kits reuse the existing permission, resource, Protocol, Record and analysis models; no third-party code installer is exposed.
- Deliver an AI-independent generic sample-to-numerical-results workflow, shared sample registration, sample-prefilled CSV templates, strict import validation and editable analysis defaults grouped by method, metric and unit. Include a second material-sample composition, bilingual UI and synthetic end-to-end acceptance; assay-specific rules and real laboratory validation remain follow-up work.

- Add opt-in Lab external-access policies and expiring, revocable Project-scoped tokens for external Agents. HTTP and Streamable HTTP MCP reuse Platform permissions, strict CSV validation and Record revision history. Writes require an exact, short-lived confirmation from the token owner in the web UI, commit with an idempotent receipt and audit, and cannot self-approve through delegated credentials. Add bilingual settings and connection guides; migration `0078_external_agent_access` is required. Initial access excludes attachments, blocked/complex fields, administrative actions and instrument control. See [#11](https://github.com/airalogy/platform/issues/11).
- Add independent MCP client interoperability and real PostgreSQL/executor regression coverage. The MCP SDK and compatible SSE library are development-only dependencies; the production Starlette version is unchanged.

### Fixed

- Commit the last inline Record edit to the form immediately so a quick submission validates the current value.

- Keep scenario-kit selectors and cards within narrow screens, including different system fonts; isolate browser acceptance retries from previous Protocol Records.

- Persist the inventory reservation reference already supplied by Record resource linking, fixing saves and imports containing ResourceRef fields; add a compatible nullable-column migration.
- Resolve Record resource pickers from the Protocol detail's Lab and Project context, and discard cached availability when switching scopes, so manual sample selection works alongside CSV import.

- Add a read-only deployment network gate before stopping services or creating networks. Require explicit container subnets and check cloud/protected ranges, host routes/interfaces, existing Docker networks and dependency DNS. Installation, upgrade, restore and rollback reject conflicts, incomplete checks and unplanned subnet migrations; offline configuration checks do not authorize deployment. Existing installations must retain and configure their verified live subnet.
- Stack the profile sidebar and settings on narrow screens so external-tool grants and existing account settings remain reachable without squeezing the form offscreen.

## [0.3.1] - 2026-10-09

Route-scoped footer recovery. See the [release overview and upgrade boundaries](docs/en/releases/v0.3.1.md).

### Fixed

- Restore company and configured compliance information in the application footer when a previous Record page left a hidden-footer preference in browser storage. Scope Record entry/report footer suppression to their routes, without changing global theme state or requiring users to clear local data.

## [0.3.0] - 2026-10-09

Protocol authoring, portable archives and guided Record imports. See the [release overview and upgrade boundaries](docs/en/releases/v0.3.0.md).

### Changed

- Build bundled MinIO and mc from checksum-pinned official sources, including the CVE-2025-62506 fix, source/license bundles and immutable release identity. Add storage read/write and fresh-server recovery acceptance; block unverified storage-engine changes before an application upgrade or rollback. External OSS/PostgreSQL deployments remain unchanged; newer MinIO uses a reduced embedded console and mc administration.

- Split fast affected pre-push feedback from explicit extended/full local checks, report per-gate timings, and detect unavailable public service images before expensive tests without relying on local image caches.
- Run browser CI in four AI-enabled shards and one AI-disabled job on isolated runners, retaining a required aggregate gate and adding import/archive coverage with AI disabled.
- Reuse fresh, trusted source CI for the exact release commit instead of repeating source checks, and compile architecture-independent Web assets on the build host. Preserve release identity, provenance, exact-image acceptance and backup/restore gates.

### Added

- Offer validated Protocol `.aira` archives and ZIP source packages through shared download choices. Export the authorized, exact stored version without database Records, environment secrets or executor caches; preserve legacy ZIP integrations.
- Execute declared client-side Assigners in the Record form using the published AIMD runtime, validate inputs/outputs, and preserve auto/manual/auto-first scheduling. Validate mixed-runtime field contracts and cycles when publishing; API/CSV imports must supply derived values rather than silently running browser calculations.

### Fixed

- Keep Project task creation disabled until its context is ready, preventing a fast click from opening a blank, locked Project selector.
- Fix Protocol name/UID search when associating instrument files with Records, retaining Project permissions and pagination. Browser acceptance now selects explicit Project context and searches virtualized single/multiple selections instead of relying on fixture order or visible first-page options.
- Pin the published Masterbrain 0.13.0 dependency so Protocol generation and code editing honor Platform's client-first Assigner preference, without local package patches. Keep server Python for privileged, external and heavy computations; external Masterbrain services require a separate upgrade. Cover the installed package request models and prompts with offline HTTP-level integration tests.
- Include downstream Assigners in queued calculation plans, stop dependents when an upstream calculation fails, and block Record submission while calculations are pending or failed so stale results cannot be submitted.
- Guide Record imports through a current-Protocol CSV template, field requirements, validation preview and explicit confirmation. Accept UTF-8 BOM, reject unknown or duplicate CSV/TSV columns without guessing aliases, flag spreadsheet errors, and group bilingual feedback by field and file line. Previews do not create Records; confirmations revalidate data and permissions and reject stale previews. Preserve direct API and `.aira` archive compatibility without adding a legacy-table mapping feature.

## [0.2.0] - 2026-09-21

Research analysis and governed Workflow release. See the [release overview and upgrade boundaries](docs/en/releases/v0.2.0.md).

### Added

- Turn explicitly published built-in single-Protocol and Project analysis methods into reviewed, ordinary Protocol drafts in the same Project. Edit `protocol.toml` and `protocol.aimd` while retaining the exact declarative `analysis-method.json`; preview, save immutable revisions, make a separate authorized review decision, and publish the server-stored reviewed files through the normal Protocol parser/version path. Support new Protocols and explicitly higher versions from an exact existing baseline, preserve protected method lineage and current source/publisher/reviewer permissions, and recover successful confirmations without duplication. This neither runs an analysis nor validates a scientific conclusion; Compute method promotion remains unsupported.

- Publish saved cross-Protocol methods as explicit Project contracts with per-slot exact compatible versions. Workflow schema v6 binds every slot to declared upstream occurrences, rejects duplicate Records, previews actual inputs and reuses the existing approved analysis worker. Local/joined statistic ports can feed downstream Protocols; report-only cards remain available. Preserve private original data, all-source permissions, old graph seals and immutable version references.

- Publish explicitly selected built-in Protocol/Project analysis statistics as immutable Evidence copies, including complete groups, counts, units, exact source revisions and optional human interpretation. Preview the destination and visibility before confirmation; retain private original reports and recheck every source. Evidence validation and a separate Knowledge review remain required. Pending analysis-derived Knowledge also retains source access checks; reviewed text keeps its own scope, with inaccessible source links hidden. Arbitrary Compute JSON publication remains unsupported.

- Add explicit, exact DataAsset version inputs to Workflow cards, separate from control edges. Preview managed file bytes or declared JSON scalar mappings, seal immutable source receipts, and require actual-input approval, including root cards. File aliases retain current source permissions through Record and export access; newer asset versions do not silently replace a pinned input.

- Add private Project analysis with independently configured Protocol inputs, separate evidence synthesis or explicit typed one-to-one sample joins, unmatched/duplicate/missing audits and exact result lineage. Reuse persisted analysis jobs, versioned methods and preview-confirm reruns; preserve prior reports, compare runs and save independent human interpretation revisions. All source access is rechecked. Cross-Protocol Aira, explicit unit conversions and repeat handling remain subsequent work.

- Add explicit Record attachment inputs to private and Workflow Compute analysis: typed field declarations, per-Record safe mappings, immutable file/byte receipts and current source permissions through the existing preview, approval and Runner flow. Preserve old recipes and `records.json`, reject missing or excessive files without dropping samples, retain declarations in reusable methods, and keep AI-disabled manual selection available. No attachment bytes or implicit selection are delegated to Aira.

- Add Project Workflow cards with stable occurrence IDs, exact Protocol versions, immutable preview-confirm revisions, responsive graph/list editing and deterministic execution through existing Research Tasks. Single, repeated, sequential, parallel and joining Protocol cards work with AI disabled; preserve approvals, distinct Records, pause/cancel, permission rechecks and human result review. Add typed conditions with normal unselected branches and immutable scalar-transfer receipts pinned to exact Record revisions; validate target inputs and require fresh downstream approval. Protect source-derived views, approvals and exports without blocking independently readable cards. Array/object bindings remain unsupported; legacy Workflow routes and previously started control-only Runs remain unchanged.

- Add explicitly published Project snapshots of saved built-in analysis methods, excluding private Record selections, reports and AI provenance. Workflow Analysis cards require all declared upstream Record revisions, fresh input approval and explicit typed statistic ports; reuse ordinary persisted analysis jobs and pass sealed outputs to downstream Protocol cards. Preserve source permissions, private report ownership, pause/cancel and duplicate-delivery safety.

- Extend Workflow Analysis cards to explicitly published Python/R methods, sealing source, parameters, exact Compute Environment revision, complete input Schema and declared result Schema. Reuse existing Runner jobs with a single actual-input approval, Task budget accounting and pause/cancel controls; method publication never carries an old approver, budget or private report. Expose only Schema-validated named scalar outputs, with report-only cards also supported. Task creation can select an exact available environment revision without environment-management authority; version 1/2 graph seals remain unchanged.

- Introduce private, version-pinned Record analysis with typed descriptive statistics, explicit field/group filters, missing-value accounting, source snapshots and immutable method revisions. Preview and confirm inputs before a durable background job; recheck current Record access for execution, reports and downloads, reject stale previews, and preserve old results when rerunning a saved method.

- Add Aira analysis drafts and computed-result interpretations through Masterbrain with explicit consent, persisted single-attempt recovery, strict supported-operator validation and result-grounded numeric references. Preserve editable AI provenance in reports and methods; recheck sources after generation and retain authorized history with AI disabled. Add accessible unit-separated bar/line charts without replacing numeric tables.

- Add private Python/R analysis through the existing governed Compute Runner: exact Record snapshots, full code/environment/input/output/cost previews, explicit eligible approvers, private result downloads, cancellation receipts and saved-method reruns. Runners must advertise the analysis envelope before leasing; source and approval authority are rechecked during execution, outputs count toward storage quotas and never become Project-visible assets implicitly. This Compute path remains single-Protocol; the initial Project analysis path uses the built-in kernel.

- Extend Aira to draft editable advanced analysis code for an explicitly selected environment and interpret actual bounded JSON outputs with server-resolved result references. Keep separate consent, persisted single-attempt recovery, source/environment revalidation and inherited AI provenance; generation never executes or approves a job, and manual execution and method reruns remain available with AI disabled. Shared local/CI integration includes a synthetic model response followed by real approved container execution, not a claim of live model quality.

- Add explicit preview-confirm conversion of owned legacy Workflows into new Project definitions, with exact Protocol versions, reviewed directed edges and private immutable conversion receipts. Keep the original logic, execution path and Records unchanged; do not execute prose or start a Task during conversion.

- Add schema-v4 file bindings from fixed Record FileId fields and declared Compute output files into downstream Protocols. Seal exact sources, bytes and target references, retain source/target permission intersection across preview, download, export and reuse, and preserve prior graph digests. Files are not text or arbitrary URLs; array/object bindings remain future work.

### Fixed

- Declare and test bundled adapter compatibility with Gateway 0.2.0 while preserving 0.1.0 support. Local push and release checks now build the real SDK wheel and run the same offline container acceptance as hosted Gateway CI; version checks reject stale bundled declarations.

- Keep Python-only CI gates independent of frontend dependencies: the Node startup guard does not load YAML, while the dedicated configuration gate still validates every workflow. Pin the Compute Runner's Node runtime and regress the clean-install boundary.

- Allow the hosted browser gate enough bounded time for cold setup and both isolated AI capability modes; retain per-test timeouts so a successful second mode is not cancelled by the old 35-minute job limit.

- Add an explicit-backend legacy file metadata migration for previously stamped databases, preserving original file contents and paths and refusing to guess where existing files reside. Retain the verified backend default for compatibility with old application writers during rollback.

- Repair upgrades from early `0008` installations that lack the legacy Workflow table before research-task foreign keys are created. Preserve existing Workflow data and verify release identity against the canonical product version rather than a hard-coded first-release value.

- Correct the standalone Docker Protocol executor build tag to match the API default. Prevent implicit image pulls during save/import and report missing images or container startup failures with actionable draft-preserving guidance instead of only exit code 125. Do not print runner parameters or successful output into API logs.

- Align frontend CI with Node 22.12+ (22.x), the local tooling and production builder. All GitHub Node setup steps read `.node-version`; pre-push and CI guard against runtime/configuration drift, including the Node 20 `Promise.withResolvers` test failure. Ignore regenerable local pnpm stores.

- Browser selection helpers exclude closing dropdown menus even while their leave animation keeps them visible, preventing same-label options from changing the wrong Workflow input. Cover this with an isolated selector regression and explicit Project slot selection assertions.

- Run the shared local/CI browser gate with a real AI-enabled instance and a fresh AI-disabled instance for core deterministic research journeys. Preserve separate reports, assert the actual server capability, and stop on either failure instead of assuming every browser run has AI disabled.
- Search real filterable selectors during browser acceptance when long Protocol or method lists virtualize the requested option; fail promptly instead of waiting for an offscreen item without interacting with the search field.

- Share the same Project Protocol-ID lock across draft publication, ordinary uploads, imports and reuse. Keep the confirmed publication destination stable, refresh authorization and recheck its signed preview after package parsing, and preserve exact reviewed UTF-8 bytes, including CRLF, without exporting parser-generated caches. Normalize omitted disciplines and keywords to empty lists when updating an ordinary Protocol, avoiding writes of null to required columns.

- Open task Knowledge review links directly in Knowledge Notes and share accurate Evidence source labels between task and Knowledge views; published analysis and Action-output digests are displayed as SHA-256, not DataAsset version numbers.

- Render explicitly declared FileId inputs such as JSON and text files with the file control, normalize authorized attachment names for prefilled inline inputs, and retain exact extension validation without changing ordinary text fields. Narrow Record entry uses a full-width form and an on-demand field panel; attachment uploads and removals remain synchronized while the panel is closed. Reject stale upload/metadata results after replacement, preserve read-only controls and exact FileId on rename, and refresh filename caches without triggering field calculations for display-only metadata.

- Serialize Evidence review decisions so concurrent acceptance and rejection cannot overwrite a completed review.

- Use Knowledge's actual archived state when checking research sources, preventing Task reload failures after Knowledge adoption.

- Refresh database-generated DataAsset timestamps before returning status changes and new versions, preventing a saved update from failing while its response is serialized.

- Reject the reserved `input.json` input mount on both the API and Runner, preventing an attached file from replacing the approved parameter JSON during staging.

- Return explicit validation/conflict responses for invalid attachment formats and attempts to rename sealed analysis inputs; serialize renaming with confirmation to preserve immutable file receipts.

- Recheck exact source access when registering or reading Evidence and its derived Claims, Knowledge source links, reviews and result exports. Task membership does not reveal private Workflow analysis or controlled files; independently readable assets remain available, while complete sealed reports cannot silently omit restricted sources or retain an old digest after redaction.

- Protect outstanding automatic Compute reservations from manual budget release. Keep already funded Workflow jobs executable/resumable when their reservation fills the Task budget, without authorizing new unfunded cards; use consistent parent-before-job locking for Runner requests and cancellation.

- Normalize Record receipt dates and result-package UUIDs/dates before persisting Research Action/work-item/Run JSON, preserving exact decimal values and preventing completion from failing during database flush. Count dependency-blocked Actions as unfinished during human finalization.

- Exercise the real Compute container lifecycle in shared local pre-push and CI acceptance. Close staged input streams, preserve bounded tmpfs workspaces across helper containers, install immutable inputs with a narrowly privileged trusted helper, and read private outputs as the non-root execution user without granting capabilities to research code.

- Route built-in embeddings through published Masterbrain 0.12.0 with trusted usage context and strict model/dimension validation. Keep keyword indexing/search available with AI disabled or unavailable, preserve existing 1024-dimensional vectors, atomically replace resource indexes and exclude private/deleted content from public recommendations. Document migration rollback and the separate vector-backfill boundary; remove the API's direct production OpenAI SDK dependency.

- Share local pre-push and CI gates for instrument browser/native checks and real offline GitHub CLI verification. Add checksum-pinned workflow linting and Linux/macOS preflight regressions, test actual portable chmod operands, cover tooling/contract/identity changes, and make full mode execute every registered local gate. Keep pre-commit lightweight and desktop, hardware and release-only acceptance separate.

## [0.1.0] - 2026-09-11

First formal Community Edition release. See the [release overview and qualification boundaries](docs/en/releases/v0.1.0.md). The detailed entries below record the implementation stages, including limitations that were subsequently addressed within this release.

### Added

- Adopt native **Show all columns** and **Restore default columns** in the Renderer column picker, including protocol fields and submission metadata. Preserve per-user/per-Protocol preferences, constrain the narrow-screen picker and retain horizontal scrolling without changing export scope. Consume the published Renderer directly; no Platform-specific field traversal or Python package change is needed.

- Pin the published AIMD Core 2.16.0, Editor 1.12.0 and Renderer 2.13.0 in one shared workspace catalog, including stable figure ID validation/authoring and native Record column controls. Align all direct consumers, remove the temporary Renderer patch, and check dependency consistency during type checks.

- Join saved macOS application discovery, explicit code/process selection, separately acknowledged startup, window inspection, scoped survey and read-only review in one bilingual local terminal guide. Preserve original requests and stage-specific recovery without automatic retries, focus changes, model calls, installation or hardware qualification; include real signed-app/no-launch and opt-in owned-window acceptance.

- Add bilingual, AI-independent local survey review with numbered field selection, exact draft/output confirmation and retained review receipts. Add saved-state inspection for interrupted observations; history review and assembly no longer inspect current software or native helpers, while live execution retains target/runtime checks and separate authority.

- Record selected browser demonstration input events with private pre/post readbacks, exact action/success policies and distinct human-observation lineage; export through existing fixed workflows and reuse the same installed adapters and Instrument Job receipt recovery without AI. Include explicit visible-window confirmation, cancellation and failure rejection; owned offline HTML only, not desktop recording, vendor control or hardware qualification.

- Connect fixed browser-workflow and native-read adapter references to source-only Aira development with public SDK contracts, immutable independent tests and private example specifications. Verify real isolated fail/repair and same-request recovery, preserving separate control consent, exact text/Job readback, simulation-only declarations and no desktop or hardware authority during development.

- Connect separately reviewed macOS read definitions to installed adapters through a dedicated native read worker, reusing pinned runtime verification, bounded local IPC and Instrument Job receipt recovery. Add an owned source package, real-build/no-launch checks and opt-in graphical independent-install/API acceptance. No application launch, UI writes, screenshots, physical-stop claim or vendor qualification is granted.

- Connect reviewed installed Python adapters to fixed browser workflows through a byte-pinned local Node/dependency/Chromium process bridge, without another remote-control API. Include a source-included owned reference, bounded cancellable non-retrying I/O, independent-install reuse and actual Instrument Job/lost-receipt recovery with no browser replay. Preserve simulation, permission, activation and physical-stop boundaries.

- Add private, reviewed fixed workflows from fully successful interface exploration: validate complete event/step evidence, retain initial conditions, predeclared success and lineage, and reuse the existing deterministic backend without further model calls. Include stale-safe export/run previews, failure rejection and actual headless/API acceptance; no hardware authorization, managed GUI execution or simulation-boundary expansion.

- Add separately configured, fixed-operation HTTP JSON control for reviewed adapters, reusing pinned TLS, bounded responses and non-retrying I/O without broadening read-only configuration. Include a stateful loopback source package with exact Job correlation, independent completion/stop readback, fixed offline tests, independent installation reuse and actual Platform receipt-recovery acceptance; all equipment observations remain synthetic.

- Extend source-only Aira adapter development to fixed non-read-only command contracts with separate strict development consent, visible risk/effect/completion/stop review and durable authorization audit. Preserve all package safety requirements and independent runtime gates. Add an owned stateful control reference, independent fake-transport tests, actual isolated fail/repair acceptance, bilingual mobile review and API/local-browser coverage; simulation remains ineligible for real-equipment activation.

- Add read-only, exact-export inbox collection with pinned POSIX source identity, explicit producer completion/sample evidence, original byte hashes and bounded cancellable reads. Include a source-included CSV/receipt collector, fixed offline tests, optional Aira authoring inputs and bilingual guidance. Reuse governed installed execution and scoped draft DataAsset intake; actual API/storage tests verify original bytes and lost-receipt recovery without rereading the source. Vendor export-completion bridges and real-device qualification remain separate.

- Add a standalone, explicitly confirmed POSIX SDK bootstrap with exact official-release provenance checks, offline proof/root support, bounded wheel extraction, immutable-directory receipts and isolated named entry-point launch. It never starts drivers or changes existing runtime data. Include the bootstrap/attestation bundle in releases and gate official release installation with the real verifier; keep synthetic positive tests distinct from cryptographic and hardware acceptance.

- Add a private local browser guide for bounded adapter source development: byte-bound input previews, independent material/AI approval handoff, observed worker progress, cooperative pause, explicit interrupted-test reconciliation and verified draft/report downloads. Reuse the existing authoring coordinator, isolation and credential boundaries; refresh never starts work and saved tickets do not prove liveness. Cover real browser/API/database flow with synthetic provider/test outcomes separately from actual Docker tests.

- Add an authenticated loopback equipment setup guide with bilingual destination/pairing review, private local file selection, stale-safe installation previews, public-request handoff and durable inactive-installation recovery. Package its UI in the Gateway SDK and verify both built-wheel serving and real-API browser acceptance. The guide never starts drivers or grants hardware authority; POSIX-only, with independent source/installation/qualification approvals preserved.

- Add a shared equipment onboarding workspace with searchable authorized context, reloadable stage/tool links, guarded context switching and scoped installation/rehearsal history. Filter bookable resources before pagination and retain archived-equipment installation history; workflow navigation never grants installation, qualification or execution authority.

- Add a reusable fixed-operation Instrument HTTP GET/JSON backend with private origin/IP/authentication binding, verified TLS, bounded responses and cancellation without automatic retries. Include a source-included synthetic reader, loopback simulator, Aira authoring inputs, independent offline package tests and installed-driver/real-API result recovery acceptance; no vendor equipment qualification is implied.

- Add explicitly selected software-candidate reports, one-shot Aira recommendations and private local resolution to current signed application identity. Reuse scoped survey consent/history and reject invented candidates, evidence fields and paths; retain manual selection with AI disabled. Suggestions never start software or grant UI/equipment control.

- Add separately confirmed macOS application discovery in an explicit directory/depth, with private expiring previews, bounded metadata-only scans, visible exclusions/partial results and offline snapshots. Candidate paths feed current identity inspection; discovery never launches apps, reads UI, uploads a workstation inventory or grants equipment authority.

- Add Lab-private adapter reuse lookup with exact manufacturer/model filtering before pagination and per-combination firmware, software and runtime comparisons. Bilingual review distinguishes missing information, conflicts and package-supplied test claims without granting installation or device authority. Revoked versions are excluded by default; inspection reloads current source-review state and AI-disabled lookup remains available.

- Add separately confirmed startup for an explicitly selected macOS application: metadata-only inspection, expiring bundle/runtime-pinned previews, explicit initialization-risk acknowledgment, durable single-use launch intents, cross-workspace launch serialization and verified returned process identity. Offline receipt inspection never relaunches or infers current readiness. Startup is not sandboxed and does not grant UI/hardware authority; acceptance opens only the owned simulator, with real vendor qualification still pending.

- Add bounded native window-metadata inspection and explicit graphical-session diagnostics. Inactive/reported-locked sessions refuse AX operations and application startup without attempting unlock, wake or a permission change; existing role/focus checks remain authoritative. Native acceptance requires an operator-active graphical session instead of mistaking process startup for UI readiness.

- Connect Aira's finite-action exploration to the exact owned macOS simulator through a static local backend, preserving source/hardware authority separation, fresh native checks and report-only recovery. Shared API contracts and bilingual review panels distinguish native simulation from vendor control; actual API/PostgreSQL/AppKit acceptance independently verifies results, privacy and cancellation. Native actions remain development-only, not production equipment qualification.

- Add separately reviewed macOS native simulation actions with exact build-sealed owned-app identity, AX control/focus checks, durable intents, fresh readbacks and fail-closed uncertain results. A reviewable CLI template and independent actual AppKit tests cover fill/press/result verification without promoting read-only survey definitions or authorizing vendor/hardware control. Rebuild old native manifests; production GUI, visual control and real-instrument qualification remain open.

- Add a read-only macOS Accessibility backend for explicitly selected running instrument applications: private source/binary-pinned builds, bundle/process/window identity checks, bounded password/private-region masking, native survey/Aira review, offline read-only draft assembly and separately confirmed readbacks. Includes an owned AppKit simulator, native CLI, shared API validation, bilingual guidance and opt-in actual native acceptance; CI never grants Accessibility permissions. Native writes, app discovery/launch, visual control, production GUI integration and real-instrument qualification remain pending.

- Connect private interface surveys to separately confirmed one-shot Aira interpretation with scoped, immutable history, cancellation, strict observed-control references and capture-bound exports for local read-only draft assembly. Add bilingual narrow-screen review and AI-off history/export, migration 0057, shared contract tests and real synthetic browser/API acceptance. No software launch, action, installation or hardware authority is granted by analysis.

- Add bounded selected-browser interface surveys without handwritten control/state maps: independently confirmed one-time capture, browser-verified semantic locators, value-consent and composed-DOM privacy checks, private retained evidence and manual assembly into ordinary read-only drafts. Share the existing isolated browser lifecycle and a Node/API schema; pin the shared AJV catalog to the already-tested 8.12.0 and include its version in local previews for reproducible standalone validation. This local phase neither calls Aira nor installs, activates or qualifies equipment; native/visual and real-instrument acceptance remain open.

- Add separately authorized Aira interface exploration: a local confirmed policy fixes controls, literal actions and success checks; the model may only choose an approved index. Purpose-separated credentials, immutable bounded calls, fresh readbacks, private history and report-only recovery stop stale or uncertain runs without replay. Bilingual authorization/AI-off controls, shared Node/API schema and real API/Chromium synthetic acceptance accompany migration 0056. Live URLs remain observation-only; native/visual/production equipment integration and a real pilot remain pending.

- Add a local, preview-bound browser interface backend with exact semantic controls, state/readback checks, bounded private evidence and opt-in masked screenshots. Selected standalone simulation HTML supports supervised fill/click/read; live URLs are observation-only. The existing synthetic demo now uses this backend and preserves rehearsal compatibility. Added independent CLI/browser tests, pinned shared Playwright dependencies and Linux/macOS CI; this is not autonomous exploration, native desktop control, production Gateway execution or hardware qualification.

- Add separately authorized, bounded Aira adapter source development with fixed selected materials/contracts/tests, immutable model attempts, private source history and bilingual preview-confirm/cancellation controls. The POSIX local assistant builds actual source-included packages and iterates through digest-pinned offline Docker tests; lost responses reuse saved attempts/receipts and uncertain tests require explicit reconciliation. Passing client reports remain draft evidence, not source approval, installation or hardware qualification. Synthetic provider/API/container acceptance does not complete autonomous software exploration or real-equipment onboarding.

- Add bilingual Instrument file review inside Research Tasks: inspect delivery destination, original bytes and reported provenance, download through authenticated file access, select an accessible same-Project Record version, and preview-confirm an append-only sample association. Lost receipts retry the same write; stale previews require reconciliation. Permission-filtered Record search and paginated association history preserve private details and leave Record data unchanged. Includes narrow-screen layouts and synthetic installed-driver/API/storage/browser acceptance; real workstation qualification remains pending.

- Connect the POSIX Gateway runtime to scoped instrument-file intake: reviewed adapters return acquisition-time file digests, the runtime durably captures originals before completion, maintains the capture lease and resumes fixed-destination delivery after lost receipts without repeating acquisition or initializing the driver. Managed startup binds an explicit output root and the installed output declarations. Mismatched bytes, scope or asset receipts retain the journal; files remain draft assets pending user review. Verified with synthetic files, installed processes and actual API/storage integration, not real equipment; workstation qualification remains pending.

- Add scoped Instrument file-intake APIs with job-pinned Project destinations, immutable capture manifests, streamed checksum/size validation, serialized file quotas and idempotent draft ResearchFile/DataAsset registration. Physical completion no longer releases dependent Actions until delivery finalizes; cancellation and permission revocation remain effective. Explicit append-only Record-version/sample associations preserve Record contents, and instrument attachments cannot become inline content through blob deduplication. Lease capability negotiation blocks older Gateways from file-producing jobs. Automatic SDK delivery and the dedicated file-review UI remain separate follow-up work; synthetic API/storage acceptance is not hardware certification.

- Add a POSIX local raw-file capture SDK foundation with pinned selections, bounded private snapshots, acquisition provenance, process locking and crash recovery without instrument replay. API/SDK contracts are synchronized. This local library does not yet perform automatic runtime delivery or establish physical acceptance.

- Add separately confirmed Instrument active-version grants, exact command registration and per-job version pins across manual, Aira-approved and control-session execution. A verified POSIX local launcher requires independent startup consent, checks fresh driver-observed target identity, rejects stale/changed grants and preserves revoked-version stop/result recovery. Version switching and rollback require idle equipment and fresh authorization; bilingual controls separate installation, qualification, authorization and running state. Software tests use synthetic fixtures, not physical certification; native OS setup, autonomous integration and raw-file return remain pending.

- Add immutable, scope-limited Instrument qualification reports with independent observations, exact installation/command pins, expiry, permission-checked evidence references and preview-confirm revocation. The bilingual workbench separates simulation from real-equipment acceptance and reports invalidation without deleting history. Qualification records do not activate hardware; active-version authorization remains a separate confirmation.

- Add independent, short-lived Instrument installation grants pinned to paired Gateway, equipment revision, reviewed package, SDK, configuration and Python identity. The local installation manager uses a separate credential, keeps the runtime journal locked and reconciles durable inactive receipts without driver execution. API permissions, exact private downloads, expiry/revocation, audit history and bilingual preview-confirm controls remain separate from hardware qualification and activation.

- Add digest-bound, inactive POSIX installation snapshots for independently reviewed pure-Python Adapter Packages. Offline installation executes no driver or build scripts, preserves existing versions, shares the runtime journal lock and verifies retries against original wheel bytes. Local receipts do not grant Platform installation authorization, equipment qualification or activation.

- Add Lab-private Adapter Package import with byte-bound previews, immutable version deduplication, protected ResearchFile downloads and independently confirmed source approval/revocation history. The bilingual resource workbench distinguishes source review from installation or hardware qualification; no driver execution, installation or Gateway activation occurs during import or review.

- Add immutable, source-included Instrument Adapter Packages with exact payload/wheel integrity checks, offline inspection and a deterministic reference builder. Test drivers in a digest-pinned, network-disabled Docker sandbox with no host or device mounts, bounded resources and verified timeout cleanup. Package tests do not establish source trust, installation approval or hardware qualification.

- Guard Instrument Gateway startup and adapter installation with an exclusive local process lock. Preserve unconfirmed physical stops across restarts, and require a confirmed safe stop after execution exceptions before clearing failure receipts or allowing updates.

- Add single-use, ten-minute Instrument Gateway pairing with local credential generation, two-sided identity fingerprint review, preview-bound administrator confirmation, cancellation, recovery/status and scoped audit records. POSIX private credential files bind the runtime to the paired Platform; pairing never enables the Gateway or authorizes hardware. Windows ACL enrollment, package installation and equipment qualification remain separate work.
- Add a Lab/equipment-scoped GUI integration rehearsal workbench with manual JSON import/export, optional consent-gated Aira drafts, deterministic preview/confirmation, revision audit snapshots and an offline rehearsal CLI. Include a browser-driven synthetic reader and fail-closed observation checks. Rehearsal never installs drivers, opens real equipment software or grants physical control; native/visual Computer Use, installation and hardware qualification remain open in RFC #5.

- Added bilingual, executable first-Record practice templates through the existing editable Protocol creation flow, with synthetic example data and instructions for drafts, submission and revision; no AI dependency or automatic practice-data creation.

- Added fast function-level research-automation contract tests and machine-readable scenarios for CNT iteration, fermentation integration, protein-purification method evolution, and OT-2 governance. These fixtures are not complete API, Record-submission, or physical-laboratory acceptance.
- Added isolated PostgreSQL Research API/worker integration tests and a dedicated CI job, with change-scoped pre-push coverage for pause/resume, cancellation races, exhausted leases, access revocation, budget/deadline stops, AI-disabled human submissions, Evidence review, and final result packages.
- Added bounded Specialist Agent panels as governed advisory Tool Actions: Aira can propose two to four distinct Literature, Experiment Design, Data, or Research Critic perspectives for one shared question; every call uses the same digest-bound non-Restricted Research context, rejects invented source references, remains approval-gated and budget-metered, and returns structured advice to the ordinary Planner without gaining asset-write, execution, ordering, approval, code, or equipment authority. The manual Tool form now also renders search, DOI, Specialist, and future JSON contracts correctly instead of sending search arguments to every Tool.
- Added a draft-only Aira entry for bounded Instrument Control: the user fixes the booking and limits first; Aira can arrange only currently authorized commands into literal inputs and explicit transitions; Platform strictly parses and revalidates the result after model latency; and the output only fills the ordinary editable builder, with no Session, Job, approval, reservation, or device operation created until the user completes the existing deterministic preview-confirm flow. AI-disabled deployments retain the complete manual builder.
- Added bounded Instrument Control Sessions for reviewed multi-step equipment work: users can preview-confirm an acyclic sequence or deterministic result-guarded feedback loop on one approved booking, while Platform pins every command, Schema, Executor Binding, safety contract, literal input and transition; releases only one ordinary Instrument Job at a time; revalidates all execution boundaries between steps; pauses before every later high-risk command and on stale state or reached limits; and propagates stop, failure, lease and Task lifecycle events without automatically retrying physical operations.
- Added formal scientific replication evaluation: a replication Run compares its source's digest-bound finalized result with only validated Evidence from the current Run, preserves exact success criteria and effective Research Environment checks, requires a criterion-level human assessment before completion, optionally accepts an independently generated Reviewer Agent draft, and seals the final comparison into the immutable Result Package without making AI a dependency.
- Added pinned Instrument safety contracts for named hardware interlocks, local operator presence, and emergency-stop availability; the independently installed adapter now performs and attests a fresh preflight before every start, Platform revalidates and audits it, and high-risk command revisions fail closed unless both operator presence and emergency stop are required.
- Extended governed Executor Bindings across structured Human Work, exact Instrument Gateway commands, and version-pinned external-service providers, including least-privilege discovery, Task- or Action-time capture, action limits, preview-confirm stale checks, dispatch revalidation, and approval-gated legacy compatibility.
- Initialized the Airalogy Platform Community Edition repository layout.
- Added local-first development defaults for PostgreSQL, Redis, and MinIO through Docker Compose.
- Added public setup, contribution, security, backend, and frontend documentation.
- Added GitHub Actions workflows for backend smoke checks and frontend linting.
- Added end-to-end Airalogy Protocol Workflow support with persisted workflow state, backend `/workflow` and `/workflow/step` APIs, Masterbrain AIRA integration, protocol context assembly, and record-data injection for multi-protocol runs.
- Added a File Storage Bridge for stable FileId references, explicit `airalogy_files` storage mappings, external file registration, and resolver-based file access.
- Added scoped raw Record exports for Lab Owners and Project Owners/Managers, with snapshot-consistent background jobs, `.aira`, JSONL and single-Schema CSV formats, optional revision history, deduplicated attachments, immutable Lab audit events, seven-day downloads, in-app completion notifications, and export history/regeneration controls.
- Added a no-code Aira workflow in Protocol Editor: users can describe an experiment in natural language, generate and preview a structured Protocol, then discuss or refine it conversationally. Questions receive answers without changing files, while safe requested changes apply immediately with plain-language summaries, inline or side-by-side visual diffs, and undo controls; validation warnings and file deletions remain gated for review.
- Added a recommended “Write a Protocol with AI” creation method that opens the existing Aira drafting workflow directly in the current Lab and Project context.
- Added end-to-end release and deployment identity: runtime version reporting, Alembic revision visibility, immutable four-image release manifests, tag-triggered verified releases, persisted deployment history, an opaque deployment ID, and sanitized operator support bundles.
- Added an explicit trademark and customer-data boundary for public Community Edition distributions.
- Added a unified, Airalogy-branded bilingual VitePress documentation system for the public site and version-matched Single-Lab images, plus a deployment-aware in-product Help Center with role-relevant user, Lab administration, self-hosting, and managed-support entry points.
- Added durable Research Tasks and Runs with an in-product task, assigned-work, and approval workbench; versioned Research Environments; typed Protocol Actions; digest-bound `allow / ask / deny` policy gates; validated Record-form handoff and return; append-only provenance events; restart-safe Aira advancement; manual execution when AI is unavailable; and explicit human review of scientific outcomes.
- Added a governed Aira intent entry that turns a natural-language research question into an editable Research Task draft using only the caller's current authorized, executable capability catalog; Platform revalidates every selection before returning it, performs no write or execution, and preserves the complete manual preview-confirm path when AI is disabled.
- Added Knowledge Core and a private scoped Paper Library with DOI normalization, explicit no-DOI duplicate decisions, DOI/PDF/URL/BibTeX/RIS preview-confirm imports, content-hash storage without permission inheritance, real PDF and quota validation, full-text search, collections and Project links, BibTeX/RIS exports, reviewed Knowledge revisions and lineage-preserving Personal-to-Project/Project-to-Lab publishing, short-lived reauthorized file access with append-only audits, object-level Restricted access, and an optional read-only Scholar literature provider.
- Added governed Paper-to-Knowledge drafting: Aira receives only the current user's authorized Paper metadata, notes, and bounded locally extracted text, with Restricted processing explicitly confirmed and file reads appended to the access audit; Platform reauthorizes sources after generation and at preview-confirm, binds the exact source and original output to an expiring signed receipt, prevents generation replay, and saves editable Knowledge with durable provenance as Suggested in shared scopes or a private Draft in Personal scope; the complete manual path remains available when AI is disabled.
- Added revision-pinned reviewed Project/Lab Knowledge to Research Environments and Aira planning context, while excluding Restricted Knowledge from shared Task snapshots to preserve object-level access boundaries.
- Added revisioned Personal, Project, and Lab Research Logs with structured progress, meeting, reflection, blocker, and milestone entries; role-scoped publishing; preview-confirm editing; and an immutable aggregate timeline of real Record, Protocol, Knowledge, and Research Task events while preserving the existing Record heatmap, calendar, exports, and legacy links.
- Added versioned DataAssets, task-scoped Evidence quality review, revisioned evidence-linked scientific Claims, preview-confirm creation, provenance events, automatic validated Evidence from completed Record work items, and normalized scientific assets in the Research Result Package and Task workbench.
- Unified Aira and manual Run completion on one complete Research Result Package, sealed each human-finalized Run as an append-only SHA-256-verified snapshot, and added authorized in-product inspection plus portable JSON and bilingual Markdown exports while clearly marking legacy packages as unsealed.
- Added an explicit Action-output-to-Evidence promotion flow: users preview-confirm an exact completed structured result, Platform seals one append-only SHA-256-verified source snapshot, and the new Evidence remains pending human validation before it can support Claims, Knowledge, or Protocol improvements; the same snapshot is visible in result packages and works without AI.
- Added allowlisted and version-pinned digital Research Actions: schema-validated Tool Jobs execute through the retryable persistent worker with timeout and provenance, while typed Wait Events pause Runs until an authorized, preview-confirmed external signal satisfies the pinned payload contract; AI-disabled instances return safely to manual control.
- Added digital Action controls to the Research Task workbench for preview-confirm tool searches, external-result boundaries, contract-derived signal forms, result inspection, bilingual states, and direct user guidance.
- Added a Platform-governed Aira Action Planner that chooses among pinned Protocols, allowlisted versioned Tools, typed external Waits, and finishing a research path; AI proposals are schema-validated, digest-bound, approval-gated, auditable, and can operate on tool-only Research Tasks without misrepresenting tools as Protocols.
- Added bounded parallel Aira Tool frontiers: the planner may fan out two to four independent, version-pinned read-only searches, each branch retains its own policy and approval boundary, the workbench identifies the parallel branches, and replanning waits for every branch to settle instead of racing the first result.
- Added bounded Aira Tool dependency graphs: the planner may persist two to eight version-pinned read-only Tool nodes as an acyclic graph, Platform releases only roots and dependency-satisfied nodes, failed or rejected prerequisites deterministically skip descendants, the exact edges remain visible and enter the sealed result package, and replanning waits for the entire graph to settle.
- Added bounded mixed digital Action graphs: Aira may compose two to eight Tool, isolated Compute, and typed Wait nodes in one acyclic plan; every node retains its own policy, approval, budget, and executor boundary, completion callbacks release only dependency-ready work, and failures deterministically skip descendants before one graph-wide replan.
- Extended governed Action graphs to External Service Jobs: a planned service remains dependency-blocked without requesting a quote or creating an order approval, then revalidates the pinned contract, caller permission, request Schema, and budget only when every prerequisite completes; service failure and result receipt feed the same graph barrier, while failed prerequisites cancel untouched requests without external commitment.
- Extended governed Action graphs to pinned Protocol Runs: Aira may place a version-pinned method after digital, resource, instrument, or service prerequisites without assigning a person early; dependency release reuses the normal approval and Executor Binding checks, creates the Human Work Item only after approval, and a validated Record submission releases downstream graph work instead of racing a separate replan.
- Added generic structured Human Work as a first-class, version-pinned Research capability for observations, collection, coordination, and review that are not Protocol executions: Aira and users can create bounded typed submission contracts, dependency and approval gates prevent early assignment, exact DataAsset versions can be returned, an authorized reviewer must accept the result before validated Evidence and downstream Actions are released, and submission/change-request attention remains private and auditable when AI is disabled.
- Added governed data flow between dependent Aira Tool nodes: a downstream read-only Tool may bind declared arguments only from a direct parent's structured output path, Platform records source revision and digest receipts and revalidates the complete input Schema before approval or execution, invalid bindings fail closed, and a new optional DOI resolver enables a practical literature-search-to-metadata chain without importing private assets.
- Added versioned Lab Research autonomy policy: Owners and Managers preview-confirm bounded automatic read-only Tool, passive Wait Event, and isolated low-risk Compute rules; Assisted mode, physical work, people, resources, and external commitments remain approval-gated; each Research Environment pins the exact policy revision and every Action records its policy decision and reason.
- Added evidence-backed autonomy grants for exact Capability versions and executor boundaries: Platform derives deterministic evaluations from recent supervised Actions, requires five successes with no failure, uses Owner/Manager preview-confirm grants with expiry and immutable audits, pins grants into new Research Environments, and falls back to human confirmation unless policy, Executor Binding, and an unexpired matching grant all agree.
- Added idempotent Research Task accounting for provider-reported same-currency model charges: every eligible Aira call becomes an immutable actual-expense entry, exhausting the ceiling pauses the Run before the response can create another plan or Action, and missing or different-currency costs remain explicitly metered without invented prices or exchange rates.
- Added governed Sample semantics on the existing Lab Resource ledger: versioned resource definitions can opt into Sample behavior, a built-in template captures common scientific fields, users preview-confirm controlled derived/aliquot/split/pooled relationships, and the API locks exact revisions, enforces both-object access, rejects cross-Lab links, duplicate direct origins, self-links, and cycles, while preserving immutable reasons and keeping lineage separate from custody or inventory quantity changes.
- Added a derived Capability Registry over Project Protocols, allowlisted Tools, and Lab resource definitions; Research Task creation now explicitly selects and version-pins digital capabilities and captures initial executor bindings, while Aira and manual Tool Actions fail closed when a capability is outside the Research Environment or its pinned version is unavailable.
- Added Lab-governed, revisioned Executor Bindings for Protocol and Tool capabilities with Owner/Manager-only preview-confirm configuration, immutable audit snapshots, Project/autonomy/per-Run constraints, deterministic priority resolution, fail-closed denials, and narrowly scoped auto-approval for internal read-only Tools; active Runs retain their pinned executor policy.
- Added governed direct human Executor assignment for Protocol capabilities: Lab managers can choose the Task owner or a specific currently eligible Project member, the exact user is pinned in the Research Environment, and work-item activation fails closed if that person later leaves the Lab or loses Research execution access.
- Added revisioned Lab human Executor profiles with audited availability windows, concurrent-work capacity, skill level, verification, and qualification expiry; Protocol bindings can resolve a verified skill pool deterministically by current permission and normalized workload, pin the selected person and profile evidence into the Research Environment, and recheck skills, availability, capacity, and permission under lock before dispatch.
- Added a private Research attention inbox projected transactionally from work assignments and approval requests, with current-access rechecks, unread navigation, optional opt-in SMTP reminders, masked destinations, durable retry jobs, and visible delivery status that never blocks the authoritative in-product workflow.
- Added the governed Instrument Gateway configuration boundary: Lab managers can preview-confirm a Gateway, receive or rotate its high-entropy credential exactly once, and maintain revisioned equipment-command allowlists with pinned Resource revisions, bounded input/output JSON Schemas, explicit risk, mandatory device confirmation for medium/high risk, audit history, and immediate disable controls.
- Added end-to-end Instrument Job execution: users bind a version-pinned allowlisted command to an approved equipment booking through preview-confirm; the on-premises Gateway authenticates independently, pulls a signed short lease, confirms the device locally, heartbeats, and returns Schema-validated results. Lost leases, failures, pause/cancel, and explicit stop requests fail closed into human inspection without automatically retrying physical operations.
- Added governed Aira Instrument planning: the model sees only exact-version allowlisted commands backed by the requesting user's approved bookings, proposes a command ID plus Schema-bounded arguments, and cannot reach the Gateway until Platform re-resolves every command, resource, permission, booking, and risk pin under lock and a human approves the digest-bound Action.
- Added a bounded typed-result bridge from Tool, Instrument, Resource, and external Wait Actions back into both the next-action planner and the legacy AIRA Method, so replanning and conclusions can use real execution state without relabeling Action output as a Record or Protocol.
- Added a Lab-governed external research-service catalog with revisioned provider audits, immutable versioned request/result contracts, pricing and sample/logistics metadata, scoped management/use capabilities, and exact service-revision pinning in Research Environments; catalog selection is explicitly separate from ordering, spending, or sample transfer.
- Added governed External Service Job execution: users request only version-pinned services, provider or catalog quotes create digest-bound order approvals, approval reserves authoritative Task budget, sample custody appends immutable checkpoints, progress and failure stay auditable, and Schema-validated results link exact DataAsset versions, settle actual cost, and return typed results to Aira or deterministic manual control.
- Added governed Aira External Service planning: the model can draft only a Schema-valid request for an exact service pinned to the Research Environment, while both AI and manual paths share the same immutable quote, digest-bound order approval, budget, custody, fulfilment, and result state machine; selecting a service never places an order.
- Added Lab-governed, versioned Compute Environment contracts with immutable OCI image digests, explicit language, resource, network, Schema, software-manifest, risk, and cost boundaries; Research Tasks pin exact revisions without executing code or claiming an Aira path before an independent Compute Runner is available.
- Added Lab-governed Compute Runner identities with one-time high-entropy credentials, audited configuration and rotation, fail-closed isolation readiness reports, bounded concurrency, and explicit authorization for exact Compute Environment revisions; registering or binding a Runner still executes no code before the Compute Job lease lifecycle is enabled.
- Added approval-gated Compute Jobs with immutable environment and DataAsset-version inputs, source digests, signed short Runner leases, bounded input downloads, heartbeat/cancellation handling, Schema-validated typed results, measured usage, and deterministic Task-budget reservation and settlement; code never executes in the Platform API process.
- Added the independently supervised, zero-runtime-dependency reference Compute Runner: it revalidates signed immutable job contracts, streams only lease-authorized and checksum-verified inputs into size-bounded engine-managed tmpfs volumes, runs digest-pinned Python/R images as a restricted non-root process without host mounts, enforces exact preconfigured egress networks, journals uncertain outcomes for safe replay, and stops local execution before acknowledging cancellation or control loss.
- Added declared Compute output ingestion: output names, types, sizes, and destinations are fixed before approval; the isolated Runner measures, hashes, and streams only those files through its live lease; Platform atomically registers validated results as Project-visible draft DataAssets with exact Job and environment provenance, while incomplete uploads never receive logical file access.
- Added governed Aira Compute planning: the model sees only executable Task-pinned environment revisions and eligible current Project DataAsset versions, proposes bounded source, typed inputs, and declared outputs, and creates the same approval-gated Compute Job as the manual path; approvers can inspect the complete source and immutable impact before any Runner receives it.
- Added a standalone, runtime-dependency-free Instrument Gateway process and adapter SDK: the supervised local process rejects redirects and unsigned or stale envelopes, applies an independent exact-version adapter allowlist, journals its one active lease with owner-only permissions, safely stops on shutdown or control loss, recovers acknowledgements after crashes, and supports only locally installed adapter entry points; Gateway result, failure, and stop callbacks are idempotent for network-safe replay.
- Added Research resource requirements and governed Resource Reservation Actions: Tasks pin Lab resource-type revisions, users preview-confirm exact inventory quantities or equipment windows, Platform reuses the existing permissioned inventory and booking ledgers, stale availability and conflicts fail closed, pending equipment approval can be synchronized, releases are audited, and terminal Tasks return outstanding commitments automatically.
- Added resource-aware Aira planning: the model may request only a pinned resource type and exact quantity or equipment window, while Platform deterministically selects an authorized concrete candidate, always requires approval, revalidates availability under lock, and then writes through the authoritative inventory or booking ledger.
- Added resource-aware Aira replanning: the planner receives a bounded, permission-filtered live view of accessible inventory balances, units, expiry dates, equipment booking policy, and busy windows; an unavailable reservation becomes an audited planning constraint, and a repeated equivalent miss deterministically opens a typed `resource.available` Wait instead of looping or silently weakening requirements.
- Extended Aira's bounded Action dependency graph across governed physical prerequisites: Resource Reservation and Instrument Job nodes can now depend on or unlock Tool, Compute, Wait, and each other, while every released node retains its own permission, approval, live-resource, budget, and executor gates; physical completion, cancellation, and failure advance or skip descendants transactionally without prematurely replanning the Run.
- Added actual Research inventory consumption traceability: a validated Record can consume part or all of a Research Resource Reservation atomically through the authoritative inventory ledger, each use appends an immutable link to the exact Record revision, retries are idempotent, and the Task exposes the full consumption history and remaining quantity to users and subsequent Aira planning.
- Added hard Research Task operating limits with optional deadlines and currency-bound budget ceilings, an immutable reserve/release/expense/credit ledger, digest-bound preview-confirm writes, API-side execution gates, immediate pausing when a budget entry exhausts the ceiling, safe pausing at the next runtime boundary after any limit is reached, and explicit audited limit amendments that never restart a paused Run automatically.
- Added traceable subsequent Research Runs for retries, replications, and continuations: users preview-confirm a terminal source Run, Platform inherits its exact environment and records source/result digests, prior execution evidence stays immutable, Task-level limits remain active, and the workbench compares every Run and reviewed outcome.
- Added a governed Knowledge-to-Protocol flow: users preview an exact Knowledge revision and target Project before Aira generates an editable draft; final Protocol confirmation rechecks source access, scope, Project permission, and revision freshness, then atomically records immutable Knowledge-revision-to-Protocol-version provenance without exposing Restricted Knowledge to Protocol-only readers.
- Added the evidence-gated reverse flow from validated Record/DataAsset Evidence to editable Project Suggested Knowledge, with preview-bound source state, locked confirmation, immutable Evidence snapshots and revision lineage, a separate Knowledge review boundary, and a complete non-AI path.
- Added governed Protocol evolution from validated Task Evidence: version-pinned improvement proposals use preview-confirm creation, immutable source snapshots, combined research-approval and Protocol-update review, an explicit editable version draft, fail-closed base-version revalidation, and exact Evidence-to-proposal-to-new-Protocol-version lineage without mutating active Runs.
- Added Aira-assisted Protocol improvement drafting on top of the same governed flow: model calls run without an open database transaction, returned drafts are rebound to current Task/Protocol/Evidence state, signed one-hour receipts preserve tamper-evident model provenance, and users must still edit or preview, confirm, review, and create a normal new Protocol version.
- Added Aira-assisted scientific Claim drafting from validated Task Evidence: every selected source must receive an explicit support, contradiction, or context relation, source state is revalidated after generation and at confirmation, signed one-hour provenance is single-use, and the editable Suggested Claim still requires independent human review.
- Added an independent advisory Reviewer Agent over an exact Research Result context: a separately prompted deep model checks success criteria, supporting and contradicting Evidence, uncertainty, missing controls, failed attempts, risks, and reproducibility; referenced Evidence is validated, recommendations are immutable and context-bound, and only an authorized human can copy, edit, and confirm the final Task outcome.

### Changed

- Simplified the primary navigation to “Log”, while personal, Project and Lab pages retain scope-specific titles and ownership context.
- Unified responsive card-dialog sizing, scrolling and persistent failure feedback across Knowledge, Research and Log; repaired single-line DOI input sizing and added optional metadata editing with a manual fallback. Core workspace navigation now exposes the current module, Research Tasks prioritize the next step over action tools and reference details, and the home workbench uses compact empty states without duplicate primary Record actions.

- Unified top-level Platform pages on a shared semantic layout-width system: navigation and operational workspaces now use the same bounded 1920px canvas, while focused and reading surfaces can opt into narrower standard widths without page-specific shell CSS.
- Centralized Platform UI typography into shared semantic roles for titles, body copy, labels, metadata, status, metrics, and code; the browser, Naive UI, and UnoCSS now use one Chinese/English font stack, with core Home, Lab, Project, Protocol, and Record surfaces migrated to the shared system.
- Reworked the home page into a role- and work-state-aware task workbench that resumes real local Record drafts, starts the most recent Protocol directly, inherits recent Project context for Protocol creation, exposes management shortcuts only from actual memberships, and uses the shared bounded workspace canvas.
- Improved Record entry with visible device-local draft status, manual save feedback, required-field progress, first-error focus, a deterministic destination/resource submission preview, and explicit post-submit next steps.
- Made AI an explicit instance capability: provider-backed Aira entry points appear only when available, while AI-disabled instances retain the complete deterministic Protocol and Record experience without empty chat controls.
- Made SMS login an instance capability with provider auto-detection, strict explicit-enable validation, backend enforcement, a safe email-only frontend fallback, and a disabled-by-default Single-Lab profile without affecting other SMS verification purposes.
- Added an independent, fail-closed SMS signup policy with provider validation and a phone-first registration flow: the API verifies the code before collecting account details, issues a hashed, short-lived, single-use signup credential, and binds the verified phone to final account creation; unknown instance capability or provider outages never downgrade public signup to email, while Single-Lab keeps email registration without an SMS dependency by default.
- Simplified Protocol creation into recommended Aira/template paths and secondary reuse, Hub, `.aira`, ZIP, and from-scratch paths, preserving current or recent Project context.
- Reset public versioning and release history for the Community Edition initial release.
- Reorganized the public repository as a product monorepo with `apps/api`, `apps/web`, `apps/admin`, and shared `packages/*`.
- Renamed the persisted workflow domain model from `ResearchWorkflow` to `ProtocolWorkflow`, including the public initial schema table name `protocol_workflows`.
- Consolidated database setup into a single initial schema migration.
- Excluded generated API artifacts, local caches, logs, certificates, environment files, and database dump files from the public source tree.
- Updated Platform to `masterbrain==0.11.0` and the released `@airalogy/masterbrain-client` / `@airalogy/masterbrain-vue` packages. Protocol drafting now uses Masterbrain's single-file generation contract, while shared packages own AI edit contracts, risk handling, safe apply/undo logic, and Diff rendering instead of Platform maintaining duplicate intelligence and UI infrastructure.
- Updated `@airalogy/masterbrain-vue` to `0.2.0` and delegated its change status, review, Diff, file, and risk labels to the package's reactive built-in English/Chinese localization. Platform now passes only its active locale and retains product-specific Aira and modal-shell copy.
- Updated the API wrapper to `airalogy-engine==0.0.9`, replaced the floating Airalogy Engine image with the immutable official `0.16.0` multi-architecture digest for `linux/amd64` and `linux/arm64`, and made the isolated Protocol Executor image configurable and versioned with the Platform release.
- Replaced the withdrawn `numpy==2.4.0` build dependency with compatible patch release `2.4.6` in the API environment and isolated Protocol Executor.
- Raised the production Web build heap default to 6 GB after the complete application build exceeded the former 4 GB limit.

### Fixed

- Generate release database identity from literal Python migration ancestry, including unannotated declarations, instead of formatting-sensitive regular expressions. Reject ambiguous, missing or cyclic ancestry without importing migrations; retain strict runtime revision matching during installation and recovery.

- Serialize private interface evidence appends and share browser-close completion across concurrent callers. Preserve ordered hash links, selected input snapshots and exclusive files; a failed write blocks subsequent evidence instead of overwriting or reporting a false completion. Add deterministic concurrency and persistence-failure regression coverage.

- Make Linux SDK fixtures deterministic: drain HTTP request bodies before responding to prevent TCP resets from masking response-limit checks, and explicitly advance file timestamps in the injected mutation test. Keep production transport limits, redirect refusal, credential isolation and data hash checks unchanged.

- Fix mutually exclusive GitHub CLI provenance selectors in the Instrument SDK bootstrap. Retain exact certificate workflow/tag identity, source/signer commits, issuer and hosted-runner requirements; exercise the real CLI so argument errors cannot pass as unsigned-proof rejection.

- Prepare GitHub-hosted instrument CI with non-group-writable tool executables and exact-path Chromium AppArmor profiles. Preserve production integrity checks and Chromium sandboxing; do not change global namespace restrictions or local workstation settings.

- Wait for initial Gateway context loading before exposing the fallback adapter import form, preventing delayed responses from destroying an open import dialog or selected file. Cover the race with a deliberately held Gateway response in browser acceptance.

- Keep release smoke-test credentials, backups and runtime state outside the deployment archive; reject unexpected files and symbolic links before packaging. Gate the exact released images on account/permission acceptance, backup/restore and same-release upgrade/rollback rehearsals, and publish curated bilingual release notes.

- Require anonymous read access to all four immutable public container images before publishing the public GitHub Release; authenticated CI access alone is not sufficient.

- Update fresh-deployment acceptance to require AI off and no advertised models without a configured provider, replacing the obsolete expectation of three default models.

- Keep Record export dialogs within the shared responsive dialog layout: viewport gutters, a 760px width limit, scrollable content and an always-visible confirmation footer across Lab, Project and Protocol entry points.

- Recover plain JSON instrument completion receipts without loading or initializing the adapter, matching file-result recovery. Invalid completion records halt for reconciliation; acknowledged acquisitions are not repeated and receipt-only recovery cannot lease new work.

- Distinguish saved interface-survey analysis from generated adapter source in both languages; the review panel no longer labels an interpretation as a saved source draft.

- Preserve explicit browser-test selection when `pnpm e2e -- <spec>` forwards its separator; focused checks no longer silently expand into the full suite. Add isolated wrapper regression tests and run check-selection tests in browser CI.

- Prevent claimed Instrument installations from bypassing qualification through legacy Gateway/command enablement, another Gateway for the same equipment, task queueing or runtime lease/start endpoints. Revocation does not restore manual execution; unclaimed cancellation/expiry remains recoverable. Preserve stop/result reconciliation and explicitly disclose that managed qualification/activation is not yet available.
- Fix Instrument command creation previews being shadowed by the Gateway-ID route, with actual API and route-matching regression coverage.

- Keep started Instrument Jobs in `stop_requested` when failure receipts do not explicitly confirm a safe stop. Serialize Gateway leases with credential changes and serialize equipment delivery across Gateways, so expired bookings or a different controller cannot bypass unresolved physical work; local journals clear only after a terminal receipt.

- Made release metadata tests follow migration ancestry instead of a stale hard-coded database revision, added competing-head and current-repository coverage, and required these checks before pushing migration, deployment or release changes.
- Disabled Record revision until the report and its versioned Protocol finish loading, preventing early clicks from silently doing nothing; covered the slow-loading path in the real first-Record browser journey.
- Localized Knowledge navigation, personal/Lab/Project scopes, editing and publishing controls, and cross-module knowledge references in the Chinese interface; kept English UI labels and API identifiers unchanged.
- Localized the Chinese Research Log navigation, scope names, and entry actions while preserving the English labels.
- Fixed template metadata escaping and missing Protocol IDs, made template creation await completion, and clarified draft versus published state. Record forms now start with fields, retain validation feedback and linked server errors, and open the exact saved report after confirmation.
- Fixed local and Docker Protocol execution to honor the configured package directory. The legacy validator now combines AIMD fields with custom model refinements instead of silently skipping AIMD-only constraints; added real subprocess regression coverage.
- Fixed newly published Protocols committing successfully but returning a serialization error, and moved response preparation before commit. Human Work now generates stable field identifiers for any display language, keeping integration-oriented editing under Advanced settings.

- Fixed human-authored Knowledge, Claims, and Protocol improvement proposals failing provenance constraints; Knowledge revisions now return server-generated timestamps reliably.
- Improved researcher journeys: tablet/mobile home prioritizes ongoing work, loading does not invent onboarding tasks, My Log is directly reachable, manual Research Task creation separates optional limits/environment from required goals, and AI-disabled Tasks show actionable manual guidance. Record drafts have one save control, exclude empty forms from outstanding work, and report storage failures truthfully; failed Knowledge saves retain text with persistent retry guidance.
- Preserve Record field input immediately while batching only dependent calculations, so saving or leaving immediately after typing cannot omit the last edit.
- Recheck Task/Run state, current Research execution access, pinned Tool/Executor scope, approvals or unexpired autonomy grants, and budget/deadline limits immediately before Tool dispatch. Deferred work preserves its retry allowance; crashed final attempts settle into an explicit uncertain-outcome pause without repeating model calls; late callbacks cannot overwrite terminal states.
- Explicit resume restores the existing dependency frontier and wakes pending jobs without creating a competing Planner generation; completed parents cannot release downstream work while paused.
- Fetch server-generated Research update timestamps during async writes so successful Task/Action/Work Item transitions return valid responses; fix Knowledge Tool search to use the actual reviewed-state model and explicit Lab/Project scope.
- Reject Specialist advice as an Evidence source in both registration and review, including existing snapshots, and remove it from the source picker. Balance Specialist context across recent result categories and Knowledge, exposing omitted/truncated source counts in bilingual previews and model context.

- Revalidated evaluated autonomy grants when dependency-delayed digital Actions are actually released, so an expired or no-longer-matching grant falls back to a fresh human approval instead of reusing an earlier automatic decision.
- Fixed fresh PostgreSQL deployments failing before the research migrations could complete by widening Alembic's internal version column before the first descriptive revision ID exceeds its legacy 32-character limit.
- Updated independent runtime packaging workflows for the current pinned uv CLI: lockfiles are verified explicitly before building instead of passing the removed `build --locked` option, and release coverage now includes both runtime packages.
- Fixed narrow-screen typography collisions by keeping the global fallback line height proportional, moving the public landing page and showcase cards onto the shared semantic type system, and delaying its two-column composition until sufficient width is available.
- Made Protocol list rows responsive so long titles, ownership context, secondary creation metadata, metrics, and actions retain a stable visual hierarchy and wrap cleanly on narrow screens instead of compressing into one overflowing line; aggregated lists now retain the non-sensitive star and reuse metrics while record actions remain permission-gated.
- Fixed browsers retaining an unrelated cached site icon instead of the Airalogy favicon.
- Added the owning Lab and Project path to aggregated Protocol lists so “My Protocols” and profile views retain their workspace context.
- Fixed Protocol, Project, Lab, and Group descriptions showing a non-functional “Read more” action when the full text already fit within the three-line preview.
- Fixed the AI Protocol review Diff editor collapsing into a thin strip, and reorganized the Aira sidebar guidance into a clearer assistant card.
- Fixed the Protocol Editor's post-generation handoff opening the Aira conversation pane at the generic narrow sidebar width instead of its intended readable width.
- Fixed the Lab resource library failing to render on first client-side navigation because its modal roots were incompatible with route transitions.
- Fixed the Record diary submission heatmap failing to finish rendering and leaving its loading indicator visible.
- Kept the isolated Protocol executor's Airalogy dependency aligned with the backend to prevent `.aira` imports from failing when executor modules change.
- Fixed Record export snapshots on non-UTC API hosts and preserved requested filenames on MinIO and OSS presigned downloads.
