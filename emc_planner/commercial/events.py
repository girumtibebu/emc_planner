"""Document events: keep plans connected to the documents they follow. Never block the document."""

import frappe

from emc_planner.commercial.services import version as version_service


def guarded(action):
	"""Run `action`; on failure undo what it wrote and log it, instead of breaking the document's save (raise in tests)."""
	save_point = f"cp_{frappe.generate_hash(length=8)}"  # actions nest, so each has its own
	frappe.db.savepoint(save_point)
	try:
		action()
	except frappe.QueryDeadlockError:
		raise  # the database already dropped the whole transaction, the document's own save included
	except Exception:
		if frappe.flags.in_test:
			raise
		frappe.db.rollback(save_point=save_point)
		frappe.log_error(title="Commercial Planner could not follow a document")


def is_variation(doc):
	from emc_planner.commercial.services import revisions

	return bool(doc.flags.cp_variation) or revisions.is_variation(doc.name)


def sales_order_from_quotation(doc, method=None):
	from emc_planner.commercial.services import quote_sync

	guarded(lambda: quote_sync.carry_sections(doc))
	guarded(lambda: quote_sync.carry_payment_terms(doc))


def sales_order_created(doc, method=None):
	from emc_planner.commercial.services import revisions

	if doc.get("amended_from") and revisions.is_variation(doc.amended_from):
		guarded(lambda: revisions.follow_variation(doc))
		return
	if is_variation(doc):
		return  # a variation of a won job: it belongs to that plan already
	guarded(lambda: version_service.link_sales_order(doc.name))


def document_changed(doc, method=None):
	"""Quotation / Sales Order saved while unsubmitted: its workflow may have moved into or out of review."""
	from emc_planner.commercial.services import lifecycle

	if doc.doctype == "Sales Order" and is_variation(doc):
		return
	if doc.docstatus == 0:  # a Quotation's changes wait for the planner's Sync button; see sync_status
		guarded(lambda: lifecycle.document_changed(doc))


def quotation_submitted(doc, method=None):
	from emc_planner.commercial.services import lifecycle

	guarded(lambda: lifecycle.quotation_submitted(doc))


def sales_order_submitted(doc, method=None):
	from emc_planner.commercial.services import lifecycle, sourcing

	if is_variation(doc):
		guarded(lambda: variation_submitted(doc))
		return
	guarded(lambda: lifecycle.sales_order_submitted(doc))  # Agreed budget + Project first
	from emc_planner.commercial.services import job, profit_share

	guarded(lambda: job.deal_won(doc))
	guarded(lambda: sourcing.orders_for_sales_order(doc.name))
	plan = version_service.get_plan_for("Sales Order", doc.name)
	guarded(lambda: set_default_contingency(plan))
	guarded(lambda: push_agreed_budget(plan))
	guarded(lambda: profit_share.lock_rates(plan))
	guarded(lambda: invoice_due_terms(plan))


def invoice_due_terms(plan):
	from emc_planner.commercial.services import billing_terms

	if plan:
		billing_terms.invoice_due(plan)


def set_default_contingency(plan):
	from emc_planner.commercial.services import change_requests

	if plan:
		change_requests.default_contingency(plan)


def push_agreed_budget(plan):
	from emc_planner.commercial.services import budget

	if plan:
		budget.auto_push(plan)


def variation_submitted(doc):
	"""A billed variation was agreed: note it on the plan (the Agreed totals read it from the order)."""
	plan = doc.project and frappe.db.get_value("Commercial Planner", {"project": doc.project}, "name")
	if plan:
		frappe.get_doc("Commercial Planner", plan).add_comment("Info", f"Variation {doc.name} agreed with the client ({doc.net_total})")


def cost_document_changed(doc, method=None):
	"""A PO, Purchase Invoice or Journal Entry was submitted or cancelled: refresh the plans it touches."""
	from emc_planner.commercial.services import actuals, sourcing

	if doc.doctype == "Journal Entry":
		guarded(lambda: sourcing.settlement_changed(doc))
	guarded(lambda: actuals.sync_for_document(doc))


def task_changed(doc, method=None):
	"""ERPNext completes a Project from its tasks without saving it, so the Project's own event never runs."""
	from emc_planner.commercial.services import closing

	if doc.project and doc.has_value_changed("status"):
		guarded(lambda: closing.follow(doc.project))


def supplier_quotation_validate(doc, method=None):
	"""The one rule here that blocks on purpose: quotes against a planner RFQ keep its item list."""
	from emc_planner.commercial.services import sourcing

	sourcing.validate_supplier_quotation(doc)


def project_created(doc, method=None):
	if frappe.flags.get("in_job_planner"):  # the planner makes this Project's plan itself
		return
	guarded(lambda: version_service.link_project(doc.name))
	guarded(lambda: push_agreed_budget(version_service.get_plan_for("Project", doc.name)))


def project_deleted(doc, method=None):
	"""Project after_delete: its own activity types go with it, and its CRM Deal no longer has a job."""
	frappe.db.delete("EMC Event Activity", {"project": doc.name})
	if doc.get("crm_deal"):
		frappe.db.set_value("CRM Deal", {"bid_project": doc.name}, "bid_project", None, update_modified=False)


def line_document_deleted(doc, method=None):
	"""after_delete: a deleted draft or cancelled document frees the cost lines it was made for, also in a locked version."""
	from emc_planner.commercial.services import links

	field = links.LINE_FIELDS[doc.doctype]
	frappe.db.set_value("Commercial Planner Item", {field: doc.name}, field, None, update_modified=False)


def quotation_created(doc, method=None):
	from emc_planner.commercial.services import job

	if doc.get("amended_from") or doc.get("revision_of"):
		guarded(lambda: version_service.follow_amendment(doc.name))
	elif doc.get("cp_plan") and job.bid_plan(doc):  # made from its plan in the planner: the quotation joins it
		guarded(lambda: version_service.create_plan_from_quotation(doc.name))
	elif doc.get("crm_deal") and job.project_flow():  # Deal -> Quotation -> Project: the first quotation makes both
		guarded(lambda: job.create_planner(doc))
	elif job.bid_plan(doc):  # made from a Deal whose bid job is open: the quotation joins that plan
		guarded(lambda: version_service.create_plan_from_quotation(doc.name))


def deal_changed(doc, method=None):
	"""A CRM Deal moved: open, cancel or reopen its job. Never blocks the Deal."""
	from emc_planner.commercial.services import job

	guarded(lambda: job.deal_changed(doc))


def expense_entry_deleted(doc, method=None):
	"""Journal Entry after_delete: an expense that finance deletes takes its planner row along."""
	frappe.db.delete("Commercial Planner Expense", {"journal_entry": doc.name})
	line_document_deleted(doc)
