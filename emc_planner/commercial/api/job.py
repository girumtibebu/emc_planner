"""Close job: the Project and its plan close together, once nothing is left open."""

import frappe

from emc_planner.commercial.services import job
from emc_planner.commercial.services import version as version_service


@frappe.whitelist()
def close_check(project: str):
	frappe.has_permission("Project", "write", project, throw=True)
	return job.blockers(project)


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
def close(project: str):
	frappe.has_permission("Project", "write", project, throw=True)
	return job.close_job(project)
