"""Tasks for departments: a task given to a department tells its members, with a link to the planner.

Members are the department's active employees who have a user, plus its head (Department.ep_department_head).
The message is an in-app Notification Log, so it shows in the bell and the link opens the job in the planner.

The head of a department (or a Planner Manager) can assign a member to the department's task, and mark the task
Completed when the work was done through the department's own channels.
"""

import frappe
from frappe import _
from frappe.desk.form.assign_to import _add as add_assignment  # internal add: the caller's rights are checked by require_head
from frappe.desk.form.assign_to import _remove as remove_assignment

from emc_planner.planner import access
from emc_planner.planner.notify import project_url

DONE = "Completed"


def department_members(department):
	users = frappe.get_all(
		"Employee",
		filters={"department": department, "status": "Active", "user_id": ["is", "set"]},
		pluck="user_id",
	)
	head = frappe.db.get_value("Department", department, "ep_department_head")
	return sorted({user for user in [*users, head] if user})


def on_task_insert(doc, method=None):
	"""Task after_insert: a task given to a department tells its members."""
	if doc.department and doc.project:
		notify_department(doc)


def on_task_update(doc, method=None):
	"""Task on_update: moving a task to another department tells the new department's members."""
	if doc.flags.in_insert:
		return  # after_insert has told the members
	if doc.department and doc.project and doc.has_value_changed("department"):
		notify_department(doc)


def notify_department(task):
	actor = frappe.session.user
	subject = _("New task for {0}: {1}").format(task.department, task.subject or task.name)
	for user in department_members(task.department):
		if user != actor:
			notify_user(user, task, subject)


def notify_user(user, task, subject):
	link = project_url(task.project)
	frappe.get_doc(
		{
			"doctype": "Notification Log",
			"subject": subject,
			"type": "Alert",
			"document_type": "Task",
			"document_name": task.name,
			"for_user": user,
			"from_user": frappe.session.user,
			"link": link,
			"email_content": _("Open the planner to continue: {0}").format(link),
		}
	).insert(ignore_permissions=True)


# ── the head's actions ───────────────────────────────────────────────────────


def is_head(department, user=None):
	user = user or frappe.session.user
	head = frappe.db.get_value("Department", department, "ep_department_head") if department else None
	return bool(head) and head == user


def require_head(task):
	"""The task, if the signed-in user heads its department (or manages the planner) and can open its job."""
	doc = frappe.get_doc("Task", task)
	if not doc.department:
		frappe.throw(_("Task {0} has no department.").format(doc.name))
	if not (is_head(doc.department) or access.is_manager()):
		frappe.throw(_("Only the head of {0} can do this.").format(doc.department), frappe.PermissionError)
	if doc.project:
		frappe.has_permission("Project", "read", doc.project, throw=True)
	return doc


@frappe.whitelist(methods=["POST"])
def assign_task(task: str, user):
	"""The department head gives a task to one of the department's members."""
	doc = require_head(task)
	if user not in department_members(doc.department):
		frappe.throw(_("{0} is not in {1}.").format(user, doc.department))
	if not frappe.has_permission("Task", "read", doc=doc, user=user):
		# the head's rights were checked above; the share check would ask the head's own share right again
		frappe.share.add_docshare("Task", doc.name, user, flags={"ignore_share_permission": True})
	add_assignment(
		{"doctype": "Task", "name": doc.name, "assign_to": [user], "description": doc.subject or doc.name},
		ignore_permissions=True,
	)
	if user != frappe.session.user:
		notify_user(user, doc, _("Task assigned to you: {0}").format(doc.subject or doc.name))
	return {"task": doc.name, "assigned": user}


def assignable(task):
	"""The people the signed-in user may give this department task to: its members for the head, nobody for others."""
	return department_members(task.department) if is_head(task.department) else []


def set_assignees(task, users):
	"""The task's assignee field, changed by the department head."""
	require_head(task.name)
	current = set(frappe.parse_json(task.get("_assign") or "[]") or [])
	for user in set(users or []) - current:
		assign_task(task.name, user)
	for user in current - set(users or []):
		remove_assignment("Task", task.name, user, ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def complete_task(task: str):
	"""The department head marks the task done, after the work was done through the department's own channels."""
	doc = require_head(task)
	doc.flags.ignore_permissions = True  # the head's rights were checked above
	doc.status = DONE
	doc.save()
	return {"task": doc.name, "status": doc.status}


@frappe.whitelist()
def my_head_departments():
	"""The departments the signed-in user heads."""
	return frappe.get_all("Department", filters={"ep_department_head": frappe.session.user}, pluck="name")


@frappe.whitelist()
def department_members_for_head(department):
	"""The people the head may give the department's tasks to."""
	if not (is_head(department) or access.is_manager()):
		frappe.throw(_("Only the head of {0} can see its members.").format(department), frappe.PermissionError)
	return department_members(department)
