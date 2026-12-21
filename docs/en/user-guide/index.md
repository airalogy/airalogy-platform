# Get started with Airalogy Platform

Keeping a lab notebook? Start by [writing up today’s experiment](../learn/lab-notebook).

First visit? Open [Getting started and demos](../learn/) and choose an existing Protocol, a document, a new experiment or a spreadsheet import.

Airalogy Platform organizes research work so that a procedure, the data collected with it, and the people responsible for it stay connected. The exact sign-in and account-admission flow depends on how your organization operates its instance; the research workflow is the same in Community Edition and private deployments.

## Sign in or join an instance

- If self-registration is enabled, create an account with the fields shown on the sign-up page and then sign in.
- If the instance is invite-only, use the invitation link supplied by a Lab administrator. Existing users can accept the invitation after signing in; new users create their account through the invitation flow.
- If registration is disabled, ask the instance operator or a Lab administrator how accounts are provisioned.

Do not reuse passwords from other services. If your instance provides a password-reset link, treat it as a short-lived secret and do not forward it.

## Understand the workspace

Platform uses four connected resource types:

| Resource | Purpose                                                                     |
| -------- | --------------------------------------------------------------------------- |
| Lab      | Owns the research workspace, membership, and top-level governance.          |
| Project  | Groups work around a study, team, or objective.                             |
| Protocol | Defines what should be done and which structured fields should be recorded. |
| Record   | Captures one completed or in-progress use of a Protocol.                    |

A deployment may present one fixed Lab or allow users to join several Labs. Projects and Protocols can have additional access rules, so seeing a Lab does not automatically mean that every resource inside it is visible.

Organizations can enable funding and expenses for reimbursements, supplier payments and grant balances. [Funding and expenses](./organization-finance)

## Customize project navigation

In a project, open **More** to pin a section or choose **Customize navigation** to drag sections into position or between the two lists. Move and pin buttons also work with a keyboard. Your layout is saved for this project across devices. Select **Use project default** and save to follow team changes again. You can also choose the project in **My project navigation** in profile settings. Project administrators can change the shared layout under **Project settings → Project default navigation**. More includes sections that do not fit on a narrow screen.

## Continue from Home

The signed-in home page leads with **Your projects**: pinned projects first, followed by your own recent visits. Without visit history, it offers available projects and explains how to start. Another member updating a project does not change your personal recency order.

Use the sidebar to move between Home, Projects, Protocols, Documents, Knowledge and Log. Collapse it beside the logo or open the menu at the top left on a phone. Project tabs stay below the project title. Find New near the top of the sidebar and language and account controls at the bottom. When AI is enabled, click **Aira** beside **New** to open or close the conversation on the right. Aira stays visible when you collapse the sidebar. On phones, tap **Aira** in the toolbar to open the conversation full screen.

Open **About Airalogy** at the bottom of the sidebar to see the version or visit the Help Center. If the sidebar is collapsed, select the circled “i”. On a phone, open the top-left menu first. Select **Copy diagnostics** to share version and build details with support.

### Keep work within reach

- **Resume** shows recently edited unfinished issues and compatible Record drafts. Open a draft to return to the last field you edited. Distinguish drafts for the same Protocol by their short ID and time. The × hides an entry in this browser. Editing it again brings it back.
- **Pinned** holds up to 10 items. Open a project, Protocol, document or Record and use the pin beside Pinned (in the toolbar on phones), or choose **Pin to sidebar** in issue details. A synced draft can be pinned and opens the Record after submission. Use the plus sign beside Pinned to choose from recent items.
- Use the menu beside a pin to move it up, move it down or unpin it. Pins and their order follow your account and respect current access. Removing a shortcut leaves the original intact. Unfinished work can return to Resume. Select either section heading to collapse or expand it.

### Return to work from Home

Ask Aira on Home opens a side panel. All chats in the panel opens the dedicated chat page in a new tab, keeping the Home draft in place. Conversation history lists general chats and private meeting drafts saved for your account on this deployment. Meeting conversations show their project and reopen in its Aira panel. Sign in to the same deployment and account on another device to continue. On phones, open Conversation history first. Older conversations with verified server ownership appear here. Legacy browser-only data without an identifiable owner is left unassigned.

- Select a project name to open Overview. Use Protocols to find a method or fill in a Record. Open Issues to assign and track work. Use Research Automation to plan steps and review results. Both tabs follow Documents by default. If you have a saved layout, open More to find and pin a missing tab.
- **Continue** opens the last document, Protocol page or Record report. The Protocols and Documents shortcuts retain the project context.
- A compatible Record draft on this browser offers **Continue Record**, labeled **Saved on this device**. Visit history never uploads draft values. Another device can reopen a recent page, but cannot restore unsynchronized values from the original browser.
- **My documents** remains separate: personal writing is visible only to you and does not require a Project.
- The attention area shows real assigned work, approvals and result reviews. Other pinned resources and activity appear below.

History is private to the account and retains up to 50 projects; project pins reuse existing resource pins. Every history read rechecks permissions, so deleted or inaccessible assets no longer expose their titles or links. Migration `0081_project_visits` adds navigation history without changing research data.

## A practical first workflow

1. Open the relevant Lab and Project.
2. Choose an existing Protocol or create one if your role permits it.
3. Review the Protocol description, fields, steps, checks, and current version before recording.
4. Create a Record, enter the requested values, attach files where required, and save or submit it.
5. Open the Record again to confirm that the stored values, files, and context are correct.
6. Share the Project or Protocol with collaborators through the membership and access controls provided by your Lab.

## Where to go next

- [Protocols](./protocols) explains creation, versions, editing, and reuse.
- [Records](./records) covers entry, validation, files, history, and safe handling.
- [Write a research note with Aira](./research-documents#write-a-research-note-with-aira) shows how to save a discussion with references and add later findings to the same document.
- [Research automation](./research-automation) explains auditable Research Tasks, human work, digital tools, external result boundaries, and scientific review.
- [Collaboration](./collaboration) explains workspace roles and sharing.
- [Search](./search) describes finding resources without assuming access you do not have.
- [Import and export](./import-export) covers CSV import and governed Record exports.

If an interface option described here is absent, it is usually disabled by the deployment profile or unavailable to your current role. Ask the relevant Lab or instance administrator rather than creating a parallel copy of the data elsewhere.

- [Coordinate R&D work](./rd-workbench.md)
