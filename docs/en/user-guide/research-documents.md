# Research notes and original materials

Project **Overview** opens recent research notes. Choose **New document** to start blank or use a built-in or custom template. In a Project, **Use an existing Protocol** also copies an exact method version from this entry. A shared Protocol is not required. The home workbench links directly to your recent notes.

## Write, save and revisit

Airalogy Markdown (AIMD) supports plain text and familiar Markdown syntax. Visual and Source edit the same document.

- **Import text** accepts `.md` or `.aimd`. Download the body as `.aimd`. Field examples such as <code v-pre>{{var|x}}</code> in Markdown become inline code. Use an AIMD file or insert fields in the editor to make them fillable.
- **Upload files** preserves original filenames, formats and bytes. To keep the original and edit its contents, upload it to Materials and create a document from the extracted text.
- **Legacy documents** retain the original reading format. Saving an edit, copying or restoring Markdown creates new AIMD content. Prior revisions and submissions stay unchanged.

Add fields when useful; you can leave prose, syntax and field values unfinished while saving. **Saved** only confirms persistence, not scientific or schema validation. The server retains revisions. Restoring a revision creates a new revision. Concurrent edits are rejected instead of overwriting another saved version.

Research notes also appear in the Log timeline: both views reference the same entry. Existing Log and Knowledge content is not converted or reinterpreted. Use **Tags** and **Collection** for lightweight organization; they do not change permissions.

## Add a Gantt chart

Switch a document to source mode, paste this example, and switch back to visual mode. The `after examples` dependency starts the feature review when the team finishes collecting examples.

```mermaid
gantt
    title Product roadmap
    dateFormat YYYY-MM-DD
    axisFormat %m/%d
    tickInterval 1day
    todayMarker off
    section Planning
    Collect examples :done, examples, 2026-12-25, 4d
    Review features :review, after examples, 3d
    section Milestones
    Team review :milestone, 2026-12-31, 0d
```

The chart uses dates and dependencies written in the document. Project work item changes do not update it automatically. Each saved version draws its own chart from the source in that version. The `todayMarker off` line hides the moving current date marker.

Visual editing displays the diagram by default. Select **Edit diagram** above a diagram to edit its Mermaid source with a live preview.

On narrow screens, select **Actual size** to scroll across the chart. Download an SVG or PNG for readers without Mermaid support. An exported `.aimd` file keeps the editable code block.

## Record one experiment

Keep intended parameters in the plan and enter measurements in the relevant fields. Record actual operations and deviations in the corresponding sections. Adding a field does not turn a note into a shared Protocol. Changing definitions with existing values requires review. Removing fields retains their saved values until explicitly removed through **Review saved values**; history remains available.

**Validate** checks the saved definition and values. **Submit result** previews and seals a version containing the exact prose, field definitions, values and attachment checksums. Failed validation creates no result. This result belongs to the document; it is not a legacy Protocol-bound Record and does not appear automatically in Protocol Record analyses. Editing afterward creates a working revision without rewriting submitted evidence. **Repeat this experiment** copies the definition and provenance without measurements, signatures or attachments.

The initial declarative contract supports text, integers, numbers, booleans, dates, datetimes, optional values, scalar choices and tables with supported field constraints. Types needing Python, file/resource resolution, collectors or assigners remain in the ordinary Protocol runtime. Opening a note does not execute these capabilities.

## Archive existing material

Open **Materials** and upload original photographs, PDFs, tables or instrument files. Add a source note and, if known, a historical date. This date is separate from the upload timestamp. Supported PDFs and images have a safe preview; other formats remain downloadable. Associate materials with a note using **Attach material**.

Text PDFs and UTF-8 text files can be extracted, reviewed and used to create a new note with the original attached. This is deterministic text extraction, not OCR. Handwritten or scanned-only materials remain available for manual transcription. No extracted value is automatically submitted as a measurement.

Uploading a CSV here archives a file. It does **not** import Records. Use the existing Protocol CSV template/import operation to create Records; invalid imports still create zero Records.

## Export, restore and reuse

**Export document** downloads a versioned ZIP with the current AIMD, field values and attachment bytes/checksums. **Restore a document archive** checks integrity and previews the destination before creating an independent working document. It preserves current content, not the authority of prior approvals or submitted evidence. The original document's revision history remains on the source platform. Archive size is limited to 64 MiB; larger originals can be downloaded individually.

**Derive an asset** lets you review prose before creating a Knowledge draft or a downloadable Protocol draft package. Enter intended reusable defaults explicitly and remove private observations from the proposed method. Measured field values and attachments are excluded. The source revision is retained privately. Knowledge review and Protocol publication continue through their existing interfaces.

## Visibility and limits

Personal notes are private. Project and Lab notes use existing member permissions; a public Project does not expose notes or materials. Only the author can revise a note. Attachments must have the same audience, with every read and export checked again. A copy does not grant access to an original file.

The initial implementation does not include OCR, handwriting recognition, real-time collaboration, automatic cross-Lab sharing or full downstream analysis of document results. Core writing, material archiving and submission work without AI. See [RFC #21](https://github.com/airalogy/platform/issues/21) for the follow-up phases.

## Document templates

Use the single **New document** entry to start blank or select an experiment, meeting or research-progress template. Preview the content and destination before creating an independent document. In a Project, the existing Protocol source picker is available inside this dialog. A template is a starting point, not a requirement to publish a Protocol.

The **Document templates** tab supports custom starters. Use **Save as template** on an existing document, or **New template** in the library. Edit the name, purpose, headings, instructions and field definitions in visual or source mode, select Personal, Project or Lab scope, then preview and confirm. Filled field values, attachment reference lists and submission authority are never carried over. Review the prose yourself and remove specific observations and private links. Author intended parameter defaults explicitly in AIMD, for example:

```text
{{var|temperature: float = 25, ge=0, le=100}}
```

The server validates these defaults and leaves unanswered result fields blank.

Personal templates are private. Project and Lab templates are restricted to authorized members, including in public Projects. Creation uses existing document write permissions: Project member capabilities, and Lab Owner/Manager or explicitly granted Lab Log publishing capability. Authors and scope managers can revise, archive and restore templates. Readers may use a template in a destination where they can create documents. Every read, copy and use rechecks current access.

**Copy to a scope** creates a separate reviewed template without moving the source or widening document/file permissions. Template edits create revisions; existing documents retain their selected version and content. Stale selections require a new preview. Archiving prevents future use while preserving documents; archived templates can be restored.

## Audience and chronological browsing

Open **Documents** in the sidebar to see **All visible**. Each result shows where it is stored. Select **Personal** for your private notes or **Organization** (**Lab** in multi-lab mode) for shared documents in that space. Select **Project** to search and choose one or more projects. Clear the selection to see all accessible projects. Search, sorting and the calendar follow the selected view.

**New document** saves one copy. In **All visible**, the destination defaults to your personal space. In an all-project or multi-project view, select one writable project first. When viewing a single location, new documents use that location. Check the destination and audience in the dialog before creating a document.

Personal documents are private. Project documents are visible to authorized Project members and the Lab Owner/Managers; Lab documents are visible to Lab members. The initial title and content are visible to this audience. Edits stay private until you choose Done editing. A public Project does not make these documents public.

For Project and Lab documents and submitted personal documents, the first change starts one private working copy per author and document. Attachments use existing file references. Reopen the editor after leaving or refreshing to resume. The copy expires 30 days after the last change. Viewing it does not extend the deadline.

Use **Exit editing** to return without changes. Confirm **Cancel editing** to discard the copy immediately and leave the shared document and history untouched. **Done editing** saves one revision and clears the copy. Submitted snapshots stay unchanged. Unsubmitted personal documents continue to autosave directly without this expiry.

Set **Record date** to when the experiment, meeting or research happened, including historical work. Editing prose changes **Updated**, not the record date. Date filters and day headings use your device's timezone, including daylight-saving boundaries. **Recently updated** helps resume work; **By record date** groups notes chronologically. **Browse calendar** shows matching document counts for the selected month and current search/type. Choosing a day applies a date filter; **Clear dates** returns to the wider list.

In the document center, select the project name or **Open in project documents** to open that document in its project. Issue updates keep the revision linked at the time. Choose **Open latest in project documents** in the preview to see subsequent changes. Use your browser’s Back button to return to the issue or filtered list.

Select a document to read its prose, saved fields and attachments. The document fills the reading area and scrolls with the page. **Done editing** saves your changes and returns to the document. **Back to list** restores the browsing context. **Previous document / Next document** continue across list pages using the same scope, search and date filters. **Edit document** opens the existing editor with its normal autosave and unsaved-change protection. Returning preserves the browsing context; if an edit moves the document outside the current filter, the list explains that instead of silently changing the filter. Browsing does not write or submit data. The Log timeline references the same document and occurrence time.

## Focused writing and optional actions

New documents start with common templates; **Browse more templates** exposes shared templates and the Project's Protocol sources. Recently used custom templates store only identifiers per account on this browser; every opening re-fetches their current content and permissions. Record date defaults to today and can be expanded for historical entries.

Writing emphasizes the title and body with visible autosave status, retry on failure and unsaved-change protection. Visual mode uses the SDK's input insertion controls; source mode retains field insertion assistance. **Details** contains tags, collections, attachments and provenance. **More** groups history, submitted results, reuse and file actions. Ordinary writing requires no submission. Expand **Check and submit experiment results** when a fixed result snapshot is needed; validation, preview, confirmation and immutability remain enforced.

Lists emphasize content, search and sorting. **Filters** contains type, dates and calendar navigation. Active conditions remain visible with a clear action even when collapsed. Reading retains scope, filters and return context.

The home workbench retains real task priority and compares the latest document with the latest local Record draft to offer the relevant continuation. Recent documents open directly in the editor. Project overview emphasizes recent content and creation; its Documents tab and new-document action retain the current Project scope.

Open **Document templates** at the top of the document center to manage templates. Choose a single writable location to import an archive beside **New document**. Inside a project, **More** still contains templates and archive import. Empty spaces show a getting-started prompt; populated lists group search, sort and filters in one toolbar. A search with no matches offers to clear the search and filters without creating documents or changing scope.

Use the header **New → New document** shortcut from any workspace. From a Project, Lab or an existing document, it opens the same template dialog in that explicit scope after checking write access. From Home or other global pages, it starts in private personal storage; having only one Lab does not make personal writing shared. Review the destination and audience before creating. The workspace navigation menu opens existing content; New creates content. Project and Lab creation sit below the everyday content actions.

## Write a research note with Aira

In **Ask Aira**, selecting a suggested question sends it immediately with the references you selected. Other text in the input stays there. Aira chooses the relevant sections or the whole document. To request full coverage, ask “Read the entire document and check the dates for consistency.” Expand the reading details or citations below the answer to jump to a section. Aira uses earlier findings for follow-ups and reads more when needed. To check everything again, ask “Please reread the entire document.” Select the information icon near the input for details on reading and data use.

Select **Start research** in a new workspace or project chat. Type your question in the same input. The instruction above it will be sent with the question. Select × to remove the instruction and keep your text. Send the question when ready and continue in the same chat.

Ask “Turn this discussion into a report with references” or select **Turn into document**. To trim the conversation first, select the adjustments icon beside the shortcut. In project chat, use `@` to select sources or ask “Include last month’s experimental records.” Meeting-linked conversations use the minutes workflow.

Expand the draft to read the full text and check the numbered sources. Paraphrases from earlier answers are labeled. Use the paperclip above the input to add sources, one per line in the format “title, DOI or URL | excerpt”. Links serve as references only. Selected content goes to the configured AI service.

Type “Expand the third section” or “Translate it into English” in the same chat. You can also edit the text, copy the draft or switch back to the previous version. Select × on the draft chip to pause revisions and resume ordinary chat.

Once you see **Autosaved · Only you**, you can close the panel or refresh the page. Reopen the conversation to continue. For drafts without a conversation, select **Resume draft** in the original workspace or project. Expand the save status to check the expiration date and version history. **Restore** makes the earlier content the current version without calling the model again.

Drafts expire 30 days after the last edit. Opening a draft does not extend its lifetime. To keep or share the work, select **Save as document**, check the destination and audience, then confirm.

Select **Save as document**, choose your personal space or a writable project and check who will see the contents and references. Select **Confirm save** to create the document. Follow the link in the conversation to read it, or open the editor for more extensive changes.

For an existing document, select **Ask Aira** in the reader or **Write with Aira** in the editor. You can add references in the chat. To include the results, select **Preview addition**, review the text and select **Add to draft**. Changes to shared documents become visible to others when you finish editing. If the document changed, reload it and preview again. Draft generation requires Aira in the current scope.

## Aira Canvas

Open a document or Protocol draft from its chat card with **Open canvas**. The Protocol generator also opens the canvas. On a phone, switch between **Text** and **Aira**. Select a passage before asking for a revision to limit the change. Review the proposed text, accept or reject it, or undo it before making another edit.

**Polish** and **Shorten** propose edits to the selection or, if nothing is selected, the entire draft. **Check evidence** only discusses the text. Try “Remove the Field observations section” to review a section and its inline citations before removal. Accepting changes updates the private draft and leaves the other sections and separate source list intact. Ask “Did you apply it?” to check the edit status in this conversation.

To revise a section without selecting text first, try “Rewrite just the ‘Follow-up’ section as two tasks. Keep the names and times.” Review the original section and the proposed wording before accepting. If the heading is missing or appears more than once, select the text instead.

**Versions** lets you compare an earlier private draft with the current one before restoring it. Returning to chat keeps the autosaved text. Close the page only after it shows **Autosaved**. Unaccepted suggestions are temporary. Private drafts expire after 30 days without edits.

For a document, choose **Save as document** and confirm its destination and audience. For a Protocol, review the static checks and choose **Open editor** to continue with an unpublished draft.

## Write with Aira

Open a document you can edit and choose **Write with Aira**. On desktop you can write alongside the conversation. On a phone, close the panel to return to your text. Select a passage and check the target above the message box. Clear it with × to work on the entire document. If the editor cannot identify your selection, select it again in source mode.

Ask a question or try “Shorten this paragraph and keep the original meaning.” Review the prompt before sending. Small, explicit edits can apply directly to personal drafts. Review the differences before applying shared document changes, larger rewrites or changes to numbers. The editor uses existing autosave and revision history. Undo a recent change from the conversation. If the text changed in the meantime, review the current version and ask again.

Sending a prompt shares relevant text and recent messages with the configured model provider. Follow your organization's data rules. Conversation history lasts for this editing session. Edit linked meeting notes from the meeting page.

## Write a work report

Open **Work → Reports** for a weekly report, monthly report or custom work summary. Weekly and monthly reports start with the current period. Select **Change dates or filters** to change the period or project. Recent reports opens the original personal progress documents in the **Work reports** and **工作报告** collections. Changing the collection or document type may remove a report from this view. You can still find the document in **Documents**.

Pin **Work reports** from **More** to add a shortcut and show **Write a report** in **New**.

You can also start from **Work → Review**.

1. Select the project, people and time range. Choose week, month, year or a custom range for a weekly report, monthly report, annual review or work summary.
2. Choose **Draft with Aira**, **Use activity list** or **Write manually**. Only the first option makes a new model request. You can also reuse an existing analysis for that period.
3. Check citations, facts and plans. Add missing information, then save and edit the private draft in your personal documents. Saving does not submit or distribute the report or grant access to its sources.
