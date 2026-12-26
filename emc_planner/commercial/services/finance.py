"""The plan's money in one place: client billing, supplier invoices and payments, and line expenses.

The planner only drafts ERPNext documents, already linked to the plan's orders, Project and lines;
finance reviews and submits them in Desk. Everything here is read from ERPNext, so it is always current."""

import frappe
from frappe import _
from frappe.model.workflow import get_workflow_name
from frappe.utils import flt, nowdate

from emc_planner.commercial.services import version as version_service

PLAN = "Commercial Planner"
VERSION = "Commercial Planner Version"
EXPENSE = "Commercial Planner Expense"
COST_ROWS = ("Cost Item", "Adjustment")


def mapper(module, name):
	"""ERPNext 17 moved document mappers into the doctype's mapper.py; ERPNext 16 keeps them in the doctype module."""
	try:
		return frappe.get_attr(f"{module}.mapper.{name}")
	except (ImportError, AttributeError):
		return frappe.get_attr(f"{module}.{module.rsplit('.', 1)[1]}.{name}")


def refuse_second_draft(plan_name, doctype, child, condition, values):
	"""A repeated click must not draft the same document twice. `condition` is on `line` (the child row) and `doc`.
	Read `for update` after the lock, so that a draft another request just made counts too."""
	version_service.lock_plan(plan_name)
	found = frappe.db.sql(
		f"""select doc.name from `tab{child}` line join `tab{doctype}` doc on doc.name = line.parent
		where doc.docstatus = 0 and {condition} limit 1 for update""",
		values,
	)
	if found:
		say_drafted(doctype, found[0][0])


def say_drafted(doctype, name):
	frappe.throw(_("{0} {1} is already drafted for this. Approve or delete it first").format(_(doctype), name))


# ------------------------------------------------------------------ what belongs to the plan
def sales_orders(plan):
	"""The won order and its variation orders."""
	from emc_planner.commercial.services import revisions

	names = [plan.sales_order] if plan.sales_order else []
	names += [name for name in revisions.variations(plan.name) if name not in names]
	return names


def purchase_orders(plan):
	"""POs raised from the plan's lines, plus any PO booked to its Project."""
	from emc_planner.commercial.services import actuals

	names = {line.purchase_order for line in actuals.ordered_lines(plan.name)}
	if plan.project:
		names |= set(frappe.get_all("Purchase Order Item", {"project": plan.project, "docstatus": ["<", 2]}, pluck="parent"))
	return sorted(names)


# ------------------------------------------------------------------ client billing
def billing(plan):
	orders = sales_orders(plan)
	invoices = frappe.db.sql(
		"""select si.name, si.status, si.docstatus, si.posting_date, si.grand_total, si.outstanding_amount,
			si.currency, sum(item.base_net_amount) as amount
		from `tabSales Invoice Item` item join `tabSales Invoice` si on si.name = item.parent
		where si.docstatus < 2 and (item.sales_order in %(orders)s or si.project = %(project)s or item.project = %(project)s)
		group by si.name order by si.posting_date, si.name""",
		{"orders": tuple(orders) or ("",), "project": plan.project or "-"},
		as_dict=True,
	)
	submitted = [row for row in invoices if row.docstatus == 1]
	billed = sum(flt(row.amount) for row in submitted)
	collected = sum(flt(row.amount) * paid_share(row) for row in submitted)
	order_rows = [
		frappe.db.get_value(
			"Sales Order", name, ["name", "status", "docstatus", "base_net_total", "per_billed", "currency"], as_dict=True
		)
		for name in orders
	]
	return {
		"orders": [row for row in order_rows if row],
		"invoices": invoices,
		"billed": billed,
		"collected": collected,
		"drafts": sum(flt(row.amount) for row in invoices if row.docstatus == 0),
	}


def paid_share(invoice):
	total = flt(invoice.grand_total)
	return 1 - flt(invoice.outstanding_amount) / total if total else 0


def draft_sales_invoice(plan_name, sales_order):
	"""Draft Sales Invoice for what the order has not billed yet (ERPNext's Create > Sales Invoice)."""
	make_sales_invoice = mapper("erpnext.selling.doctype.sales_order", "make_sales_invoice")
	plan = frappe.get_doc(PLAN, plan_name)
	if sales_order not in sales_orders(plan):
		frappe.throw(_("{0} is not an order of {1}").format(sales_order, plan.name))
	if frappe.db.get_value("Sales Order", sales_order, "docstatus") != 1:
		frappe.throw(_("Submit {0} before billing it").format(sales_order))
	refuse_second_draft(plan_name, "Sales Invoice", "Sales Invoice Item", "line.sales_order = %s and doc.is_return = 0", (sales_order,))
	invoice = make_sales_invoice(sales_order)
	if not invoice.get("items"):
		frappe.throw(_("{0} is fully billed").format(sales_order))
	if plan.project and not invoice.get("project"):
		invoice.project = plan.project
	invoice.insert()
	return invoice.name


# ------------------------------------------------------------------ suppliers
def purchasing(plan):
	from emc_planner.commercial.services import sourcing

	internal = sourcing.divisions()
	rows = []
	for name in purchase_orders(plan):
		po = frappe.db.get_value(
			"Purchase Order",
			name,
			["name", "supplier", "status", "docstatus", "grand_total", "currency", "per_billed", "per_received", "advance_paid"],
			as_dict=True,
		)
		if not po:
			continue
		po.division = po.supplier in internal
		po.can_approve = po.docstatus == 0 and not get_workflow_name("Purchase Order")  # a workflow approves it in Desk
		invoices = frappe.db.sql(
			"""select distinct pi.name, pi.status, pi.docstatus, pi.grand_total, pi.outstanding_amount
			from `tabPurchase Invoice Item` item join `tabPurchase Invoice` pi on pi.name = item.parent
			where item.purchase_order = %s and pi.docstatus < 2 order by pi.name""",
			name,
			as_dict=True,
		)
		submitted = [inv for inv in invoices if inv.docstatus == 1]
		po.invoices = invoices
		po.invoiced = sum(flt(inv.grand_total) for inv in submitted)
		po.paid = sum(flt(inv.grand_total) - flt(inv.outstanding_amount) for inv in submitted)
		po.payments = frappe.db.sql(
			"""select distinct pe.name, pe.docstatus, pe.paid_amount from `tabPayment Entry Reference` ref
			join `tabPayment Entry` pe on pe.name = ref.parent
			where ref.reference_doctype = 'Purchase Order' and ref.reference_name = %s and pe.docstatus < 2""",
			name,
			as_dict=True,
		)
		rows.append(po)
	return rows


def require_plan_order(plan_name, purchase_order):
	plan = frappe.get_doc(PLAN, plan_name)
	if purchase_order not in purchase_orders(plan):
		frappe.throw(_("{0} is not an order of {1}").format(purchase_order, plan.name))
	if frappe.db.get_value("Purchase Order", purchase_order, "docstatus") != 1:
		frappe.throw(_("Submit {0} first").format(purchase_order))
	from emc_planner.commercial.services import sourcing

	supplier = frappe.db.get_value("Purchase Order", purchase_order, "supplier")
	if supplier in sourcing.divisions():
		frappe.throw(_("{0} is a division: use Settle division work on the Sourcing page, not an invoice or a payment").format(supplier))
	return plan


def approve_purchase_order(plan_name, purchase_order):
	"""Finance approval of a draft Purchase Order: submits it."""
	if purchase_order not in purchase_orders(frappe.get_doc(PLAN, plan_name)):
		frappe.throw(_("{0} is not an order of {1}").format(purchase_order, plan_name))
	po = frappe.get_doc("Purchase Order", purchase_order)
	if po.docstatus != 0:
		frappe.throw(_("{0} is already approved").format(purchase_order))
	if get_workflow_name("Purchase Order"):
		frappe.throw(_("{0} is approved through its workflow in Desk").format(purchase_order))
	po.check_permission("submit")
	parents = frappe.get_all("Commercial Planner Item", {"purchase_order": purchase_order, "parenttype": VERSION}, pluck="parent")
	versions = frappe.get_all(VERSION, {"name": ["in", parents]}, ["is_revision", "revision_status"]) if parents else []
	if versions and all(version.is_revision and version.revision_status != "Approved" for version in versions):
		frappe.throw(_("{0} comes from a change request that is not approved yet").format(purchase_order))
	po.submit()
	return purchase_order


def draft_purchase_invoice(plan_name, purchase_order):
	"""Draft Purchase Invoice for what the PO has not billed yet (ERPNext's Create > Purchase Invoice)."""
	make_purchase_invoice = mapper("erpnext.buying.doctype.purchase_order", "make_purchase_invoice")
	require_plan_order(plan_name, purchase_order)
	refuse_second_draft(plan_name, "Purchase Invoice", "Purchase Invoice Item", "line.purchase_order = %s and doc.is_return = 0", (purchase_order,))
	invoice = make_purchase_invoice(purchase_order)
	if not invoice.get("items"):
		frappe.throw(_("{0} is fully invoiced").format(purchase_order))
	invoice.insert()
	return invoice.name


def draft_advance(plan_name, purchase_order):
	"""Draft advance Payment Entry to the PO's supplier (ERPNext's Create > Payment)."""
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	require_plan_order(plan_name, purchase_order)
	refuse_second_draft(
		plan_name, "Payment Entry", "Payment Entry Reference", "line.reference_doctype = 'Purchase Order' and line.reference_name = %s", (purchase_order,)
	)
	payment = get_payment_entry("Purchase Order", purchase_order)
	if not payment.get("reference_no"):  # bank payments need a reference: finance replaces it with the cheque or transfer number
		payment.reference_no, payment.reference_date = purchase_order, nowdate()
	payment.insert()
	return payment.name


# ------------------------------------------------------------------ line expenses
def record_expense(version_name, row_key, amount, description, posting_date=None):
	"""Draft Journal Entry for a cost paid outside a PO (petty cash, per diem, a receipt), booked to the line.

	Debit: the line's expense account, on the plan's Project. Credit: the company's cash account, which
	finance changes when it was paid another way. The link keeps the cost on the line once submitted."""
	from emc_planner.commercial.services import budget, sourcing

	amount = flt(amount, 2)
	if amount <= 0:
		frappe.throw(_("Enter the amount spent"))
	version = frappe.get_doc(VERSION, version_name)
	row = next((r for r in version.items if r.row_key == row_key), None)
	if not row or row.row_type not in COST_ROWS:
		frappe.throw(_("Pick a cost line"))
	plan = frappe.get_doc(PLAN, version.planning)
	company = frappe.get_cached_doc("Company", plan.company)
	account = budget.expense_account(row.item_code, plan.company)
	if not account or not company.default_cash_account:
		frappe.throw(_("Set the Default Expense Account and Default Cash Account on company {0}").format(company.name))
	choices = (row.cost_center, sourcing.job_cost_center(plan, sourcing.settings()), company.cost_center)
	center = next((c for c in choices if c and frappe.get_cached_value("Cost Center", c, "company") == company.name), None)
	note = (description or "").strip() or row.description
	refuse_same_expense(plan.name, row_key, note, amount)
	entry = frappe.get_doc(
		{
			"doctype": "Journal Entry",
			"voucher_type": "Journal Entry",
			"company": company.name,
			"posting_date": posting_date or nowdate(),
			"user_remark": f"{plan.name} · {row.description}: {note}",
			"accounts": [
				{"account": account, "debit_in_account_currency": amount, "project": plan.project, "cost_center": center},
				{"account": company.default_cash_account, "credit_in_account_currency": amount, "cost_center": center},
			],
		}
	)
	entry.insert()
	frappe.get_doc(
		{"doctype": EXPENSE, "planning": plan.name, "row_key": row_key, "description": note, "amount": amount, "journal_entry": entry.name}
	).insert(ignore_permissions=True)
	return entry.name


def refuse_same_expense(plan_name, row_key, note, amount):
	"""Two receipts of one amount on a line are possible: their descriptions tell them apart."""
	version_service.lock_plan(plan_name)
	entries = frappe.db.sql(
		f"""select journal_entry from `tab{EXPENSE}`
		where planning = %s and row_key = %s and description = %s and abs(amount - %s) < 0.005 for update""",
		(plan_name, row_key, note, amount),
	)
	for (entry,) in entries:
		if entry and frappe.db.get_value("Journal Entry", entry, "docstatus", for_update=True) == 0:
			say_drafted("Journal Entry", entry)


def expenses(plan):
	rows = frappe.get_all(EXPENSE, {"planning": plan.name}, ["name", "row_key", "description", "amount", "journal_entry", "creation"], order_by="creation desc")
	for row in rows:
		row.docstatus = frappe.db.get_value("Journal Entry", row.journal_entry, "docstatus") if row.journal_entry else None
	return [row for row in rows if row.docstatus is not None]


def line_expense_entries(plan):
	"""{journal entry: (row_key, description)} for the plan's submitted line expenses."""
	rows = frappe.get_all(EXPENSE, {"planning": plan.name}, ["row_key", "description", "journal_entry"])
	names = [row.journal_entry for row in rows if row.journal_entry]
	done = set(frappe.get_all("Journal Entry", {"name": ["in", names], "docstatus": 1}, pluck="name")) if names else set()
	return {row.journal_entry: (row.row_key, row.description) for row in rows if row.journal_entry in done}


# ------------------------------------------------------------------ the page
def overview(plan_name):
	plan = frappe.get_doc(PLAN, plan_name)
	from emc_planner.commercial.services import billing_terms

	return {
		"billing": billing(plan),
		"terms": billing_terms.status(plan),
		"purchasing": purchasing(plan),
		"expenses": expenses(plan),
		"currency": plan.currency,
	}
