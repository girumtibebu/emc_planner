"""My tasks: what the signed-in user has to do, across every job they can open."""

import frappe

from emc_planner.planner import job_access


@frappe.whitelist()
def my_tasks():
	"""Tasks assigned to the user or filed under their departments. Permissions decide which jobs and tasks show."""
	user = frappe.session.user
	departments = sorted(job_access.user_departments(user))
	or_filters = [["_assign", "like", f'%"{user}"%']]
	if departments:
		or_filters.append(["department", "in", departments])
	rows = frappe.get_list(
		"Task",
		filters={"project": ["is", "set"], "status": ["!=", "Cancelled"]},
		or_filters=or_filters,
		fields=["name", "subject", "project", "department", "status", "ep_state", "exp_end_date"],
		order_by="project asc, modified desc",
		limit_page_length=500,
	)
	projects = list({row.project for row in rows}) or ["-"]
	names = dict(frappe.get_all("Project", filters={"name": ["in", projects]}, fields=["name", "project_name"], as_list=True))
	return [{**row, "project_name": names.get(row.project) or row.project} for row in rows]
