import frappe
from frappe.utils import add_days, nowdate

from emc_planner.commercial.services import finance, workspace
from emc_planner.commercial.tests.test_finance import TestFinance, make_item, make_supplier

PLAN = "Commercial Planner"


class TestDocuments(TestFinance):
	"""The Documents tab lists purchasing and money documents too, not only the ones that name the project."""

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

	# the inherited finance tests run in test_finance
	for name in [n for n in dir(TestFinance) if n.startswith("test_")]:
		locals()[name] = None
