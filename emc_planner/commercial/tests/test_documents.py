import frappe
from frappe.utils import add_days, nowdate

from emc_planner.commercial.services import finance, workspace
from emc_planner.commercial.tests import test_finance  # the module: importing the class would run its tests here again
from emc_planner.commercial.tests.test_finance import make_item, make_supplier

PLAN = "Commercial Planner"


class TestDocuments(test_finance.TestFinance):
	"""The Documents tab lists purchasing and money documents too, not only the ones that name the project."""

	_integration_test_case_class_setup_done = None  # inherited, it skips Frappe's rollback and the test data stays

	def test_purchases_invoices_and_payments_are_listed(self):
		plan, order = self.won()
		doc = frappe.get_doc(PLAN, plan)
		item = make_item("CP-TEST-SERVICE", stock=0)
		po = frappe.get_doc({
			"doctype": "Purchase Order", "company": doc.company, "supplier": make_supplier(), "currency": "ETB",
			"transaction_date": nowdate(), "schedule_date": add_days(nowdate(), 5),
			"items": [{"item_code": item, "qty": 1, "rate": 700, "schedule_date": add_days(nowdate(), 5), "project": doc.project}],
		}).insert()  # the project is on its row only
		po.submit()
		purchase_invoice = finance.draft_purchase_invoice(plan, po.name)
		advance = finance.draft_advance(plan, po.name)
		sales_invoice = finance.draft_sales_invoice(plan, order.name)
		listed = {(d["doctype"], d["name"]) for d in workspace.documents_of(frappe.get_doc(PLAN, plan))}
		for expected in [("Sales Order", order.name), ("Purchase Order", po.name), ("Purchase Invoice", purchase_invoice),
						 ("Payment Entry", advance), ("Sales Invoice", sales_invoice)]:
			self.assertIn(expected, listed)

		rows = {row["name"]: row for row in workspace.document_rows(frappe.get_doc(PLAN, plan))}
		self.assertEqual(rows[po.name]["party"], po.supplier_name)
		self.assertEqual(str(rows[po.name]["date"]), nowdate())
		self.assertEqual(rows[po.name]["total"], 700)
		self.assertEqual(rows[advance]["total"], frappe.db.get_value("Payment Entry", advance, "base_paid_amount"))
		self.assertEqual(rows[advance]["status"], "Draft")

	# the inherited finance tests run in test_finance
	for name in [n for n in dir(test_finance.TestFinance) if n.startswith("test_")]:
		locals()[name] = None
