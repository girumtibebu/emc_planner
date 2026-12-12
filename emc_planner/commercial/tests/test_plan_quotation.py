from types import SimpleNamespace

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from emc_planner.commercial.services import job, quote_sync

PLAN = "Commercial Planner"
VERSION = "Commercial Planner Version"


class TestPlanQuotation(IntegrationTestCase):
	"""A plan with no Quotation gets its client lines from one made for it in Desk."""

	def setUp(self):
		frappe.set_user("Administrator")

	def test_quotation_made_from_a_plan_without_one_joins_it(self):
		company = frappe.db.get_single_value("Global Defaults", "default_company") or "Eternal Media and Communication"
		customer = frappe.get_all("Customer", pluck="name", limit=1)[0]
		plan = frappe.get_doc({"doctype": PLAN, "title": "_No quotation yet", "company": company, "currency": "ETB", "customer": customer, "created_from": "Manual"}).insert()
		values = job.new_quotation_values(plan.name)
		self.assertEqual((values["cp_plan"], values["party_name"], values["quotation_to"]), (plan.name, customer, "Customer"))

		item = frappe.get_all("Item", {"disabled": 0, "is_stock_item": 0}, pluck="name", limit=1)[0]
		quotation = frappe.get_doc(
			{"doctype": "Quotation", "print_signature": "Eternal Test Signature", "transaction_date": nowdate(), "valid_till": add_days(nowdate(), 30),
			 "items": [{"item_code": item, "qty": 1, "rate": 1000}], **values}
		).insert()
		self.assertEqual(frappe.db.get_value(PLAN, plan.name, "quotation"), quotation.name)
		self.assertTrue(frappe.db.exists(VERSION, {"planning": plan.name, "status": "Working", "source_name": quotation.name}))
		with self.assertRaises(frappe.ValidationError):
			job.new_quotation_values(plan.name)  # it has one now

	def test_no_client_lines_without_a_quotation(self):
		empty = SimpleNamespace(items=[SimpleNamespace(row_key="c1", row_type="Category")])
		with self.assertRaises(frappe.ValidationError):
			quote_sync.check_no_new_client_lines(empty, [{"op": "add", "values": {"row_type": "Category"}}])
		with self.assertRaises(frappe.ValidationError):
			quote_sync.check_no_new_client_lines(empty, [{"op": "duplicate", "row_key": "c1"}])
		quote_sync.check_no_new_client_lines(empty, [{"op": "add", "parent_key": "c1", "values": {"row_type": "Cost Item"}}])
