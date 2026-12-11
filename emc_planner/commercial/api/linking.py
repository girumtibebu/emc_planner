"""A plan's documents, linked after it was made.

A project with no plan picks the quotation or sales order its plan comes from, or starts an empty plan. A plan
changes or unlinks its Deal, Quotation, Sales Order or Project:
- Deal and Project only say whose job it is: they change any time.
- A different Quotation starts a new version from it (the latest version carried over, as for a revision); earlier
  versions stay. A plan with no quotation gets a first version from it.
- The Sales Order changes only while it is a draft: a submitted order has made the budget.
Each change is noted in the plan's activity. A document belongs to one plan at most (the plan's fields are unique).
"""

import frappe
from frappe import _

from emc_planner.commercial.api.activity import get_plan
from emc_planner.commercial.services import links, permissions
from emc_planner.commercial.services import version as version_service

PLAN = "Commercial Planner"
FIELDS = {"CRM Deal": "crm_deal", "Quotation": "quotation", "Sales Order": "sales_order", "Project": "project"}
PICKABLE = {"Quotation": "party_name", "Sales Order": "customer"}  # what a project's plan can come from


def plan_with(field, name):
	return frappe.db.get_value(PLAN, {field: name}, "name") if name else None


def check_document(doctype, name):
	if doctype not in FIELDS:
		frappe.throw(_("A plan does not link to a {0}.").format(_(doctype)))
	frappe.has_permission(doctype, "read", doc=name, throw=True)
	if frappe.get_meta(doctype).is_submittable and frappe.db.get_value(doctype, name, "docstatus") == 2:
		frappe.throw(_("{0} {1} is cancelled.").format(_(doctype), frappe.bold(name)))


@frappe.whitelist()
def project_link_options(project, doctype="Quotation", txt=None):
	"""Quotations or sales orders a project's plan can come from: the project's customer first, the newest next."""
	frappe.has_permission("Project", "read", doc=project, throw=True)
	permissions.require(permissions.can_view_plans(), _("You do not have access to Commercial Planner"))
	if doctype not in PICKABLE:
		frappe.throw(_("A project's plan comes from a quotation or a sales order."))
	party = PICKABLE[doctype]
	txt = (txt or "").strip()
	or_filters = [["name", "like", f"%{txt}%"], ["customer_name", "like", f"%{txt}%"]] if txt else None
	rows = frappe.get_list(
		doctype,
		filters={"docstatus": ["<", 2]},
		or_filters=or_filters,
		fields=["name", f"{party} as party", "customer_name", "grand_total", "currency", "status", "transaction_date"],
		order_by="transaction_date desc, creation desc",
		limit_page_length=30,
	)
	customer = frappe.db.get_value("Project", project, "customer")
	for row in rows:
		row.plan = links.find_plan(doctype, row.name)
		row.plan_project = frappe.db.get_value(PLAN, row.plan, "project") if row.plan else None
		row.transaction_date = str(row.transaction_date or "")
	rows.sort(key=lambda r: 0 if customer and r.party == customer else 1)  # stable: the newest stay first within each
	return rows


@frappe.whitelist(methods=["POST"])
def link_project(project, doctype=None, name=None):
	"""Give a project its plan: from a quotation or a sales order (its plan, or a new one), or an empty plan."""
	frappe.has_permission("Project", "write", doc=project, throw=True)
	permissions.require(permissions.can_view_plans(), _("You do not have access to Commercial Planner"))
	existing = plan_with("project", project)
	if existing:
		return existing
	if not doctype:
		frappe.has_permission(PLAN, "create", throw=True)
		return version_service.create_plan_from_project(project)
	if doctype not in PICKABLE:
		frappe.throw(_("A project's plan comes from a quotation or a sales order."))
	check_document(doctype, name)
	plan = links.find_plan(doctype, name)
	if not plan:
		frappe.has_permission(PLAN, "create", throw=True)
		plan = version_service.create_plan_from_quotation(name) if doctype == "Quotation" else version_service.link_sales_order(name)
	if not plan:
		frappe.throw(_("{0} could not be connected to a Commercial Planner record").format(name))
	get_plan(plan, "write")
	other = frappe.db.get_value(PLAN, plan, "project")
	if other and other != project:
		frappe.throw(_("{0} {1} belongs to plan {2}, which is already the plan of project {3}.").format(_(doctype), frappe.bold(name), plan, frappe.bold(other)))
	frappe.db.set_value(PLAN, plan, "project", project, update_modified=False)
	version_service.refresh_stage(plan)
	note(plan, _("linked project {0}, from {1} {2}").format(project, _(doctype), name))
	return plan


@frappe.whitelist(methods=["POST"])
def change_link(plan, doctype, name=None):
	"""Change or (no name) unlink one of the plan's documents. Returns what the Details page shows."""
	doc = get_plan(plan, "write")
	field = FIELDS.get(doctype) or frappe.throw(_("A plan does not link to a {0}.").format(_(doctype)))
	old, name = doc.get(field) or None, (name or "").strip() or None
	if old == name:
		return details(plan)
	if name:
		check_document(doctype, name)
		other = links.find_plan(doctype, name) if doctype in ("Quotation", "Sales Order") else plan_with(field, name)
		if other and other != plan:
			frappe.throw(_("{0} {1} is already linked to plan {2}.").format(_(doctype), frappe.bold(name), other))
	if doctype == "Quotation":
		change_quotation(plan, old, name)
	elif doctype == "Sales Order":
		change_sales_order(plan, old, name)
	else:
		frappe.db.set_value(PLAN, plan, field, name, update_modified=False)
	version_service.refresh_stage(plan)
	if old and name:
		note(plan, _("changed the {0} from {1} to {2}").format(_(doctype), old, name))
	else:
		note(plan, _("linked {0} {1}").format(_(doctype), name) if name else _("unlinked {0} {1}").format(_(doctype), old))
	return details(plan)


def change_quotation(plan, old, new):
	if old:
		frappe.db.set_value("Quotation", old, "cp_plan", None, update_modified=False)
	retitle(plan, old, new)
	if not new:
		frappe.db.set_value(PLAN, plan, "quotation", None, update_modified=False)
		return
	if old:  # as a revision: a new version from the latest one, bound to the new quotation
		version_service.follow_amendment(new, old_name=old)
		return
	quotation = frappe.get_doc("Quotation", new)
	frappe.db.set_value(PLAN, plan, "quotation", new, update_modified=False)
	frappe.db.set_value("Quotation", new, "cp_plan", plan, update_modified=False)
	first = version_service.new_first_version(plan, None, _("Working · {0}").format(new), "Quotation", "Estimate", None)
	first.source_doctype, first.source_name = "Quotation", new
	first.reason = _("Linked to quotation {0}").format(new)
	version_service.import_source_items(first, "Quotation Item", quotation.items)
	first.insert()


def retitle(plan, old, new):
	"""A title made from the old quotation ("Customer - SAL-QTN-…") follows the new one; a typed title stays."""
	title = frappe.db.get_value(PLAN, plan, "title") or ""
	if new and old and title.endswith(f" - {old}"):
		customer = frappe.db.get_value("Quotation", new, "customer_name") or title[: -len(old) - 3]
		frappe.db.set_value(PLAN, plan, "title", f"{customer} - {new}", update_modified=False)


def change_sales_order(plan, old, new):
	if old and frappe.db.get_value("Sales Order", old, "docstatus") == 1:
		frappe.throw(
			_("Sales Order {0} is submitted: the budget was made from it, so it stays linked. Amend it in the desk instead.").format(frappe.bold(old))
		)
	frappe.db.set_value(PLAN, plan, "sales_order", None, update_modified=False)
	if not new:
		return
	order = frappe.get_doc("Sales Order", new)
	frappe.db.set_value(PLAN, plan, "sales_order", new, update_modified=False)
	source = version_service.newest_version(plan)
	if source:  # as when an order is first linked: a Sales Order version from the latest thinking
		from emc_planner.commercial.services import lifecycle

		made = version_service.convert_version(
			source,
			version_name=_("Sales Order"),
			stage="Sales Order",
			purpose="Pricing",
			reason=_("Linked to Sales Order {0}").format(new),
			source_doctype="Sales Order",
			source_name=new,
			link_map={item.quotation_item: item.name for item in order.items if item.get("quotation_item")},
		)
		lifecycle.supersede(source, made.name)


def note(plan, text):
	frappe.get_doc(PLAN, plan).add_comment("Info", text)


def details(plan):
	from emc_planner.commercial.api.details import get_details_data

	return get_details_data(plan)


def plan_links(doc):
	"""For the Details page: each document the plan can link, what it is now, and whether it can change."""
	out = []
	for doctype, field in FIELDS.items():
		name = doc.get(field)
		locked = None
		if doctype == "Sales Order" and name and frappe.db.get_value("Sales Order", name, "docstatus") == 1:
			locked = _("Submitted: the budget was made from it.")
		status = frappe.db.get_value(doctype, name, "status") if name and frappe.get_meta(doctype).has_field("status") else None
		out.append({"doctype": doctype, "name": name, "status": status, "locked": locked})
	return out
