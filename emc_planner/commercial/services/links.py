"""Which plan a Desk document belongs to: the plan's own Quotation, Sales Order and Project, the documents the planner
raised (RFQs, bids, POs, settlements, variation orders), and any document that points at one of those."""

import frappe
from frappe import _

from emc_planner.commercial.services import permissions
from emc_planner.commercial.services.version import PLAN_FIELD, get_plan_for

VERSION = "Commercial Planner Version"
LINE_FIELDS = {
	"Request for Quotation": "rfq",
	"Supplier Quotation": "supplier_quotation",
	"Purchase Order": "purchase_order",
	"Journal Entry": "settlement",
	"Sales Order": "variation_order",
}
# fields on a document or its rows that point at a document the plan knows
REFERENCES = (
	("project", "Project"),
	("parent_project", "Project"),
	("project_name", "Project"),
	("sales_order", "Sales Order"),
	("against_sales_order", "Sales Order"),
	("prevdoc_docname", "Quotation"),
	("request_for_quotation", "Request for Quotation"),
	("supplier_quotation", "Supplier Quotation"),
	("purchase_order", "Purchase Order"),
	("purchase_invoice", "Purchase Invoice"),
	("sales_invoice", "Sales Invoice"),
)
REPLACE_ONLY = ("Quotation", "Project")
MAX_HOPS = 2  # e.g. Payment Entry -> Purchase Invoice -> Purchase Order


def find_plan(doctype, name, hops=0):
	if doctype in PLAN_FIELD:
		plan = get_plan_for(doctype, name)
		if plan:
			return plan
	if doctype == "Quotation":  # a revision joins the plan of the quotation it replaces, which keeps its cp_plan link
		plan = frappe.db.get_value("Quotation", name, "cp_plan")
		if plan and frappe.db.get_value("Commercial Planner", plan, "status") != "Cancelled":
			return plan
	plan = from_lines(doctype, name)
	if plan or doctype in PLAN_FIELD or hops >= MAX_HOPS or not frappe.db.exists(doctype, name):
		return plan  # the plan's own documents are linked directly or not at all
	doc = frappe.get_doc(doctype, name)
	for target, value in references(doc):
		if (target, value) != (doctype, name):
			plan = find_plan(target, value, hops + 1)
			if plan:
				return plan
	return None


def from_lines(doctype, name):
	field = LINE_FIELDS.get(doctype)
	if not field:
		return None
	found = frappe.db.sql(
		f"""select ver.planning from `tabCommercial Planner Item` item join `tab{VERSION}` ver on ver.name = item.parent
		where item.`{field}` = %s limit 1""",
		name,
	)
	return found[0][0] if found else None


def references(doc):
	"""(doctype, name) pairs the document and its rows point at, header first, without repeats."""
	seen = []
	for row in [doc, *doc.get_all_children()]:
		pairs = [(target, row.get(field)) for field, target in REFERENCES]
		for kind, value in (("reference_doctype", "reference_name"), ("reference_type", "reference_name")):
			pairs.append((row.get(kind), row.get(value)))
		for pair in pairs:
			if pair[0] and pair[1] and isinstance(pair[1], str) and pair not in seen:
				seen.append(pair)
	return seen


def live_documents(plan):
	"""The documents that still depend on this plan, as readable names: the submitted ones, and draft expenses."""
	found = {(doctype, plan.get(field)) for doctype, field in PLAN_FIELD.items() if doctype != "Project" and plan.get(field)}
	found |= line_documents(frappe.get_all(VERSION, {"planning": plan.name}, pluck="name"))
	expenses = frappe.get_all("Commercial Planner Expense", {"planning": plan.name, "journal_entry": ["is", "set"]}, pluck="journal_entry")
	live = [ref for ref in describe(found) if ref["status"] == "Submitted"]
	live += [ref for ref in describe({("Journal Entry", name) for name in expenses}) if ref["status"] != "Cancelled"]
	return [f"{_(ref['doctype'])} {ref['name']}" for ref in live]


def line_documents(versions):
	"""{(doctype, name)} of the documents the lines of these versions point at."""
	found = set()
	fields = {*LINE_FIELDS.items(), ("Sales Order", "added_to_order")}
	for doctype, field in fields if versions else ():
		rows = frappe.get_all("Commercial Planner Item", {"parent": ["in", versions], field: ["is", "set"]}, pluck=field, distinct=True)
		found.update((doctype, name) for name in rows)
	return found


def describe(documents):
	"""The documents that exist, each with its state."""
	result = []
	for doctype, name in sorted(documents):
		docstatus = frappe.db.get_value(doctype, name, "docstatus")
		if docstatus is not None:
			result.append({"doctype": doctype, "name": name, "status": ("Draft", "Submitted", "Cancelled")[docstatus]})
	return result


def delete_block(version):
	"""Why this version cannot be deleted on its own and the documents behind that, or None when it can."""
	label = f"V{version.version_no} {version.version_name}"
	source = {(version.source_doctype, version.source_name)} if version.source_name else set()
	others = frappe.db.get_values(
		VERSION, {"planning": version.planning, "name": ["!=", version.name]}, ["name", "source_name"], as_dict=True, for_update=True
	)
	used = line_documents([version.name])
	if version.status != permissions.EDITABLE_STATUS:
		reason = _("{0} is locked: {1}. Locked versions stay as the record of what was reviewed, offered or agreed.")
		return {"reason": reason.format(label, version.lock_reason or _(version.status)), "references": describe(source | used)}
	if version.reference_role:
		return {"reason": _("{0} is the {1} version of the plan.").format(label, _(version.reference_role)), "references": describe(source)}
	deleted_source = others and source and not describe(source)
	if not deleted_source and not any((other.source_name or None) == (version.source_name or None) for other in others):
		reason = _("{0} is the only version of its document.") if source else _("{0} is the only version of its kind in the plan.")
		return {"reason": reason.format(label), "references": describe(source)}
	only_here = [ref for ref in describe(used - line_documents([other.name for other in others])) if ref["status"] == "Submitted"]
	if only_here:
		return {"reason": _("{0} is the only version linked to these submitted documents.").format(label), "references": only_here}
	return None


def link_lock(plan, doctype):
	"""Why this link of the plan cannot change now, or None. Once the Sales Order is submitted the budget is made:
	costs, orders and invoices are found through the project, so another one would show another job's money."""
	order = plan.get_db_value("sales_order")
	if not order or frappe.db.get_value("Sales Order", order, "docstatus") != 1:
		return None
	if doctype == "Sales Order":
		return _("Submitted: the budget was made from it.")
	if doctype == "Quotation":
		return _("Locked: the Sales Order is submitted.")
	if doctype == "Project" and not permissions.has_any_role(permissions.ADMIN_ROLES):
		return _("Locked: only Commercial Management can change it.")
	return None


def check_link_change(plan, doctype, field, new):
	"""An empty link can always be filled. A quotation or project is replaced, never removed."""
	old = plan.get_db_value(field)
	if not old or old == new:
		return
	reason = link_lock(plan, doctype)
	if reason:
		frappe.throw(_("{0} {1} stays linked. {2}").format(_(doctype), frappe.bold(old), reason))
	if not new and doctype in REPLACE_ONLY:
		frappe.throw(_("{0} {1} cannot be unlinked. Change it to the right one instead.").format(_(doctype), frappe.bold(old)))
