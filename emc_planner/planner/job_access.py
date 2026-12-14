"""Job access for restricted planner users.

A user with the role Planner Department (and no Planner Manager or System Manager role) sees a job only when the
job's access table lists them: a Department they work in, or themselves. Edit level is needed to change the job.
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


def project_conditions(user=None, doctype=None):
	"""Project list hook: a restricted user's list holds only the jobs their rows open."""
	user = user or frappe.session.user
	if not is_restricted(user):
		return ""
	clauses = [f"a.access_type = 'User' and a.user = {frappe.db.escape(user)}"]
	departments = user_departments(user)
	if departments:
		clauses.append("a.access_type = 'Department' and a.department in ({})".format(", ".join(frappe.db.escape(d) for d in departments)))
	return (
		"`tabProject`.name in (select a.parent from `tabEMC Planner Job Access` a "
		"where a.parenttype = 'Project' and a.parentfield = 'ep_access' and ({}))"
	).format(" or ".join(clauses))
