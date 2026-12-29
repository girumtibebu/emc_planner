import frappe

from emc_planner.commercial.api.planning import parse_list
from emc_planner.commercial.services import version as version_service
from emc_planner.commercial.services import workspace

VERSION = "Commercial Planner Version"


def refreshed(planning, versions):
	return workspace.get_workspace(planning, parse_list(versions))


@frappe.whitelist()
def create(
	planning: str,
	reason,
	from_version=None,
	template=None,
	version_name=None,
	stage=None,
	purpose=None,
	apply_source_changes=0,
	versions=None,
):
	"""Create a version (copy of `from_version`, defaults from `template`) and return the refreshed workspace."""
	new = version_service.create_version(
		planning,
		from_version=from_version,
		template=template,
		version_name=version_name,
		stage=stage,
		purpose=purpose,
		reason=reason,
		apply_source_changes=bool(int(apply_source_changes or 0)),
	)
	shown = (parse_list(versions) or []) + [new.name] if versions else None
	return {"version": new.name, "workspace": refreshed(planning, shown)}


def _revision(version):
	from emc_planner.commercial.services import permissions

	doc = frappe.get_doc(VERSION, version)
	frappe.has_permission("Commercial Planner", "write", doc=doc.planning, throw=True)
	permissions.require(permissions.can_view_plans(), frappe._("You cannot change budget revisions"))
	return doc


@frappe.whitelist(methods=["POST"])
def submit_revision(version: str, versions=None):
	"""Check the approval rule: approved at once, or locked until the approver decides."""
	from emc_planner.commercial.services import revisions

	doc = revisions.submit(_revision(version))
	return {"status": doc.revision_status, "workspace": refreshed(doc.planning, versions)}


@frappe.whitelist(methods=["POST"])
def approve_revision(version: str, versions=None):
	from emc_planner.commercial.services import revisions

	doc = revisions.approve(_revision(version))
	return {"status": doc.revision_status, "workspace": refreshed(doc.planning, versions)}


@frappe.whitelist(methods=["POST"])
def reject_revision(version: str, reason, versions=None):
	from emc_planner.commercial.services import revisions

	doc = revisions.reject(_revision(version), reason)
	return {"status": doc.revision_status, "workspace": refreshed(doc.planning, versions)}


@frappe.whitelist(methods=["POST"])
def add_to_sales_order(version: str, rows=None, versions=None):
	"""Add an approved change request's priced client lines to the won Sales Order (ERPNext Update Items)."""
	from emc_planner.commercial.services import change_requests

	doc = _revision(version)
	result = change_requests.add_to_sales_order(doc, parse_list(rows))
	return {**result, "workspace": refreshed(doc.planning, versions)}


@frappe.whitelist(methods=["POST"])
def bill_to_client(version: str, rows, versions=None):
	"""A draft Variation Sales Order for client lines added after agreement."""
	from emc_planner.commercial.services import revisions

	doc = _revision(version)
	order = revisions.bill_to_client(doc, parse_list(rows))
	return {"sales_order": order, "workspace": refreshed(doc.planning, versions)}


@frappe.whitelist()
def delete_block(version: str):
	"""Why a version cannot be deleted, with the documents behind it. None: it can."""
	from emc_planner.commercial.services import links

	return links.delete_block(_revision(version))


@frappe.whitelist(methods=["POST"])
def delete(version: str, versions=None):
	"""Delete a draft version. The version itself refuses when it must stay (see links.delete_block)."""
	from emc_planner.commercial.services import permissions

	doc = _revision(version)
	permissions.require_edit(doc)
	# whoever may edit a draft may delete it: the role itself has no delete right, which would open Desk's bulk delete
	frappe.delete_doc(VERSION, version, ignore_permissions=True)
	return refreshed(doc.planning, versions)
