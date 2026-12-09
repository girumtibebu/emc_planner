"""Assignees live only in Frappe's native `_assign` list now.

Before this patch, Task had a mirror field `assigned_to` (first assignee). Copy any mirror
that `_assign` does not already hold, then remove the mirror field. Run once per site.
"""

import json

import frappe


def execute():
	if frappe.db.has_column("Task", "assigned_to"):
		for name, mirror in frappe.db.sql("SELECT name, assigned_to FROM `tabTask` WHERE IFNULL(assigned_to, '') != ''"):
			raw = frappe.db.get_value("Task", name, "_assign")
			if not raw or raw in ("[]", "null"):
				frappe.db.set_value("Task", name, "_assign", json.dumps([mirror]), update_modified=False)

	if frappe.db.exists("Custom Field", "Task-assigned_to"):
		frappe.delete_doc("Custom Field", "Task-assigned_to", ignore_permissions=True, force=True)
