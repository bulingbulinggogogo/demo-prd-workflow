# Demo PRD Workflow

“Users can filter, edit, and save” leaves an engineer with several questions. Which table does the filter affect? Does Edit open a new page or a drawer? If Save fails, does the form keep what the user typed? When someone returns from a detail page, are their filters still applied?

`demo-prd-workflow` is a Codex skill for product managers who hand off working prototypes to engineering. It follows the paths a user can take through a demo and documents each requirement under the screen, field, or action it belongs to. The main deliverables are an **editable, illustrated Word product requirements document (PRD)** and a **standalone HTML review page** for open product decisions and optional improvements.

## 1. How the PRD is organized

| Writing principle | What it means in the document |
|---|---|
| **Start with the product as a whole** | Introduce the workspaces, navigation, shared regions, and main content area before describing individual pages. For a linear product, follow its verified workflow stages. |
| **Introduce each part before breaking it down** | Whenever a section has children, explain its purpose, name its immediate parts, and describe how they work together. Then cover those parts in the same order. Apply this pattern from the product overview down to named regions inside a module. |
| **Preserve real parent–child relationships** | A form section contains fields. A field owns its values and constraints. An action owns its preconditions and feedback. For navigation, document the entry point, destination, and return path. A tab that switches workspaces can warrant a subsection. A tab that changes one panel stays with that panel. |
| **Give each independent requirement its own entry** | Give independently implementable or testable fields separate, parallel list items. Put options, defaults, empty values, editability, and validation under the relevant field. Put success, failure, cancellation, and data changes under the action that causes them. Use indentation to show what a detail qualifies. Preserve complete UI messages. |
| **Define shared behavior once** | Describe a shared page or rule under its common parent or in a shared section. Reference it from each applicable entry point. Document differences in roles, presets, available actions, save behavior, and return paths where they occur. |
| **Keep each module’s images and rules together** | The Word document uses three columns for the module, screenshots, and requirements. Each independent module gets one row. Its images share one cell, and native Word multilevel lists organize its fields and rules in the requirements cell. Overviews explain the layout. Close-ups make individual controls, messages, and state changes legible. |

## 2. A short example

The following excerpt uses a fictional task manager. Assume the behaviors described here have been verified in that demo.

**Task list.** Users can find tasks by filtering the list and open a task to inspect its details. The page contains a **filter panel** and a **results table**. The panel determines which tasks appear. The table displays matching tasks and provides a link to each one.

- **Filter panel.** Users can combine two filters.
  - **Status** defaults to *All*. Selecting *In progress* or *Completed* refreshes the table to show tasks with that status.
  - **Assignee** starts empty. Selecting a person limits the results to their tasks and keeps the current status filter in effect.
- **Results table.** The table displays tasks that satisfy both filters.
  - **When tasks match**, each row shows the task name, assignee, and status.
  - **When no tasks match**, the selected filters stay in place and the results area displays “No matching tasks.”
  - **When a user selects a task name**, the task detail page opens. Returning to the list restores the previous filters.

The *Recent tasks* section on the home screen also opens the same detail page. Returning from that entry point takes the user back to the home screen. **The detail page has one definition. Each entry point documents its own return behavior.**

In this excerpt, *Status* and *Assignee* are sibling fields. A populated table and an empty table are two states of the same component. Opening a task is a transition to another page. That distinction gives an engineer a precise place to look up a rule and gives a tester a path from a condition to its observable result.

## 3. How the workflow establishes what to write

1. **Set the baseline and scope.** Start with the specified demo version, user role, and normal entry points. A full PRD covers the agreed screens, dialogs, drawers, and meaningful states, including controls users can see in a disabled state. For a fresh rewrite, build a new inventory from the current product. Earlier feedback can inform review, and an approved Word document can provide a style reference.
2. **Follow actions through to their outcomes.** Trace menus, buttons, table rows, tooltips, and local tabs into the interfaces they open. For a save action, establish when it becomes available, what an error says, what changes on success, and where the user lands. Follow applicable cancellation, return, asynchronous, and cross-component behavior. When sample data is missing, first try to create the case through the normal UI. Identify any state demonstrated only through source rendering.
3. **Keep the product’s wording and explain its behavior.** Preserve visible page titles, field labels, column headers, option text, button labels, and messages. Describe tables column by column and forms field by field. Use available source code to clarify what users can see, when an action is available, and what happens to their data. A sample score of 80 establishes a business threshold only if a separate source confirms that rule.
4. **Give each screenshot a specific job.** Use an overview to locate regions and entry points. Use close-ups for controls or messages that need to be legible. Capture meaningful states such as view and edit, empty and populated, or collapsed and expanded separately. Preserve the UI’s original proportions. When revising an illustrated PRD, account for each existing image and record whether it is retained, retaken for the same purpose, removed, or awaiting verification.
5. **Check coverage in both directions.** Build an inventory of screens, fields, actions, states, and business outcomes before drafting. Trace those items into the finished Word document to find omissions or misplaced rules. Then trace each documented rule back to its source. Inspect the actual headings, lists, images, captions, and references, and review every rendered page for legibility and page breaks. The release step reruns the checks on the same candidate document before delivery.

## 4. How product decisions are handled

Suppose the demo lets users save a draft, but the available material leaves its retention period undefined. The PRD can document the verified save behavior. “How long should a draft be kept?” belongs on the review page. A proposal to add confirmation before deleting a draft appears separately as an **optional improvement**.

The review page works offline. A product owner can accept a suggestion, add a note, write an alternative, or skip an item. Answers can be saved locally and exported or imported. When the owner explicitly asks to apply them, the workflow checks that the answers belong to the correct draft and writes complete decisions into a **new Word revision**. The original remains available. Conflicting answers and decisions that still need a concrete value stay open.

## 5. Using the skill in Codex

Once the skill is installed, invoke `$demo-prd-workflow`. Provide a runnable demo package or an accessible URL, the normal entry point, and the scope you want documented. If available, include source code, business rules, a field dictionary, an approved outline, or a Word style reference, and explain how each should be used.

**To review the structure first:**

> Use `$demo-prd-workflow` to review this demo. Start with the product overview, the parent–child relationships between pages and modules, and the entry points to shared pages. Let me review the structure before drafting the Word document.

**To request the full handoff:**

> Use `$demo-prd-workflow` to create a complete illustrated Word PRD for engineering. Follow the actual navigation, introduce each module before detailing its fields and actions, and give independent requirements separate entries. Put open product decisions on a standalone review page and inspect every page of the final Word document before delivery.

Version 0.3.34 includes **37 authoring and acceptance requirements**. The workflow determines which apply at the start and checks the finished deliverables against the same requirements before release. Source inspection, live interaction, document rendering, testing in a specified application or on a device, and final user acceptance are recorded separately.

## 6. Recovering screenshot tooling

Version 0.3.34 distinguishes browser-control failures, endpoint reachability, and incorrect frames. After one bounded retry, an unavailable embedded-browser channel can use an already installed, permitted Playwright and local Chrome with an isolated browser context and the same authorized HTTP demo. A public GitHub deployment is not required for local capture.

Explicit access denials, authentication requirements, a user-selected browser, and host restrictions remain binding. The workflow does not install dependencies, disable browser security, copy a personal browser profile, or publish a demo automatically. See [the recovery workflow](skills/demo-prd-workflow/references/browser-capture-recovery.md).

An optional normal-UI helper is included:

```sh
node skills/demo-prd-workflow/scripts/capture_demo.mjs --config CONFIRMED_CAPTURE_CONFIG.json
```

Start from the [configuration example](skills/demo-prd-workflow/templates/browser-capture.example.json), discover an existing runtime, confirm the output directory, and supply source-backed state checks. Captures are saved with per-image records and remain pending visual review. Native browser dialogs and source-rendered fixtures require their separate evidence paths. Recovery does not replace the existing 37 authoring/release requirements, Word review, real-backend testing, or user acceptance.

## Installation

In Codex, enter the following request:

```text
$skill-installer Install the skill from https://github.com/bulingbulinggogogo/demo-prd-workflow/tree/main/skills/demo-prd-workflow
```

The bundled writing rules and templates are primarily in Chinese.
