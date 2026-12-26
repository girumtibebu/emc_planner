"""Who may change the costs of a plan, and what a second click may not make twice.

Run: bench --site <site> run-tests --module emc_planner.commercial.tests.test_owner_rules
"""

import frappe
from frappe.utils import flt

from emc_planner.commercial.api import actuals as actuals_api
from emc_planner.commercial.api import planning as planning_api
from emc_planner.commercial.services import billing_terms, finance, sourcing
from emc_planner.commercial.tests import test_repeat_and_cancel, test_sourcing
from emc_planner.commercial.tests.test_finance import cost_lines, make_supplier
from emc_planner.commercial.tests.test_sourcing import DIVISION, PLAN, VERSION
from emc_planner.planner.test_job_access import make_user

Refused = frappe.ValidationError


def new_user(*roles):
	return make_user(f"{frappe.generate_hash(length=6)}@example.com", *roles)


class TestRoles(test_repeat_and_cancel.Base):
	def setUp(self):
		super().setUp()
		self.plan, self.order, self.version = self.won_with_suppliers((self.supplier, self.supplier))

	def raise_contingency(self, *roles, by=1000):
		frappe.set_user(new_user(*roles))
		plan = frappe.get_doc(PLAN, self.plan)
		plan.contingency = flt(plan.contingency) + by
		plan.save()

	def test_only_management_raises_the_contingency(self):
		frappe.db.set_value(PLAN, self.plan, "contingency", 500)
		self.assertRaises(frappe.PermissionError, self.raise_contingency, "Commercial Planner")
		self.raise_contingency("Commercial Planner", by=-100)  # lowering it approves nothing
		self.raise_contingency("Commercial Management")
		self.assertEqual(flt(frappe.db.get_value(PLAN, self.plan, "contingency")), 1400)

	def test_a_planner_cannot_start_a_plan_with_a_contingency(self):
		company = frappe.db.get_value(PLAN, self.plan, "company")
		values = {"doctype": PLAN, "title": "Own reserve", "company": company, "currency": "ETB"}
		frappe.set_user(new_user("Commercial Planner"))
		self.assertRaises(frappe.PermissionError, frappe.get_doc({**values, "contingency": 1}).insert)
		frappe.get_doc(values).insert()

	def test_a_projects_manager_reads_costs_and_changes_none(self):
		frappe.set_user(new_user("Projects Manager"))
		for doctype, name in ((PLAN, self.plan), (VERSION, self.version)):
			self.assertTrue(frappe.has_permission(doctype, "read", doc=name))
			self.assertFalse(frappe.has_permission(doctype, "write", doc=name))
		for doctype in ("Commercial Planner Actual", "Commercial Planner Expense"):
			self.assertTrue(frappe.has_permission(doctype, "read"))
			self.assertFalse(frappe.has_permission(doctype, "create"))
		self.assertRaises(frappe.PermissionError, actuals_api.add_manual, self.plan, 5)
		self.assertRaises(frappe.PermissionError, planning_api.apply_ops, self.version, [])

	def test_billed_amounts_show_to_commercial_roles_only(self):
		invoice = finance.draft_sales_invoice(self.plan, self.order.name)
		frappe.get_doc("Sales Invoice", invoice).submit()
		frappe.set_user(new_user("Projects Manager"))
		if frappe.has_permission("Sales Invoice", "read"):
			self.skipTest("Projects Manager reads invoices on this site")
		summary = planning_api.get_workspace(self.plan)["summary"]
		self.assertTrue(summary["estimate"])
		for key in ("billed", "collected", "actual_margin", "actual_margin_pct"):
			self.assertIsNone(summary[key])
		self.assertNotIn(invoice, [row["name"] for row in planning_api.get_documents(self.plan)])
		frappe.set_user(new_user("Projects Manager", "Commercial Planner"))
		self.assertTrue(planning_api.get_workspace(self.plan)["summary"]["billed"])
		self.assertIn(invoice, [row["name"] for row in planning_api.get_documents(self.plan)])


class TestSecondClick(test_repeat_and_cancel.Base):
	planned = test_sourcing.TestSourcing.planned

	def test_quotes_are_not_requested_twice(self):
		_plan, version = self.planned()
		first, second = cost_lines(version)
		other = make_supplier("CP Test Supplier 2")
		rfq = sourcing.send_rfq(version, [first.row_key], [self.supplier, DIVISION])
		for supplier in (self.supplier, DIVISION):
			self.assertRaisesRegex(Refused, rfq, sourcing.send_rfq, version, [first.row_key, second.row_key], [supplier])
		sourcing.send_rfq(version, [second.row_key], [self.supplier])  # another line
		sourcing.send_rfq(version, [first.row_key], [other])  # another supplier
		sourcing.enter_bid(version, rfq, self.supplier, {frappe.db.get_value("Request for Quotation Item", {"parent": rfq}, "name"): 300}, submit=1)
		sourcing.send_rfq(version, [first.row_key], [self.supplier])  # a new round after the bid

	def test_a_cancelled_request_can_be_sent_again(self):
		_plan, version = self.planned()
		first = cost_lines(version)[0]
		rfq = sourcing.send_rfq(version, [first.row_key], [self.supplier])
		frappe.get_doc("Request for Quotation", rfq).cancel()
		self.assertNotEqual(sourcing.send_rfq(version, [first.row_key], [self.supplier]), rfq)

	def test_a_finance_draft_is_made_once(self):
		plan, order, version = self.won_with_suppliers((self.supplier, self.supplier))
		po = cost_lines(version)[0].purchase_order
		frappe.get_doc("Purchase Order", po).submit()
		for draft in (finance.draft_purchase_invoice, finance.draft_advance):
			name = draft(plan, po)
			self.assertRaisesRegex(Refused, name, draft, plan, po)
		frappe.delete_doc("Payment Entry", name)
		finance.draft_advance(plan, po)  # free again once the draft is gone

		advance = billing_terms.register_advance(plan, order.name, 100, reference="TRF-1")
		self.assertRaisesRegex(Refused, advance, billing_terms.register_advance, plan, order.name, 100, "TRF-1")
		billing_terms.register_advance(plan, order.name, 100, reference="TRF-2")

		invoice = finance.draft_sales_invoice(plan, order.name)
		self.assertRaisesRegex(Refused, invoice, finance.draft_sales_invoice, plan, order.name)
		frappe.get_doc("Sales Invoice", invoice).submit()
		part = billing_terms.register_payment(plan, invoice, 50)
		self.assertRaisesRegex(Refused, part, billing_terms.register_payment, plan, invoice, 50)
		billing_terms.register_payment(plan, invoice, 60)

	def test_an_expense_is_recorded_once(self):
		_plan, _order, version = self.won_with_suppliers((self.supplier, self.supplier))
		key = cost_lines(version)[0].row_key
		entry = finance.record_expense(version, key, 50, "Taxi")
		self.assertRaisesRegex(Refused, entry, finance.record_expense, version, key, 50, "Taxi")
		finance.record_expense(version, key, 50, "Taxi back")
		frappe.delete_doc("Journal Entry", entry)  # the message offers this
		finance.record_expense(version, key, 50, "Taxi")
