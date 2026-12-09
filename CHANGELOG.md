# Changelog

All notable changes to this app are listed here. The version follows [Semantic Versioning](https://semver.org/).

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
