"""Payment terms of a job, read from the Sales Order's payment schedule (ERPNext's own terms, set on the quotation).
Each term is invoiced on its due date as a draft Sales Invoice, and client payments are drafts too. Finance approves
each draft, which submits it. The government invoice is still issued in the licensed invoicing software."""

import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

from emc_planner.commercial.services import finance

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


def whole_order(order_name):
	"""The one unnamed row of an order without terms, or None. It is shown and requested like a term, never invoiced
	by the daily job."""
	rows = frappe.get_all(
		"Payment Schedule",
		{"parenttype": "Sales Order", "parent": order_name},
		["name", "payment_term", "description", "due_date", "invoice_portion", "payment_amount"],
	)
	if len(rows) != 1 or rows[0].payment_term or rows[0].description:
		return None
	return rows[0].update({"description": _("Whole order")})


def order_invoices(order_name):
	"""The live invoices of an order, draft or approved, the oldest first."""
	return frappe.get_all(
		"Sales Invoice",
		{"name": ["in", list({row.parent for row in billed_rows(order_name)})]},
		["name", "docstatus", "status", "due_date", "grand_total", "outstanding_amount"],
		order_by="posting_date, name",
	)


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


# ---------------------------------------------------- one order, billed once
def billed_rows(order_name, skip=None):
	"""What the live invoices of an order bill of it, draft or approved. `so_detail` is empty on a term's row."""
	return frappe.db.sql(
		"""select item.parent, item.so_detail, item.base_net_amount from `tabSales Invoice Item` item
		join `tabSales Invoice` invoice on invoice.name = item.parent
		where item.sales_order = %s and invoice.docstatus < 2 and invoice.is_return = 0 and invoice.name != %s""",
		(order_name, skip or ""),
		as_dict=True,
	)


def over_billed(order, rows):
	"""True when terms and order lines together bill more than the order. ERPNext limits lines and `invoice_of_term`
	limits terms, but neither sees the other."""
	if len({bool(row.so_detail) for row in rows}) < 2:
		return False
	allowance = flt(frappe.db.get_single_value("Accounts Settings", "over_billing_allowance"))
	return sum(flt(row.base_net_amount) for row in rows) > flt(order.base_net_total) * (1 + allowance / 100) + 1


def refuse_double_billing(invoice, method=None):
	"""Sales Invoice validate: a planned job's order is billed by its payment terms or by its lines, not by both."""
	if invoice.is_return:
		return
	for name in {row.sales_order for row in invoice.items if row.sales_order}:
		if not frappe.db.exists(PLAN, {"sales_order": name}):
			continue
		others = billed_rows(name, skip=invoice.name)
		order = frappe.db.get_value("Sales Order", name, ["name", "base_net_total"], as_dict=True)
		if over_billed(order, others + [row for row in invoice.items if row.sales_order == name]):
			frappe.throw(
				_("{0} would be invoiced twice. Its payment terms or lines are already on {1}. Delete the draft invoice you do not need, or change the amounts.").format(
					name, ", ".join(sorted({row.parent for row in others}))
				),
				title=_("Order already invoiced"),
			)


def fits(order, term):
	"""False when the order was billed by its lines and this term would go over it."""
	net = flt(order.base_net_total) * flt(term.payment_amount) / (flt(order.grand_total) or 1)
	return not over_billed(order, [*billed_rows(order.name), frappe._dict(so_detail=None, base_net_amount=net)])


def invoice_due(plan_name):
	"""Draft an invoice for every term due today or earlier that is not invoiced yet. Needs the Sales Order submitted."""
	plan = frappe.get_doc(PLAN, plan_name)
	if not plan.sales_order or frappe.db.get_value("Sales Order", plan.sales_order, "docstatus") != 1:
		return []
	order = frappe.get_doc("Sales Order", plan.sales_order)
	today = getdate(nowdate())
	created = []
	for term in terms(order.name):
		if not term.due_date or getdate(term.due_date) > today or invoice_of_term(order.name, term) or not fits(order, term):
			continue
		created.append(make_invoice(plan, order, term, today).name)
	return created


def included_taxes(order):
	"""The order's taxes for a term's invoice. The term's amount already holds them, so they are included in its rate:
	the total stays the term's, and only the net part is income. Fixed charges and per-item tax rates do not fit one
	line, so such an order's taxes become their real share of its net total."""
	by_share = any(tax.charge_type == "Actual" for tax in order.taxes) or any(frappe.parse_json(item.item_tax_rate or "{}") for item in order.items)
	rows = []
	for tax in order.taxes:
		row = {field: tax.get(field) for field in ("charge_type", "row_id", "account_head", "description", "cost_center", "rate")}
		if by_share:
			row.update(charge_type="On Net Total", row_id=None, rate=flt(tax.tax_amount_after_discount_amount) / flt(order.net_total) * 100)
		rows.append({**row, "included_in_print_rate": 1})
	return rows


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
			"taxes": included_taxes(order),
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


def refuse_same_payment(plan_name, doctype, name, amount, reference):
	"""Two part payments can wait together, but not two of one amount and reference: that is the same one again."""
	finance.refuse_second_draft(
		plan_name, "Payment Entry", "Payment Entry Reference",
		"line.reference_doctype = %s and line.reference_name = %s and abs(line.allocated_amount - %s) < 0.005 and doc.reference_no = %s",
		(doctype, name, amount, reference or name),
	)


def register_payment(plan_name, invoice, amount, reference=None, posting_date=None):
	"""Draft Payment Entry from the client against one approved invoice. Finance approves it."""
	plan = frappe.get_doc(PLAN, plan_name)
	require_invoice(plan, invoice)
	if frappe.db.get_value("Sales Invoice", invoice, "docstatus") != 1:
		frappe.throw(_("Approve {0} before receiving payment").format(invoice))
	amount = flt(amount, 2)
	refuse_same_payment(plan_name, "Sales Invoice", invoice, amount, reference)
	due = flt(flt(frappe.db.get_value("Sales Invoice", invoice, "outstanding_amount")) - pending_amount("Sales Invoice", invoice), 2)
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
	refuse_same_payment(plan_name, "Sales Order", sales_order, amount, reference)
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


def request_payment(plan_name, invoice=None, term=None):
	"""Payment Request (the letter asking the client to pay). Drafted in Desk, and never emailed: people print it.

	The client is asked before the invoice, so a term of the order is requested on the Sales Order. Once its invoice is
	approved, what that invoice still owes is requested. An order without terms is one row: an approved invoice that
	still owes comes first, then what is not invoiced. A second click gives the request the term has."""
	plan = frappe.get_doc(PLAN, plan_name)
	finance.version_service.lock_plan(plan_name)
	row = None
	if term:
		rows = [*terms(plan.sales_order), whole_order(plan.sales_order)] if plan.sales_order else []
		row = next((row for row in rows if row and row.name == term), None)
		if not row:
			frappe.throw(_("{0} is not a payment term of {1}").format(term, plan.name))
		if rows[-1]:
			invoice, row.payment_amount = owed_on_order(plan.sales_order)
		else:
			invoice = invoice_of_term(plan.sales_order, row)
		live = request_of_term(row.name, invoice)
		if live and live.status != "Paid":
			return live.name
		if invoice and frappe.db.get_value("Sales Invoice", invoice, "docstatus") == 0:
			invoice = None  # not issued yet: the order is what the client knows
		if live and not invoice:
			frappe.throw(_("{0} is already paid with {1}").format(row.description or row.payment_term, live.name))
	if not invoice:
		return request_on_order(plan, row, row.payment_amount if row else 0)
	require_invoice(plan, invoice)
	if frappe.db.get_value("Sales Invoice", invoice, "docstatus") != 1 or flt(frappe.db.get_value("Sales Invoice", invoice, "outstanding_amount")) <= 0:
		frappe.throw(_("{0} has nothing left to request").format(invoice))
	return new_request("Sales Invoice", invoice).name


def owed_on_order(order_name):
	"""(the first approved invoice that still owes, what the order has not invoiced yet)"""
	issued = [doc for doc in order_invoices(order_name) if doc.docstatus == 1]
	owing = next((doc.name for doc in issued if flt(doc.outstanding_amount) > 0), None)
	return owing, flt(frappe.db.get_value("Sales Order", order_name, "grand_total")) - sum(flt(doc.grand_total) for doc in issued)


def request_on_order(plan, term, amount):
	order = plan.sales_order
	if not order or frappe.db.get_value("Sales Order", order, "docstatus") != 1:
		frappe.throw(_("Submit the Sales Order before requesting payment"))
	if flt(amount, 2) <= 0:
		frappe.throw(_("{0} has nothing left to request").format(order))
	draft = frappe.db.get_value("Payment Request", {"reference_doctype": "Sales Order", "reference_name": order, "docstatus": 0})
	if draft and term:  # ERPNext would add this term to the draft of another one
		frappe.throw(_("Payment Request {0} is still a draft for this order. Submit or delete it first").format(draft))
	return new_request("Sales Order", order, amount, term).name


def new_request(doctype, name, amount=None, term=None):
	"""ERPNext's own request. Its term picker refuses an order that has any payment, so the term is put on here."""
	from erpnext.accounts.doctype.payment_request.payment_request import make_payment_request

	request = make_payment_request(
		dt=doctype, dn=name, submit_doc=0, payment_request_type="Inward", return_doc=1,
		recipient_id=frappe.db.get_value(doctype, name, "contact_email"),  # without it ERPNext takes the document's owner
	)
	if amount:  # never over what the order still owes
		request.grand_total = min(flt(amount), flt(request.grand_total))
	if term:
		request.set("payment_reference", [{
			"payment_schedule": term.name, "payment_term": term.payment_term, "description": term.description,
			"due_date": term.due_date, "amount": request.grand_total, "currency": request.currency,
		}])
	request.mute_email = 1  # ERPNext emails the client on submit, and hides this field in Desk
	request.transaction_date = request.transaction_date or nowdate()  # ERPNext leaves it empty
	if request.is_new():  # ERPNext saves the draft itself only when Accounts Settings says so
		request.insert()
	else:
		request.save()
	return request


def request_of_term(term, invoice=None):
	"""The newest live Payment Request of a term: on the order for this term, or on the term's invoice."""
	found = frappe.db.sql(
		"""select pr.name, pr.docstatus, pr.status from `tabPayment Request` pr
		left join `tabPayment Reference` line on line.parent = pr.name and line.parenttype = 'Payment Request'
		where pr.docstatus < 2 and (line.payment_schedule = %s or (pr.reference_doctype = 'Sales Invoice' and pr.reference_name = %s))
		order by pr.creation desc limit 1""",
		(term, invoice or ""),
		as_dict=True,
	)
	return found[0] if found else None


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
	whole = whole_order(plan.sales_order) if plan.sales_order and not rows else None
	advances = advances_of(plan)
	shown = rows
	if whole:
		whole = whole_status(plan.sales_order, whole, today)
		shown = [whole]
	return {
		"terms": rows,
		"whole_order": whole,
		"advances": advances,
		"awaiting_approval": awaiting_approval(plan),
		"contract": order_total,
		"invoiced": sum(row["amount"] for row in shown if row["sales_invoice"]),
		"collected": sum(row["paid"] for row in shown) + sum(flt(a.unallocated) for a in advances if a.docstatus == 1),
		"to_collect": sum(row["outstanding"] for row in shown),
		"overdue": sum(row["outstanding"] for row in shown if row["overdue"]),
	}


def whole_status(order_name, row, today):
	"""An order without terms as one row, over all its invoices: people make those by hand, so there may be several."""
	invoices = order_invoices(order_name)
	approved = [doc for doc in invoices if doc.docstatus == 1]
	owing = [doc for doc in approved if flt(doc.outstanding_amount) > 0]
	shown = (owing or approved[-1:] or invoices or [None])[0]
	paid = sum(flt(doc.grand_total) - flt(doc.outstanding_amount) for doc in approved)
	return {
		"name": row.name,
		"description": row.description,
		"percent": 100,
		"due_date": row.due_date,
		"sales_invoice": shown.name if shown else None,
		"invoice_status": ("Draft" if shown.docstatus == 0 else shown.status) if shown else None,
		"amount": flt(row.payment_amount),
		"paid": paid,
		"outstanding": max(flt(flt(row.payment_amount) - paid, 2), 0),
		"overdue": any(getdate(doc.due_date) < today for doc in owing),
		"payments": payments_against("Sales Invoice", shown.name) if shown else [],
		"request": request_of_term(row.name, shown.name if shown else None),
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
		"request": request_of_term(term.name, invoice_name),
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
