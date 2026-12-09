import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, flt, nowdate

from emc_planner.commercial.api import planning as planning_api
from erpnext.selling.doctype.quotation.mapper import make_sales_order

from emc_planner.commercial.services import billing_terms
from emc_planner.commercial.tests.planner_setup import ensure_planner_settings
from emc_planner.commercial.tests.test_conversions import sales_order_from

PLAN = "Commercial Planner"
SETTINGS = "Commercial Planner Settings"
TEMPLATE = "CP Test Terms"


def ensure_template():
	"""ERPNext's own payment terms: 30% now, 40% in 20 days, 30% in 40 days."""
	if not frappe.db.exists("Payment Terms Template", TEMPLATE):
		frappe.get_doc({
			"doctype": "Payment Terms Template",
			"template_name": TEMPLATE,
			"terms": [
				{"description": "Advance", "invoice_portion": 30, "credit_days": 0, "due_date_based_on": "Day(s) after invoice date"},
				{"description": "On delivery", "invoice_portion": 40, "credit_days": 20, "due_date_based_on": "Day(s) after invoice date"},
				{"description": "Completion", "invoice_portion": 30, "credit_days": 40, "due_date_based_on": "Day(s) after invoice date"},
			],
		}).insert()
	return TEMPLATE


def quotation_in_lead_company():
	conf = frappe.get_single(SETTINGS)
	company = frappe.db.get_value("Cost Center", conf.lead_cost_center, "company")
	items = frappe.get_all("Item", {"disabled": 0, "is_stock_item": 0}, pluck="name", limit=2)
	quotation = frappe.get_doc({
		"doctype": "Quotation", "print_signature": "Eternal Test Signature", "currency": "ETB", "quotation_to": "Customer", "party_name": frappe.get_all("Customer", pluck="name", limit=1)[0],
		"company": company, "transaction_date": nowdate(), "valid_till": add_days(nowdate(), 30),
		"items": [{"item_code": code, "quantity": 1, "rate": rate} for code, rate in zip(items, (1000, 800))],
	}).insert()
	quotation.submit()
	return quotation


def order_on_terms(quotation, template):
	"""Sales Order made from the quotation, with ERPNext's payment terms template picked on the order (the quotation's
	template is not carried over, as in ERPNext)."""
	order = make_sales_order(quotation.name)
	order.payment_terms_template = template
	order.delivery_date = add_days(nowdate(), 10)
	for item in order.items:
		item.delivery_date = order.delivery_date
	return order.insert()


class TestBillingTerms(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		ensure_planner_settings()

	def won(self):
		"""A quotation won as a submitted Sales Order on the ERPNext payment terms template."""
		quotation = quotation_in_lead_company()
		plan = planning_api.open_for("Quotation", quotation.name)
		order = order_on_terms(quotation, ensure_template())
		order.submit()
		return plan, frappe.get_doc("Sales Order", order.name)

	def schedule(self, order):
		return frappe.get_all("Payment Schedule", {"parent": order.name, "parenttype": "Sales Order"}, ["name", "payment_amount", "due_date"], order_by="idx")

	def invoice(self, plan, index=0):
		return billing_terms.status(frappe.get_doc(PLAN, plan))["terms"][index]["sales_invoice"]

	def test_order_terms_are_the_payment_schedule(self):
		plan, order = self.won()
		rows = self.schedule(order)
		self.assertEqual([flt(r.payment_amount, 2) for r in rows], [flt(order.grand_total * p / 100, 2) for p in (30, 40, 30)])

	def test_due_term_is_drafted_when_the_order_is_submitted(self):
		plan, order = self.won()
		invoice = self.invoice(plan)
		self.assertEqual(frappe.db.get_value("Sales Invoice", invoice, "docstatus"), 0)  # a draft until finance approves it
		self.assertEqual(flt(frappe.db.get_value("Sales Invoice", invoice, "grand_total"), 2), flt(self.schedule(order)[0].payment_amount, 2))
		status = billing_terms.status(frappe.get_doc(PLAN, plan))
		self.assertEqual(status["terms"][0]["invoice_status"], "Draft")
		self.assertIsNone(status["terms"][1]["sales_invoice"])  # not due yet
		self.assertEqual([a["name"] for a in status["awaiting_approval"]], [invoice])

	def test_a_term_is_drafted_once_it_falls_due(self):
		plan, order = self.won()
		later = self.schedule(order)[1]
		self.assertEqual(billing_terms.invoice_due(plan), [])
		frappe.db.set_value("Payment Schedule", later.name, "due_date", nowdate())
		created = billing_terms.invoice_due(plan)
		self.assertEqual(len(created), 1)
		self.assertEqual(billing_terms.invoice_due(plan), [])  # never drafted twice

	def test_approved_invoice_and_payments_track_to_paid(self):
		plan, _order = self.won()
		invoice = self.invoice(plan)
		billing_terms.approve_invoice(plan, invoice)
		total = flt(frappe.db.get_value("Sales Invoice", invoice, "grand_total"))
		draft = billing_terms.register_payment(plan, invoice, total / 2, reference="CHQ-1")
		self.assertEqual(frappe.db.get_value("Payment Entry", draft, "docstatus"), 0)
		self.assertEqual(flt(frappe.db.get_value("Sales Invoice", invoice, "outstanding_amount"), 2), flt(total, 2))  # not counted until approved
		billing_terms.approve_payment(plan, draft)
		row = billing_terms.status(frappe.get_doc(PLAN, plan))["terms"][0]
		self.assertEqual((row["invoice_status"], flt(row["paid"], 2), flt(row["outstanding"], 2)), ("Partly Paid", flt(total / 2, 2), flt(total / 2, 2)))
		second = billing_terms.register_payment(plan, invoice, total / 2)
		billing_terms.approve_payment(plan, second)
		row = billing_terms.status(frappe.get_doc(PLAN, plan))["terms"][0]
		self.assertEqual((row["invoice_status"], flt(row["outstanding"], 2)), ("Paid", 0))
		self.assertEqual(len(row["payments"]), 2)

	def test_draft_payments_count_against_what_is_due(self):
		plan, _order = self.won()
		invoice = self.invoice(plan)
		billing_terms.approve_invoice(plan, invoice)
		total = flt(frappe.db.get_value("Sales Invoice", invoice, "grand_total"))
		billing_terms.register_payment(plan, invoice, total / 2)
		with self.assertRaises(frappe.ValidationError):
			billing_terms.register_payment(plan, invoice, total)  # more than the half still due

	def test_cannot_receive_payment_against_a_draft_invoice(self):
		plan, _order = self.won()
		with self.assertRaises(frappe.ValidationError):
			billing_terms.register_payment(plan, self.invoice(plan), 10)

	def test_advance_is_held_then_applied_to_the_next_invoice(self):
		plan, order = self.won()
		advance = billing_terms.register_advance(plan, order.name, 200, reference="TRF-9")
		billing_terms.approve_payment(plan, advance)
		status = billing_terms.status(frappe.get_doc(PLAN, plan))
		self.assertEqual([(flt(a.unallocated), a.reference_no) for a in status["advances"]], [(200, "TRF-9")])
		self.assertEqual(flt(status["collected"]), 200)  # held money counts as collected
		later = self.schedule(order)[1]
		frappe.db.set_value("Payment Schedule", later.name, "due_date", nowdate())
		invoice = billing_terms.invoice_due(plan)[0]  # the first term was drafted with the order
		billing_terms.approve_invoice(plan, invoice)
		self.assertEqual(flt(frappe.db.get_value("Sales Invoice", invoice, "outstanding_amount")), flt(order.grand_total * 0.4, 2) - 200)
		self.assertEqual(flt(billing_terms.status(frappe.get_doc(PLAN, plan))["advances"][0].unallocated), 0)

	def test_remaining_after_a_part_payment_is_requested_as_a_letter(self):
		plan, _order = self.won()
		invoice = self.invoice(plan)
		billing_terms.approve_invoice(plan, invoice)
		total = flt(frappe.db.get_value("Sales Invoice", invoice, "grand_total"))
		billing_terms.approve_payment(plan, billing_terms.register_payment(plan, invoice, total / 3))
		request = billing_terms.request_payment(plan, invoice)
		self.assertEqual(frappe.db.get_value("Payment Request", request, ["reference_doctype", "reference_name", "payment_request_type"]),
			("Sales Invoice", invoice, "Inward"))
		self.assertEqual(flt(frappe.db.get_value("Payment Request", request, "grand_total"), 2), flt(total - total / 3, 2))
		self.assertEqual(frappe.db.get_value("Payment Request", request, "docstatus"), 0)  # drafted, Desk prints or sends it

	def test_no_letter_for_a_draft_invoice(self):
		plan, _order = self.won()
		with self.assertRaises(frappe.ValidationError):
			billing_terms.request_payment(plan, self.invoice(plan))

	def test_finance_approves_only_this_jobs_documents(self):
		plan, _order = self.won()
		with self.assertRaises(frappe.ValidationError):
			billing_terms.approve_invoice(plan, "NOT-A-JOB-INVOICE")

	def test_without_a_template_nothing_is_drafted_automatically(self):
		quotation = quotation_in_lead_company()
		plan = planning_api.open_for("Quotation", quotation.name)
		order = sales_order_from(quotation)
		order.submit()
		self.assertEqual(billing_terms.invoice_due(plan), [])
		self.assertEqual(billing_terms.status(frappe.get_doc(PLAN, plan))["terms"], [])
