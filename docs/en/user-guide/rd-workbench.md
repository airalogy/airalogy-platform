# Coordinate R&D in a Project

Open **Project → Issues** to create requirements, tasks, issues and milestones. A Protocol, automated Run or AI service is not required. Protocols remain a prominent Project entry and can be linked when repeatable execution is useful.

Under **Organization management → Members**, owners and authorized administrators can set an organization display name. A member can have a different name in each organization. Team activities use the name in the organization that owns the resource. Clearing it restores the personal display name, or the username if that is blank. Only the author can see a personal note.

On a multi-organization site, the personal profile defaults to the personal display name. Following a link from the team directory or issue activity keeps the source organization for viewers who belong to it. Select a name in the activity to check the @username. Renaming someone does not transfer authorship or change permissions.

Participants, assignees and collaborators share the project directory. Saving a selected member reuses or creates a person. You can also register a name first and have an administrator link the account later. Renaming a member preserves assignments and names in past meetings. See [project meetings](./project-meetings.md).

Drag a board card to another status column or use its Move to menu. Moving to Blocked requires a blocker. Completing work requires acceptance conditions and completed dependencies. The change appears in the item history.

## Start with a concrete goal

For a glasses prototype, create a work item such as “Verify the first optical prototype.” Define the goal and completion conditions, optionally assign a responsible person and collaborators, and enter priority and planned dates. Let the team determine scientific thresholds; the platform does not invent acceptance criteria.

Split design, procurement, firmware and testing into separate work items with dependencies. List, board and planning timeline read the same task identity and state. The home assignment inbox opens unfinished assigned work directly.

Create a project design document from an item, or link existing documents, Protocols, Records, materials, analyses and research executions. Document, Protocol and Record links pin exact versions. Document and Protocol evidence can be inspected as the linked snapshot. Edit the ordinary asset through its original entry point.

Creating a design document saves that document first; saving the work item establishes the association. If linking fails, the document is still available in Project Documents.

## State, testing and acceptance are separate

Work states are pending, in progress, on hold, blocked, in review, done and cancelled. Use On hold when work can wait. Provide a reason to block, submit for review or cancel an item. Completing work requires stated completion conditions and completed prerequisites. Reopen completed dependents before reopening a prerequisite.

A test result is separately passed, failed or inconclusive and requires evidence, reasoning and actual occurrence time. Business acceptance is an explicit authorized action with its own outcome and evidence. Marking work done creates neither a passing test nor acceptance. Item counts are not project completion percentages.

The planning timeline shows entered start/end dates only. It does not infer duration. User-entered actual occurrence time and server-recorded entry time remain separate.

## Discussion and decisions

Contributors can add discussion, progress, test results and proposed decisions. Project approvers can adopt decisions and record business acceptance. Activities retain their author and recorded time and cannot be edited or deleted. A new decision can supersede an earlier one without erasing it; replacing an adopted decision requires another authorized adoption.

Project Log projects creation, state transitions, progress, decisions, tests and acceptance from the authoritative events and links back to work. Text-only edits and ordinary discussion are not presented as progress.

## Saving, concurrent work and permissions

Successful saves identify the Project and revision. Stale updates fail without discarding local input. Inspect the current server version and explicitly compare/merge before saving again. Browser recovery can preserve unfinished input on the same device; it is not a server save or cross-device synchronization.

Work uses existing Project permissions. Public visibility does not expose work, discussion or work log events to nonmembers. Read-only members cannot write. Assignment never grants project membership. Only authorized same-project evidence can be linked; personal or other-scope assets require explicit publication first. Reads recheck current source permissions and redact unavailable references.

## Delivery boundary

This guide covers work items, assignments, planned Protocols and the project Gantt chart. Time sheets, resource scheduling, cost accounting, BD synchronization, shared identity and autonomous coding agents are separate follow-ups. Validate task granularity and review habits with the real team before expanding those areas.

## Daily navigation

Open Issues directly from a Home project card, or create an item from Project overview. A title is enough to create a pending item; add owners, dates and evidence later. The drawer footer keeps the save action and persistence state visible. Missing required fields receive specific feedback and focus.

The first visit shows unfinished issues, most recently updated first. On-hold items are folded at the bottom of the list. Filter by On hold to see them directly. Clear filters to see all states.

Your browser remembers the view, status, assignee, personal filter, sort and date range for each account and project. Searches are temporary. Select Newest first and Last 7 days to review recent additions. Choose Least recently updated to spot issues that may need attention. Date filters use local calendar days and include both endpoints. Hover over a timestamp for both exact times.

The item drawer has three tabs for details, follow-up and links. The footer’s **Follow up** button focuses the editor. Switching tabs preserves your draft. Save or cancel edits to item details before posting.

In **Follow up**, use **Comment** to ask a question or reply and **Report progress** to describe work and link deliverables. **More** offers rescheduling, decisions, test results and, for approvers, business acceptance. Decisions, tests and acceptance require an outcome, reasoning and linked evidence. Tests and acceptance also need the actual time. The timeline shows the newest entries first. Expand a revision to inspect the item at that point.

Only creation, status changes, progress, decisions, tests and acceptance count in the research log, heatmap and Aira review.

Choose the completion action to close eligible work immediately. To include a note, type it first, then choose completion and confirm. Undo is available for nine seconds. It records a new transition and checks the revision so it cannot overwrite a colleague’s changes.

## Organization research overview

On a single-organization instance, open Projects → Research overview, or use the Research overview link beside All projects on Home. Existing bookmarks under Organization management open the same page. On a multi-organization instance, open the relevant organization and select Research overview beside Projects.

The overview shows project owners, blockers, recorded next steps and the next open milestone. Blocked projects appear first. Milestones use the earliest planned end date, falling back to the planned start date. Overdue open milestones remain visible. Follow a link to open the original work item.

Select a day on the 90-day heatmap to see its project activities and sources in your browser time zone. Select it again to return to recent activity. Organization owners and managers can use this page. Source permissions still apply to meetings, records and other research assets.

## From a plan to a Record

Create a work item from the project overview. Start with a title, leave uncertain dates or the owner open, and use **More settings** for priority and acceptance conditions. Contributors can claim unassigned work in the editor and save the assignment. Reassigning an item preserves its history.

Select a published version under **Planned Protocol** and save, or use **Schedule project work** on the Protocol detail page. On the day of the experiment, open Recording from the item. Aira is available there. Submission returns to the work item with a link to its Record. Two items using the same Protocol retain separate Records. Copying an item carries its goal, method and acceptance criteria into a new plan.

Describe an open question in **Next step**, choose a common action, link a pending project item, or create a follow-up. Use prerequisites to express scheduling dependencies.

## Schedule, assignments and purchasing

Open the Gantt chart from the project overview or Issues. The left column keeps titles and dates visible while you pan the timeline. Select a title or marker to open an issue.

- Bars show date ranges. A diamond marks a due date without a start, and a circle with a dashed line marks a start without a due date. Only issues with neither date appear below the chart.
- Drag a marker to move its existing date. Pull the left grip of a deadline to add a start, or the right grip of a start marker to add a due date. Opening the chart leaves unknown dates blank.
- Purple diamonds mark milestones. Overdue work appears in red until completed or cancelled.

Drag the empty grid to pan the timeline. Drag the middle of a bar to move both dates, the left grip to change the start or the right grip to change the due date. The chart shows a preview while you drag. You can adjust the same item again or enter dates in the form. Select **Confirm schedule** below the chart to save. Review affected successors. Only the selected item moves unless you opt in to shifting successors. Cancel discards the proposal. Select a connector on the chart followed by a successor, or edit prerequisites in the form.

Open an item to see its prerequisites and the work that depends on it. Follow pending links from a meeting or your to-dos. Completing all prerequisites updates the indicator and preserves the status and dates of each successor.

Switch to **Dependencies** in project work to see links even without dates. Arrows point from prerequisites to dependent items. Find an item by number or title or select its card to highlight direct and indirect links. An item reached by several paths counts once. **Focus on this chain** keeps the selected item, its prerequisites and its successors. Parallel items that only share a prerequisite are excluded. **Show all** restores the filtered view.

Dashed outlines distinguish accessible items outside the current date, state or assignee filters. Personal to-dos link to pending prerequisites and the open items directly affected by your work.

The people view groups work owned or supported by each person in this project. Open an item to claim it or change its owner. In organization inventory, members can request an item and quantity, claim a request, and mark it ordered and received. Enter inventory receipts or financial payments separately when needed.

## Drafts and review

Recording saves to the browser first. **Draft synced** confirms a server copy under the same account; the home page can resume it on another device. Keep the browser data while offline and retry saving after reconnecting. Simultaneous changes on two devices are preserved as separate drafts. Reviewers open the Record revision attached to the submitted work. New edits enter review when submitted again.

## Ask Aira about a project

After importing papers in Literature, ask “How does this measurement drift compare with earlier findings?” Aira chooses among accessible Records, analysis results, protocols, documents, papers and reviewed knowledge. Expand sources to check the evidence. PDF excerpts cover only part of a paper. Abstracts and metadata are labelled separately. Add an abstract for scans without searchable text.

- Choose **Project sources** in the workspace to select a project. Within a project, queries default to that project and accessible shared organization resources.
- Type `@` to include specific sources, including eligible personal material or a source from another project in the same organization. Relevant content is sent to the configured AI service.
- Type `/` to narrow the search, for example `/papers measurement drift` or `/documents calibration`. Pinned sources remain available. If your organization has configured external literature search, use `/external` with public keywords only.

With organization AI enabled, open **Aira** in a project. Ask “Which project documents changed recently?” to see the documents you can access, with the latest updates first. Select a title to read the document. If there are more than 12 documents, use the link to open the full list.

You can also ask what changed since the last weekly meeting, which work is still blocked, or which experimental Record matches a date and description. Follow the numbered sources to inspect original work, meetings or exact Record versions. Recorded commitments and Aira's suggestions are distinguished.

Dates use your browser time zone. Meeting occurrence, actual test time and Record submission are distinct. Narrow ambiguous results by meeting title, date or keyword. Reopening a conversation checks the project's current permissions and access to its original evidence. Writers can select **Draft meeting** in a new conversation and review the proposal before saving.
