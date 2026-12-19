"""Job access for restricted planner users.

A user with the role Planner Department (and no Planner Manager or System Manager role) gets a job through the job's
access table: a Department they work in, or themselves.

- Edit: the whole job. They list it, see every task, pages and views, and can change it.
- View: a department user sees the job's details, but not in the project list. They open only the tasks tagged with
  their department or assigned to them, and no pages, datasheets or views.

Everyone else keeps the planner's existing rules.
"""

import frappe

from emc_planner.planner import access

ROLE = access.DEPARTMENT_ROLE
TABLE = "EMC Planner Job Access"
VIEW, EDIT = "View", "Edit"
READ_PTYPES = ("read", "print", "select", "email")


def is_restricted(user=None):
	user = user or frappe.session.user
	if user in ("Administrator", "Guest"):
		return False
	return ROLE in frappe.get_roles(user) and not access.is_manager(user)


def user_departments(user):
	departments = frappe.get_all("Employee", filters={"user_id": user, "status": "Active"}, pluck="department")
	return {d for d in departments if d}


def level_from_rows(rows, user, departments):
	"""The strongest level the job's rows give this user: Edit, View, or None."""
	levels = {
		row.level
		for row in rows
		if (row.access_type == "User" and row.user == user) or (row.access_type == "Department" and row.department in departments)
	}
	return EDIT if EDIT in levels else VIEW if VIEW in levels else None


def job_rows(project):
	return frappe.get_all(
		TABLE,
		filters={"parenttype": "Project", "parent": project, "parentfield": "ep_access"},
		fields=["access_type", "department", "user", "level"],
	)


def task_only(project, user=None):
	"""A department user who reaches the job through View rows: their own tasks only."""
	user = user or frappe.session.user
	if not project or not is_restricted(user):
		return False
	return level_from_rows(job_rows(project), user, user_departments(user)) == VIEW


def is_mine(task, user, departments):
	"""A task is theirs when it is filed under one of their departments or assigned to them."""
	assigned = frappe.parse_json(task.get("_assign") or "[]") or []
	return task.get("department") in departments or user in assigned


def has_project_permission(doc, ptype=None, user=None):
	"""Project hook: a restricted user needs a row on the job, and Edit to change it. Frappe reads None as a denial,
	so an allowed check returns True and the role rights still apply."""
	user = user or frappe.session.user
	if not is_restricted(user):
		return True
	level = level_from_rows(job_rows(doc.name), user, user_departments(user))
	if level is None:
		return False
	if ptype in READ_PTYPES:
		return True
	return level == EDIT


def has_task_permission(doc, ptype=None, user=None):
	"""Task hook: a View-only department user works on their own tasks; Edit users work on the whole job."""
	user = user or frappe.session.user
	if not is_restricted(user):
		return True
	departments = user_departments(user)
	level = level_from_rows(job_rows(doc.project), user, departments) if doc.project else None
	if level is None:
		return False
	return level == EDIT or is_mine(doc, user, departments)


def project_conditions(user=None, doctype=None):
	"""Project list hook: a restricted user lists only the jobs where they have Edit."""
	user = user or frappe.session.user
	if not is_restricted(user):
		return ""
	return (
		"`tabProject`.name in (select a.parent from `tabEMC Planner Job Access` a "
		"where a.parenttype = 'Project' and a.parentfield = 'ep_access' and a.level = 'Edit' and ({}))"
	).format(_grant_sql(user, user_departments(user), "a"))


def task_conditions(user=None, doctype=None):
	"""Task list hook: Edit jobs in full; View jobs only the tasks that are theirs."""
	user = user or frappe.session.user
	if not is_restricted(user):
		return ""
	departments = user_departments(user)
	grant = _grant_sql(user, departments, "a")
	edit_jobs = (
		"`tabTask`.project in (select a.parent from `tabEMC Planner Job Access` a "
		"where a.parenttype = 'Project' and a.parentfield = 'ep_access' and a.level = 'Edit' and ({}))"
	).format(grant)
	view_jobs = (
		"`tabTask`.project in (select a.parent from `tabEMC Planner Job Access` a "
		"where a.parenttype = 'Project' and a.parentfield = 'ep_access' and ({}))"
	).format(grant)
	return "({edit}) or (({view}) and ({mine}))".format(
		edit=edit_jobs,
		view=view_jobs,
		mine=_mine_sql(user, departments),
	)


def task_or_filters(project, user=None):
	"""frappe.get_all or_filters that keep a job's tasks to what this user may see; None when they may see all."""
	user = user or frappe.session.user
	if not task_only(project, user):
		return None
	departments = list(user_departments(user)) or ["-"]
	return [["department", "in", departments], ["_assign", "like", f'%"{user}"%']]


def _grant_sql(user, departments, alias):
	clauses = [f"{alias}.access_type = 'User' and {alias}.user = {frappe.db.escape(user)}"]
	if departments:
		clauses.append(
			"{a}.access_type = 'Department' and {a}.department in ({d})".format(
				a=alias, d=", ".join(frappe.db.escape(d) for d in departments)
			)
		)
	return " or ".join(clauses)


def _mine_sql(user, departments):
	clauses = [f"`tabTask`._assign like {frappe.db.escape(f'%\"{user}\"%')}"]
	if departments:
		clauses.append("`tabTask`.department in ({})".format(", ".join(frappe.db.escape(d) for d in departments)))
	return " or ".join(clauses)
