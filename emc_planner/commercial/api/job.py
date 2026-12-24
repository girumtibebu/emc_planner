"""One job: make its planner, see how far it is from closed, close and reopen it."""

import frappe

from emc_planner.commercial.services import closing, job
from emc_planner.commercial.services import version as version_service


@frappe.whitelist(methods=["POST"])
def closing_state(project: str):
	"""The closing panel. Looking also brings the count on the Project up to date."""
	frappe.has_permission("Project", "read", project, throw=True)
	closing.refresh(project)
	return closing.get_visible_state(project)


@frappe.whitelist(methods=["POST"])
def create_planner(quotation: str):
	"""From a quotation: make its Project and commercial plan, unless the quotation already has a plan."""
	doc = frappe.get_doc("Quotation", quotation)
	doc.check_permission("write")
	plan = version_service.get_plan_for("Quotation", quotation)
	if plan:
		return {"plan": plan, "project": frappe.db.get_value("Commercial Planner", plan, "project")}
	return job.create_planner(doc)


@frappe.whitelist(methods=["POST"])
def close(project: str, reason: str | None = None):
	frappe.has_permission("Project", "read", project, throw=True)  # closing needs the Accounts Manager role
	job.close_job(project, reason)
	return closing.get_visible_state(project)


@frappe.whitelist(methods=["POST"])
def reopen(project: str, reason: str):
	frappe.has_permission("Project", "read", project, throw=True)
	job.reopen_job(project, reason)
	return closing.get_visible_state(project)
