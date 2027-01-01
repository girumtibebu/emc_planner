# Changelog

All notable changes to this app are listed here. The version follows [Semantic Versioning](https://semver.org/).

## 2.5.0

The schedule of a project is a schedule builder, and it can be shared and printed. Every site needs a `bench migrate`, because fields, a print format and role rights change.

### Added

- The Schedule page has three views: List, Schedule and Gantt. Activities can be dragged to another time, day or department.
- An activity has a type, and is done by a department, a vendor or an external company, with a team or a contact.
- Activity types with an icon, a color and a usual length. The types of all projects are in Settings, under Schedule. A project can also have its own types.
- Share the schedule. A private link needs a sign-in and access to the project. A public link needs no sign-in and expires. Both open the three views, read-only. A public link shows the contacts of vendors and external companies.
- Print or export the schedule with the print format Planner Schedule. It prints the view that is open.
- The Share window of pages, views and datasheets also has the private link.

### Changed

- The note of the schedule is a text editor and is saved as Markdown. Telegram gets its bold, italic, links and lists.
- The item schedule is not on the Schedule page or in the messages for now. The rows that a project has are kept.

### Removed

- The calendar file (.ics) of the schedule.

### Fixed

- A schedule with an item quantity no longer looks changed after a save with no change.
- After a sign-in, a link to a saved view opens that view.

## 2.4.1

A job made by mistake can be deleted the usual Frappe way: cancel, then delete. Every site needs a `bench migrate`, because two custom fields change.

### Changed

- A plan with locked versions can be deleted after its status is set to Cancelled. Its versions go with it. A plan with a submitted document, an open expense or actual costs stays.
- Delete shows on each version in the Versions page. A version that must stay shows the reason and its documents.
- Job Project on the CRM Deal, and the plan on the Quotation, are plain text and not links. A delete in Desk no longer takes the deal with its project, or the quotation with its plan.

### Fixed

- The quotation, project, plan and CRM Deal of a job no longer block each other's delete.
- Delete All in Desk no longer deletes a newer version, or the actual costs of a plan.
- A user with the Commercial Planner role can delete a draft version, also when another version was made from it.
- A draft or cancelled Purchase Order, Request for Quotation, Supplier Quotation, settlement entry or variation order can be deleted. Its cost lines can be ordered again.

## 2.4.0

Client payment requests before the invoice, a Documents list, a starting cost from the item group, and the fixes of the audit. Every site needs a `bench migrate`, because fields and role rights change.

### Added

- Finance drafts an ERPNext Payment Request for each unpaid payment term, before the invoice. It sends no email on submit.
- An order without named payment terms shows as one "Whole order" row and counts in Received, Remaining and Overdue.
- Item Group has the field Cost % of Price. A line with no known cost starts from this share of its price, marked "≈".

### Changed

- The Documents page is one table by document type, with status, party, date and total.
- After the Sales Order is submitted, the quotation link of a plan is locked. Only Commercial Management can change the project.
- A Projects Manager reads plan costs and does not change them. Users who change costs need the Commercial Planner role. Billed amounts are hidden without a commercial role or the right to read Sales Invoices.
- Only Commercial Management can raise the contingency of a plan.
- Only a Projects Manager, a Planner Manager or a System Manager changes shared project templates.
- Locked pages, views and datasheets are now locked for other users on the server too.
- Repeated and instruction text is removed from the screens.

### Fixed

- An amended Sales Order takes the place of the cancelled one on the plan and the project.
- A line is ordered, billed and settled once, also over several versions. A second identical draft is refused.
- A supplier is not asked twice for a line while the first request waits for a bid.
- Pages, datasheets, share links and plan costs follow the access to their job.
- The planner no longer opens again over a new desk page.
- Task categories can be deleted, and the Action Plan prints.

## 2.3.0

Closing a job, a safer path from quotation to invoice, and one flow between the technical and the commercial planner. Every site needs a `bench migrate`. Release it with `emc_utils` 1.4.0 where that app is used.

### Added

- Closing: a job is Closed when the work and the money are done. The Closing panel shows what is left, and the Project list shows the stage.
- Sourcing shows the items that the technical team marked as Vendor or Purchase and that are not on the cost plan. One button adds them.
- Finance can approve a draft Purchase Order on the Finance page, with the same rights as in Desk.
- The Job Margin report compares the planned and the actual margin of won jobs.
- A department head can assign a member of the department in the task panel.
- A daily job completes program rows, crew calls and trips when their day has passed.

### Changed

- Sections and payment terms of the quotation reach the Sales Order and the agreed budget.
- A term invoice shows its VAT. The plan counts only the net amount as billed.
- New jobs have one name in both planners: the quotation title and the customer.
- New projects get no start or end date, so tasks can be planned before the event.
- Kanban starts with states. Equipment lists show item names. The Schedule has a unit list.
- Only the open page is ticked at first in the share window.

### Fixed

- A Sales Invoice that bills an order by its payment terms and again by its lines is refused.
- Equipment lists of the Full event template did not show in the menu.
- The Schedule message left out the title, the remarks and the note.
- The run of show and the call sheet cut off the time.
- Sub-tasks showed under "Blocked by", and documents showed two times.

## 2.2.1

### Fixed

- The Letter button on the Commercial Planner's Finance page opened a Payment Request that was not saved. The planner now saves the draft, whatever "Create PR in Draft Status" is set to in Accounts Settings.

## 2.2.0

Print preview and PDF for the project planner, and sharing for views and datasheets. Every site needs a `bench migrate`.

### Added

- Print preview inside the planner, with a print format picker, a letterhead picker, Print and Download PDF.
- Five standard print formats: Planner Page, Planner Datasheet, Planner View, Planner Calendar and Planner Gantt.
- Views print as they are on screen, saved or not. Table views keep their columns, widths, grouping and filters. Calendar and Gantt views print as a calendar and a Gantt chart.
- Views and datasheets can be shared with a public link, as pages can.

### Changed

- PDFs use the PDF engine set in Frappe. The app needs no PDF engine or library of its own.
- The Commercial Planner page tabs moved into the sidebar.

### Fixed

- The Print button on a planner page returned "Page not found".
- PDF exports were not listed as shares.
- Label rows in the cost grid.

## 2.1.0

Division profit share, division RFQs and a per-line division share column.

### Added

- Plan rates (margin floor, division share) are locked when the plan's Sales Order is submitted. Commercial Planner Settings holds the company-wide starting values (25% floor, 50% share).
- Division share per division cost line, shown in a hidden-by-default "Division share" column.
- Division RFQs: the planner drafts the division's Supplier Quotation and flags the RFQ. The Frappe Notification "Division RFQ sent" emails the division's supplier address on submit.

### Fixed

- The ERPNext RFQ mapper import in sourcing (division drafts and bid entry).
- The frozen first column stacks above selected cells in the grid.

## 0.2.0

Security fixes, a UX and accessibility pass on both planners, and the planners now work on ERPNext 16.

### Added

- Planner templates, datasheets, and page categories ship with the app.
- A patch copies old planner plans and pages into emc_planner.
- A "Page not found" page for unknown planner links. The bare `/commercial-planning` link opens the Commercial Planner list.
- Database indexes on the project and page link fields that the planners filter on. Run `bench migrate` to create them.
- The cost grid tells screen readers which cell is selected and its value.

### Changed

- Keyboard users can reach list titles, sidebar rows, and every icon button, and see where the focus is. Controls have accessible names.
- Muted text is darker for contrast. Font sizes use the type scale.
- The first column stays in view in the project, finance, and sourcing tables.
- The plan stats are one compact strip. The billing stats line up under them.
- On short or narrow screens, the plan header wraps and scrolls away.
- Kanban shows "No type" first. Timeline and Calendar open where the work is.
- Dark mode: the grid colours and the logo follow the theme.
- Tests and fixtures are ported to ERPNext 16. `crm` is a declared dependency.

### Fixed

- A share link token sent as a filter list no longer opens a share.
- The planner home lists only the projects that the user may read.
- The template and new-project calls check Project read permission.
- Page and grid scrolling, the frozen grid header, and the phone menu drawer.
- The activity feed shows each user's latest open of a plan only once.

### Removed

- The old root `emc_planner/api.py`.
- The old Commercial bundle, its www pages, `package-lock.json`, and unused Vue files.

## 0.1.0

First version with the project planner and the commercial planner in one app.

### Added

- Commercial planner: quotation, sales order, versions, budget, sourcing, billing terms, and change requests, in `emc_planner/commercial`.
- Project planner: work items, categories, schedules, datasheets, templates, and item lists, in `emc_planner/planner`.
- Work item assignees use ERPNext's native `_assign` field.
- Test fixtures for the commercial side create the cost centers, accounts, items, supplier, and division setting they need.

### Changed

- The commercial doctype `Commercial Planning` is now `Commercial Planner`. A patch (`relink_commercial_planner`) updates the `Quotation.cp_plan` link.
- The `assigned_to` mirror on Task is removed. A patch (`drop_assigned_to_mirror`) copies its values into `_assign` and deletes the field.
- Phase tracking uses the `EMC Planner Page` doctype.

### Removed

- The `project_planner` and `commercial_planning` apps. Their code is in this app now. Their data is not migrated.
- The classic planner API and its test.

### Known gaps

- Only marking a line important is limited to sales. Adding or removing lines is not limited yet.
- Changes to technical fields do not notify the planner. Planners adjust line budgets by hand.
- Tests were run on Frappe and ERPNext `17.0.0-dev`. The README targets version 16, which is not verified yet.
