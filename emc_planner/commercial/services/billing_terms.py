"""Payment terms of a job, read from the Sales Order's payment schedule (ERPNext's own terms, set on the quotation).
Each term is invoiced on its due date as a draft Sales Invoice, and client payments are drafts too. Finance approves
each draft, which submits it. The government invoice is still issued in the licensed invoicing software."""

import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

PLAN = "Commercial Planner"
SETTINGS = "Commercial Planner Settings"


def get_payment_entry(*args, **kwargs):
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry as make

	return make(*args, **kwargs)


# ------------------------------------------------------------------ terms and their invoices
def terms(order_name):
	"""The Sales Order's payment terms, in order. ERPNext gives an order without a template one unnamed row for the
	whole amount: that is not a term, so it is left out and the order is billed by hand."""
	rows = frappe.get_all(
		"Payment Schedule",
		{"parenttype": "Sales Order", "parent": order_name},
		["name", "payment_term", "description", "due_date", "invoice_portion", "payment_amount"],
		order_by="idx",
	)
	return [row for row in rows if row.payment_term or row.description]


def term_key(row):
	"""ERPNext keys a schedule row by its payment term. A row without one is matched by its description, and an
	order's row with neither by its own name, which the invoice row carries as its description."""
	return row.payment_term or row.description or row.name


def invoice_of_term(order_name, term):
	"""The live Sales Invoice that bills a term of the order, draft or approved."""
	for name in set(frappe.get_all("Sales Invoice Item", {"sales_order": order_name}, pluck="parent")):
		if frappe.db.get_value("Sales Invoice", name, "docstatus") == 2:
			continue
		schedule = frappe.get_all("Payment Schedule", {"parenttype": "Sales Invoice", "parent": name}, ["name", "payment_term", "description"])
		if any(term_key(row) == term_key(term) for row in schedule):
			return name
	return None


def invoice_due(plan_name):
	"""Draft an invoice for every term due today or earlier that is not invoiced yet. Needs the Sales Order submitted."""
	plan = frappe.get_doc(PLAN, plan_name)
	if not plan.sales_order or frappe.db.get_value("Sales Order", plan.sales_order, "docstatus") != 1:
		return []
	order = frappe.get_doc("Sales Order", plan.sales_order)
	today = getdate(nowdate())
	created = []
	for term in terms(order.name):
		if not term.due_date or getdate(term.due_date) > today or invoice_of_term(order.name, term):
			continue
		created.append(make_invoice(plan, order, term, today).name)
	return created


def make_invoice(plan, order, term, today):
	item = frappe.db.get_single_value(SETTINGS, "default_service_item")
	if not item:
		frappe.throw(_("Set a Default Service Item in Commercial Planner Settings first"))
	due = max(getdate(term.due_date), today)
	return frappe.get_doc(
		{
			"doctype": "Sales Invoice",
			"customer": order.customer,
			"company": order.company,
			"currency": order.currency,
			"posting_date": today,
			"due_date": due,
			"project": plan.project,
			"update_stock": 0,
			"allocate_advances_automatically": 1,  # the order's approved advances are applied to the draft on save
			"payment_schedule": [
				{"payment_term": term.payment_term, "description": term.description or term.name, "due_date": due, "invoice_portion": 100, "payment_amount": flt(term.payment_amount)}
			],
			"items": [
				{
					"item_code": item,
					"sales_order": order.name,  # ERPNext finds the order's advances through its invoice lines
					"qty": 1,
					"rate": flt(term.payment_amount),
					"description": f"{term.description} ({flt(term.invoice_portion):g}% of {order.name})",
				}
			],
		}
	).insert()


def invoice_due_all():
	"""Daily: draft the due terms of every plan with a submitted Sales Order."""
	for name in frappe.get_all(PLAN, {"sales_order": ["is", "set"]}, pluck="name"):
		try:
			invoice_due(name)
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title=_("Commercial Planner could not invoice payment terms"))


def plan_invoices(plan):
	"""Invoices of the job: the Sales Order's and any booked to the job's project, cancelled ones left out."""
	names = set(frappe.get_all("Sales Invoice Item", {"sales_order": plan.sales_order}, pluck="parent")) if plan.sales_order else set()
	if plan.project:
		names |= set(frappe.get_all("Sales Invoice", {"project": plan.project}, pluck="name"))
	return {name for name in names if frappe.db.get_value("Sales Invoice", name, "docstatus") != 2}


def require_invoice(plan, invoice):
	if invoice not in plan_invoices(plan):
		frappe.throw(_("{0} is not an invoice of {1}").format(invoice, plan.name))


def approve_invoice(plan_name, invoice):
	"""Finance approval of a draft invoice: submits it."""
	require_invoice(frappe.get_doc(PLAN, plan_name), invoice)
	doc = frappe.get_doc("Sales Invoice", invoice)
	if doc.docstatus != 0:
		frappe.throw(_("{0} is already approved").format(invoice))
	doc.check_permission("submit")
	doc.submit()
	return invoice


# ------------------------------------------------------------------ payments
def plan_payments(plan):
	"""Payment Entries of the job (against its invoices or its Sales Order), cancelled ones left out."""
	targets = list(plan_invoices(plan) | ({plan.sales_order} if plan.sales_order else set()))
	names = frappe.get_all("Payment Entry Reference", {"reference_name": ["in", targets]}, pluck="parent") if targets else []
	if not names:
		return []
	return frappe.get_all(
		"Payment Entry",
		{"name": ["in", list(set(names))], "docstatus": ["!=", 2]},
		["name", "docstatus", "posting_date", "paid_amount", "reference_no"],
		order_by="posting_date, name",
	)


def pending_amount(doctype, name):
	"""Amount that draft payments already book against a document, not yet approved."""
	return flt(
		frappe.db.sql(
			"""select coalesce(sum(ref.allocated_amount), 0) from `tabPayment Entry Reference` ref
			join `tabPayment Entry` pe on pe.name = ref.parent
			where ref.reference_doctype = %s and ref.reference_name = %s and pe.docstatus = 0""",
			(doctype, name),
		)[0][0]
	)


def register_payment(plan_name, invoice, amount, reference=None, posting_date=None):
	"""Draft Payment Entry from the client against one approved invoice. Finance approves it."""
	plan = frappe.get_doc(PLAN, plan_name)
	require_invoice(plan, invoice)
	if frappe.db.get_value("Sales Invoice", invoice, "docstatus") != 1:
		frappe.throw(_("Approve {0} before receiving payment").format(invoice))
	amount = flt(amount, 2)
	due = flt(frappe.db.get_value("Sales Invoice", invoice, "outstanding_amount")) - pending_amount("Sales Invoice", invoice)
	if amount <= 0 or amount > due:
		frappe.throw(_("Enter an amount from 0.01 up to the {0} still due on {1}").format(due, invoice))
	entry = get_payment_entry("Sales Invoice", invoice, party_amount=amount)
	return _draft_payment(entry, reference or invoice, posting_date)


def register_advance(plan_name, sales_order, amount, reference=None, posting_date=None):
	"""Draft advance from the client against the job's submitted Sales Order. Held once approved, until an invoice applies it."""
	plan = frappe.get_doc(PLAN, plan_name)
	if sales_order != plan.sales_order:
		frappe.throw(_("{0} is not the Sales Order of {1}").format(sales_order, plan.name))
	if frappe.db.get_value("Sales Order", sales_order, "docstatus") != 1:
		frappe.throw(_("Submit {0} first").format(sales_order))
	amount = flt(amount, 2)
	if amount <= 0:
		frappe.throw(_("Enter the advance amount"))
	entry = get_payment_entry("Sales Order", sales_order, party_amount=amount)
	return _draft_payment(entry, reference or sales_order, posting_date)


def approve_payment(plan_name, entry_name):
	"""Finance approval of a draft payment: submits it."""
	plan = frappe.get_doc(PLAN, plan_name)
	entry = frappe.get_doc("Payment Entry", entry_name)
	targets = plan_invoices(plan) | ({plan.sales_order} if plan.sales_order else set())
	if not {ref.reference_name for ref in entry.references} & targets:
		frappe.throw(_("{0} is not a payment of {1}").format(entry_name, plan.name))
	if entry.docstatus != 0:
		frappe.throw(_("{0} is already approved").format(entry_name))
	entry.check_permission("submit")
	entry.submit()
	return entry_name


def request_payment(plan_name, invoice):
	"""Payment Request (the letter asking the client to pay) for what an approved invoice still owes. Drafted, not sent:
	Desk prints it or submits it to send it."""
	from erpnext.accounts.doctype.payment_request.payment_request import make_payment_request

	plan = frappe.get_doc(PLAN, plan_name)
	require_invoice(plan, invoice)
	if frappe.db.get_value("Sales Invoice", invoice, "docstatus") != 1 or flt(frappe.db.get_value("Sales Invoice", invoice, "outstanding_amount")) <= 0:
		frappe.throw(_("{0} has nothing left to request").format(invoice))
	request = make_payment_request(dt="Sales Invoice", dn=invoice, submit_doc=0, payment_request_type="Inward", return_doc=1)
	if request.is_new():  # ERPNext saves the draft itself only when Accounts Settings says so
		request.insert()
	return request.name


def _draft_payment(entry, reference, posting_date):
	entry.reference_no = reference  # bank payments need a reference: the cheque or transfer number goes here
	entry.reference_date = posting_date or nowdate()
	entry.posting_date = posting_date or nowdate()
	entry.insert()
	return entry.name


# ------------------------------------------------------------------ status
def status(plan):
	"""Each term with its invoice, paid and outstanding amounts, the advances held, what awaits approval, and totals."""
	today = getdate(nowdate())
	order_total = flt(frappe.db.get_value("Sales Order", plan.sales_order, "grand_total")) if plan.sales_order else 0
	rows = [term_status(plan.sales_order, term, today) for term in terms(plan.sales_order)] if plan.sales_order else []
	advances = advances_of(plan)
	return {
		"terms": rows,
		"advances": advances,
		"awaiting_approval": awaiting_approval(plan),
		"contract": order_total,
		"invoiced": sum(row["amount"] for row in rows if row["sales_invoice"]),
		"collected": sum(row["paid"] for row in rows) + sum(flt(a.unallocated) for a in advances if a.docstatus == 1),
		"to_collect": sum(row["outstanding"] for row in rows),
		"overdue": sum(row["outstanding"] for row in rows if row["overdue"]),
	}


def term_status(order_name, term, today):
	invoice_name = invoice_of_term(order_name, term)
	inv = frappe.db.get_value("Sales Invoice", invoice_name, ["docstatus", "status", "grand_total", "outstanding_amount"], as_dict=True) if invoice_name else None
	amount = flt(term.payment_amount)
	approved = bool(inv and inv.docstatus == 1)
	outstanding = flt(inv.outstanding_amount) if approved else amount
	return {
		"name": term.name,
		"description": term.description,
		"percent": flt(term.invoice_portion),
		"due_date": term.due_date,
		"sales_invoice": invoice_name,
		"invoice_status": ("Draft" if inv.docstatus == 0 else inv.status) if inv else None,
		"amount": flt(inv.grand_total) if inv else amount,
		"paid": flt(inv.grand_total) - outstanding if approved else 0,
		"outstanding": outstanding,
		"overdue": bool(approved and outstanding > 0 and getdate(term.due_date) < today),
		"payments": payments_against("Sales Invoice", invoice_name) if invoice_name else [],
	}


def payments_against(doctype, name):
	return frappe.db.sql(
		"""select distinct pe.name, pe.docstatus, pe.posting_date, pe.paid_amount, pe.reference_no from `tabPayment Entry Reference` ref
		join `tabPayment Entry` pe on pe.name = ref.parent
		where ref.reference_doctype = %s and ref.reference_name = %s and pe.docstatus != 2 order by pe.posting_date, pe.name""",
		(doctype, name),
		as_dict=True,
	)


def advances_of(plan):
	"""Advances from the client: payments on the Sales Order, or applied to the job's invoices. ERPNext moves an
	advance from the order onto the invoice it applies to, so both places are looked at."""
	names = set()
	if plan.sales_order:
		names |= set(frappe.get_all("Payment Entry Reference", {"reference_doctype": "Sales Order", "reference_name": plan.sales_order}, pluck="parent"))
	invoices = list(plan_invoices(plan))
	if invoices:
		names |= set(frappe.get_all("Sales Invoice Advance", {"parent": ["in", invoices], "reference_type": "Payment Entry"}, pluck="reference_name"))
	if not names:
		return []
	rows = frappe.get_all(
		"Payment Entry",
		{"name": ["in", list(names)], "docstatus": ["!=", 2], "payment_type": "Receive"},
		["name", "docstatus", "posting_date", "paid_amount", "reference_no"],
		order_by="posting_date, name",
	)
	for row in rows:
		applied = frappe.db.sql(
			"""select coalesce(sum(adv.allocated_amount), 0) from `tabSales Invoice Advance` adv
			join `tabSales Invoice` si on si.name = adv.parent
			where adv.reference_type = 'Payment Entry' and adv.reference_name = %s and si.docstatus = 1""",
			row.name,
		)[0][0]
		row.unallocated = flt(row.paid_amount) - flt(applied) if row.docstatus == 1 else 0  # held until an invoice applies it
	return rows


def awaiting_approval(plan):
	"""Draft invoices and draft payments of the job, for finance to approve."""
	invoices = [
		{"doctype": "Sales Invoice", "name": name, "amount": flt(frappe.db.get_value("Sales Invoice", name, "grand_total"))}
		for name in plan_invoices(plan)
		if frappe.db.get_value("Sales Invoice", name, "docstatus") == 0
	]
	payments = [
		{"doctype": "Payment Entry", "name": row.name, "amount": flt(row.paid_amount)}
		for row in plan_payments(plan)
		if row.docstatus == 0
	]
	return invoices + payments
