"""Finance page: read the plan's money, and draft ERPNext documents from it. Drafting needs the user's own
ERPNext rights for that document (Sales Invoice, Purchase Invoice, Payment Entry, Journal Entry)."""

import json

import frappe
from frappe import _

from emc_planner.commercial.services import billing_terms, finance, permissions

PLAN = "Commercial Planner"


def require_plan(plan, ptype="read"):
	permissions.require(permissions.can_view_plans(), _("You do not have access to Commercial Planner"))
	frappe.has_permission(PLAN, ptype, doc=plan, throw=True)


@frappe.whitelist()
def get_finance(plan: str):
	require_plan(plan)
	return finance.overview(plan)


@frappe.whitelist(methods=["POST"])
def draft_sales_invoice(plan: str, sales_order: str):
	require_plan(plan, "write")
	return finance.draft_sales_invoice(plan, sales_order)


@frappe.whitelist(methods=["POST"])
def draft_purchase_invoice(plan: str, purchase_order: str):
	require_plan(plan, "write")
	return finance.draft_purchase_invoice(plan, purchase_order)


@frappe.whitelist(methods=["POST"])
def approve_purchase_order(plan: str, purchase_order: str):
	require_plan(plan, "write")
	return finance.approve_purchase_order(plan, purchase_order)


@frappe.whitelist(methods=["POST"])
def draft_advance(plan: str, purchase_order: str):
	require_plan(plan, "write")
	return finance.draft_advance(plan, purchase_order)


@frappe.whitelist(methods=["POST"])
def register_payment(plan: str, invoice: str, amount, reference=None, posting_date=None):
	require_plan(plan, "write")
	return billing_terms.register_payment(plan, invoice, amount, reference, posting_date)


@frappe.whitelist(methods=["POST"])
def request_payment(plan: str, invoice: str | None = None, term: str | None = None):
	require_plan(plan, "write")
	return billing_terms.request_payment(plan, invoice, term)


@frappe.whitelist(methods=["POST"])
def register_advance(plan: str, sales_order: str, amount, reference=None, posting_date=None):
	require_plan(plan, "write")
	return billing_terms.register_advance(plan, sales_order, amount, reference, posting_date)


@frappe.whitelist(methods=["POST"])
def approve_invoice(plan: str, invoice: str):
	require_plan(plan, "write")
	return billing_terms.approve_invoice(plan, invoice)


@frappe.whitelist(methods=["POST"])
def approve_payment(plan: str, entry: str):
	require_plan(plan, "write")
	return billing_terms.approve_payment(plan, entry)


@frappe.whitelist(methods=["POST"])
def record_expense(version: str, row_key, amount, description=None, posting_date=None):
	plan = frappe.db.get_value("Commercial Planner Version", version, "planning")
	require_plan(plan, "write")
	return finance.record_expense(version, row_key, amount, description, posting_date)
