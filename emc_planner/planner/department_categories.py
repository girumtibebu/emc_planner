"""Department categories: each department has one category per job, where its tasks are grouped.

A task given to a department goes into that department's category (made on first use). A task put into a
department's category takes the department. Moving a task to another department moves it to that category too.
A job has at most one category per department.
"""

import frappe
from frappe import _

CATEGORY = "EMC Action Category"


def ensure_department_category(project, department):
	"""The job's category for the department, made on first use."""
	existing = frappe.db.get_value(CATEGORY, {"project": project, "department": department}, "name")
	if existing:
		return existing
	title = frappe.db.get_value("Department", department, "department_name") or department
	category = frappe.get_doc(
		{"doctype": CATEGORY, "title": title, "project": project, "department": department, "sort_order": 1000}
	).insert(ignore_permissions=True)
	return category.name


def category_department(category):
	return frappe.db.get_value(CATEGORY, category, "department") if category else None


def before_validate_task(doc, method=None):
	"""Task before_validate: keep a task's department and its department category in step."""
	if not doc.project:
		return
	if doc.is_new() and not doc.department and not doc.ep_action_category:
		# a new task follows its project's department; a task can still be given another one
		doc.department = frappe.db.get_value("Project", doc.project, "department") or None
	moved = not doc.is_new() and doc.has_value_changed("department")
	filed_under = category_department(doc.ep_action_category)
	if doc.department:
		# a task moved to another department leaves its old department's category; a generic category stays
		if not doc.ep_action_category or (moved and filed_under and filed_under != doc.department):
			doc.ep_action_category = ensure_department_category(doc.project, doc.department)
	elif moved:
		# the department was cleared: the task leaves its department's category
		if filed_under:
			doc.ep_action_category = None
	elif doc.ep_action_category:
		doc.department = filed_under or None


def validate_category(doc, method=None):
	"""EMC Action Category validate: one category per department in a job."""
	if not doc.department or not doc.project:
		return
	other = frappe.db.get_value(CATEGORY, {"project": doc.project, "department": doc.department, "name": ["!=", doc.name]}, "name")
	if other:
		frappe.throw(_("{0} already has the category {1} in this job.").format(doc.department, other))
