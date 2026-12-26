"""The client is asked to pay a term before its invoice: the Payment Request sits on the Sales Order.

Run: bench --site <site> run-tests --module emc_planner.commercial.tests.test_payment_request
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import flt, nowdate

from emc_planner.commercial.api import planning as planning_api
from emc_planner.commercial.services import billing_terms, finance, workspace
from emc_planner.commercial.tests import test_billing_terms  # the module: importing the class would run its tests here again
from emc_planner.commercial.tests.test_conversions import sales_order_from

PLAN = "Commercial Planner"


class TestPaymentRequest(IntegrationTestCase):
	def setUp(self):
		test_billing_terms.TestBillingTerms.setUp(self)

	def won(self):
		return test_billing_terms.TestBillingTerms.won(self)

	def whole(self, plan):
		return billing_terms.status(frappe.get_doc(PLAN, plan))["whole_order"]

	def schedule(self, order):
		return test_billing_terms.TestBillingTerms.schedule(self, order)

	def test_terms_are_requested_on_the_order_before_any_invoice(self):
		plan, order = self.won()
		first, second, _third = self.schedule(order)
		request = frappe.get_doc("Payment Request", billing_terms.request_payment(plan, term=first.name))
		self.assertEqual((request.reference_doctype, request.reference_name, request.docstatus), ("Sales Order", order.name, 0))
		self.assertEqual(flt(request.grand_total, 2), flt(first.payment_amount, 2))
		self.assertEqual(str(request.transaction_date), nowdate())
		self.assertEqual(billing_terms.request_payment(plan, term=first.name), request.name)  # a second click opens the same one
		self.assertRaisesRegex(frappe.ValidationError, "still a draft", billing_terms.request_payment, plan, term=second.name)
		self.assertIn(request.name, [row["name"] for row in workspace.document_rows(frappe.get_doc(PLAN, plan))])

		with patch.object(type(request), "send_email") as send_email:
			request.submit()
		send_email.assert_not_called()
		billing_terms.approve_payment(plan, billing_terms.register_advance(plan, order.name, first.payment_amount, reference="CHQ-7"))
		row = billing_terms.status(frappe.get_doc(PLAN, plan))["terms"][0]
		self.assertEqual((row["request"].name, row["request"].status), (request.name, "Paid"))
		self.assertRaisesRegex(frappe.ValidationError, "already paid", billing_terms.request_payment, plan, term=first.name)

		later = frappe.get_doc("Payment Request", billing_terms.request_payment(plan, term=second.name))  # after a payment too
		self.assertEqual(flt(later.grand_total, 2), flt(second.payment_amount, 2))

	def test_an_order_with_no_terms_is_requested_for_what_it_owes(self):
		quotation = test_billing_terms.quotation_in_lead_company()
		plan = planning_api.open_for("Quotation", quotation.name)
		order = sales_order_from(quotation)
		order.submit()
		row = self.whole(plan)
		self.assertEqual((row["sales_invoice"], row["outstanding"]), (None, flt(order.grand_total, 2)))
		first = frappe.get_doc("Payment Request", billing_terms.request_payment(plan, term=row["name"]))
		self.assertEqual(self.whole(plan)["request"].name, first.name)
		self.assertEqual((first.reference_name, flt(first.grand_total, 2)), (order.name, flt(order.grand_total, 2)))
		first.delete()

		invoice = finance.draft_sales_invoice(plan, order.name)
		billing_terms.approve_invoice(plan, invoice)
		total = flt(frappe.db.get_value("Sales Invoice", invoice, "grand_total"))
		billing_terms.approve_payment(plan, billing_terms.register_payment(plan, invoice, total / 2))
		status = billing_terms.status(frappe.get_doc(PLAN, plan))
		self.assertEqual([flt(status[key], 2) for key in ("collected", "to_collect")], [flt(total / 2, 2)] * 2)
		half = frappe.get_doc("Payment Request", billing_terms.request_payment(plan, term=row["name"]))  # the invoice, not the whole order again
		self.assertEqual((half.reference_name, flt(half.grand_total, 2)), (invoice, flt(total / 2, 2)))
		half.delete()

		billing_terms.approve_payment(plan, billing_terms.register_payment(plan, invoice, total / 2))
		self.assertEqual(self.whole(plan)["outstanding"], 0)
		self.assertRaisesRegex(frappe.ValidationError, "nothing left", billing_terms.request_payment, plan, term=row["name"])
		self.assertEqual(billing_terms.invoice_due(plan), [])  # shown as a row, still never invoiced by itself

	def test_only_a_submitted_order_of_this_plan_is_requested(self):
		plan, _order = self.won()
		_other, other_order = self.won()
		self.assertRaises(frappe.ValidationError, billing_terms.request_payment, plan, term=self.schedule(other_order)[0].name)
