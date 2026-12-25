"""A plan's details: owner, assignments, attachments and record info."""

import frappe
from frappe import _
from frappe.desk.form import assign_to

from emc_planner.commercial.api.activity import full_name, get_plan
from emc_planner.commercial.services import permissions
from emc_planner.commercial.services.workspace import linked_documents
from emc_planner.commercial.api.linking import plan_links

PLAN = "Commercial Planner"


def get_details_data(plan):
	doc = get_plan(plan)
	todos = frappe.get_all(
		"ToDo",
		filters={"reference_type": PLAN, "reference_name": plan, "status": "Open"},
		fields=["name", "allocated_to", "description", "owner", "creation"],
	)
	files = frappe.get_all(
		"File",
		filters={"attached_to_doctype": PLAN, "attached_to_name": plan},
		fields=["name", "file_name", "file_url", "is_private", "file_size", "owner", "creation"],
		order_by="creation desc",
	)
	return {
		"assignees": [
			{**t, "full_name": full_name(t.allocated_to), "image": frappe.db.get_value("User", t.allocated_to, "user_image"), "creation": str(t.creation)}
			for t in todos
		],
		"attachments": [{**f, "creation": str(f.creation), "owner_full_name": full_name(f.owner)} for f in files],
		"owner": {"user": doc.plan_owner, "full_name": full_name(doc.plan_owner)} if doc.plan_owner else None,
		"created": {"by": doc.owner, "by_full_name": full_name(doc.owner), "on": str(doc.creation)},
		"modified": {"by": doc.modified_by, "by_full_name": full_name(doc.modified_by), "on": str(doc.modified)},
		"linked": linked_documents(doc),
		"links": plan_links(doc),
		"can": {
			"write": bool(frappe.has_permission(PLAN, "write", doc=doc)),
		},
	}


@frappe.whitelist()
def get_details(plan: str):
	return get_details_data(plan)


@frappe.whitelist()
def assign(plan: str, user):
	get_plan(plan, "write")
	assign_to.add({"doctype": PLAN, "name": plan, "assign_to": [user], "description": _("Review commercial plan {0}").format(plan)})
	return get_details_data(plan)


@frappe.whitelist()
def unassign(plan: str, user):
	get_plan(plan, "write")
	assign_to.remove(PLAN, plan, user)
	return get_details_data(plan)


@frappe.whitelist()
def users():
	"""The people a plan can be assigned to or owned by: enabled desk users, by name (as Desk's assign dialog offers)."""
	permissions.require(permissions.can_view_plans(), _("You do not have access to Commercial Planner"))
	return frappe.get_all("User", filters={"enabled": 1, "user_type": "System User"}, fields=["name", "full_name", "user_image"], order_by="full_name asc")


@frappe.whitelist()
def set_owner(plan: str, user=None):
	"""Change the plan's owner: they are assigned it (see job.give_plan_to)."""
	doc = get_plan(plan, "write")
	doc.plan_owner = user or None
	doc.save()
	return get_details_data(plan)


@frappe.whitelist()
def remove_attachment(plan: str, file: str):
	get_plan(plan, "write")
	attached = frappe.db.get_value("File", file, ["attached_to_doctype", "attached_to_name"], as_dict=True)
	if not attached or (attached.attached_to_doctype, attached.attached_to_name) != (PLAN, plan):
		frappe.throw(_("That file is not attached to this plan"))
	frappe.delete_doc("File", file)
	return get_details_data(plan)
