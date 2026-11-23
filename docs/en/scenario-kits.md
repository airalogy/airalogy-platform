# Scenario kits

Scenario kits connect existing Platform tools into a focused workflow. A Lab can enable multiple kits; its Projects can apply them independently. Samples, Protocols, Records, access control and analysis remain ordinary Platform assets.

## First workflow

The bundled **Samples and numerical results** kit supports:

1. A Lab Owner or Manager enables a version in **Lab settings → Scenario kits** after reviewing the destination and impact.
2. When creating a project, choose to open **Scenario workbench** and optionally select a version enabled in the organization. Review the preview after creation and confirm to apply. Existing projects can add kits from the workbench and reopen active kits from the project overview. The first application also requires Lab resource management permission to create the shared sample type.
3. Register samples with a name, unique Lab code, category and optional source/storage conditions. Existing sample/resource permissions apply. Samples belong to the Lab library and may be reused across Projects; the workbench list is explicitly Lab-wide.
4. Select samples and download a results CSV. Only sample references are filled. Enter the actual method, metric, finite numeric value, unit and measurement time. Version 1.1.0 adds optional notes; version 1.0.0 remains available.
5. Upload through the existing Record importer. Keep canonical `var.*` headers; validate, review and confirm. A validation error creates no Records. Correct the file and retry; there is no staging/draft import module.
6. Alternatively, fill the normal sample measurement Protocol manually. Resource links pin sample revisions; each Record retains its Protocol version.
7. Open analysis. The editable default groups by **method, metric and unit**, and rejects missing numeric inputs. Review the actual Record scope and calculation recipe, then confirm. Existing analysis history, source manifests, report export and saved methods apply.

These steps do not require AI or an external model provider. The kit does not interpret assays, normalize physical units, infer missing measurements or generate scientific conclusions. Different methods/metrics/units remain separate groups; the user must further distinguish experiments when their scientific context requires it.

**Material samples and numerical results** is a second composition of the same modules. It shares sample identities with the first kit and provides an independent editable measurement Protocol. It does not implement chemical structures, stoichiometry, or a chemistry-specific interpretation engine.

## Versions and deactivation

- Template assets are copies with their source kit version, original ProtocolVersion and content digest recorded in application receipts. Ordinary edits do not modify the bundled catalog.
- Apply/upgrade offers **keep existing templates** or **create a new template copy**. Neither overwrites user edits or historical Records. The workbench can select older accessible copies.
- Previews bind the user, target scope, installed revisions, manifest digest and current Protocol content for 15 minutes. Changes require a fresh preview. Confirmation request IDs make retries idempotent.
- Lab-level changes are serialized. Failed compilation/storage/authorization rolls back database assets and attempts to remove uploaded temporary packages.
- A Lab kit cannot be disabled while a Project application is active. Project deactivation is blocked while research or analysis work is unfinished. Deactivation closes kit-specific actions; existing ordinary Protocols, resource views, Records and analyses retain their normal access paths. It is not a global prohibition on using those assets.
- Receipts cannot be edited or individually deleted. Parent Lab/Project deletion may remove scoped receipts through the existing authorized deletion workflow; other scientific retention constraints still apply. Managers can export the most recent 200 operation receipts, with no source data included.
- The shared sample schema must remain compatible. The service refuses to silently replace an archived/changed type or appropriate a pre-existing reserved sample type code.

## Administration and extension boundary

`SCENARIO_KIT_MODULES` is an instance allowlist. Its default is `airalogy.samples,airalogy.records,airalogy.analysis`; an empty value disables kit activation and actions. This does not revoke access to ordinary assets. API checks enforce membership, scope, module availability and permissions regardless of visible UI controls. Public Project visibility does not expose private Lab samples or kit configuration to nonmembers.

This release accepts only built-in, versioned manifests and trusted templates shipped in the application. There is no upload-and-execute plugin installer, shared external database, external scheduler, or automatic grant of permissions. Add future official kits through reviewed catalog entries, compatibility tests and normal Platform releases. Any external extension ecosystem requires its own reviewed contracts and acceptance work, as tracked in [RFC #12](https://github.com/airalogy/platform/issues/12).

## Software acceptance and trial boundary

In a dedicated test project, apply the 1.0.0 measurement template and register a synthetic sample. Download its results template. In a spreadsheet, copy its `var.sample` cell over `SAMPLE_FROM_TEMPLATE` in every row of the two files below. Save as UTF-8 CSV with the original headers. The reference contains the sample ID from your instance.

1. Preview the [invalid example](/examples/scenario-kits/measurement-invalid.csv). Its first data row is valid. Its second contains text in `var.value`. Expect an error on the second data row, no confirmation token and zero new Records.
2. Preview and confirm the [valid example](/examples/scenario-kits/measurement-valid.csv). Expect three Records, each linked to the selected sample revision and the measurement Protocol version. Retrying the same unexpired confirmation returns the same three Record IDs. Obtain a fresh preview if the previous one predates the update.
3. With AI disabled, start a manual analysis from the workbench. Select just these three Records and group by method, metric and unit. The `mg/L` group has two values with mean 3. The `g/L` group has one value with mean 100. Reopen the report and check the table, chart and source Records.

### Pilot sign-off worksheet

| Step | Existing capability | Confirm with the pilot team | Issue |
| --- | --- | --- | --- |
| Choose a task | Start with one measurement and finish with a saved, traceable report | Contact, operator, reviewer, upcoming task and current software | #13 |
| Register a sample | The resource library stores identities and revisions. RecordResourceLink pins the reference used | Separate design, batch or container IDs and who may register or read them | #13, #16 |
| Save results | The project Protocol defines fields. The Record importer checks values, units and dates | A redacted input, required columns, unit conventions and original file retention and traceability | #13, #16 |
| Produce a report | Analysis uses pinned inputs and methods with AI disabled | Expected results, tolerances and reviewer before running | #7, #16 |
| Enable the workflow | Organization enablement, project application previews and workbench templates use existing permissions | Pilot roles, visibility and historical assets to revisit after deactivation | #14, #15 |

Have the pilot lead and operator time one run with their existing tools. Count repeated entries, corrections and tool switches. Agree on acceptance thresholds before repeating the task with the same input in a test project. Keep named approvals and original files where the pilot has authorized access. Record unconfirmed methods, tolerances and formats as open questions.

Backend acceptance uses the real Protocol compiler, PostgreSQL, object storage, Record importer, resource references and analysis worker. Browser acceptance covers Lab enablement, Project application, registration, template download, import validation, report generation, language switching and a narrow viewport with AI disabled.

No specific pilot assay or instrument file was supplied. Real laboratory acceptance, assay rules, instrument-specific import adapters, chemical modules and third-party extension installation remain separate follow-up work; synthetic acceptance is not scientific validation.
