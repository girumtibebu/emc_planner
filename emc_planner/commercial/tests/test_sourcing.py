import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, flt, nowdate

from emc_planner.commercial.api import planning as planning_api
from emc_planner.commercial.services import finance, sourcing
from emc_planner.commercial.tests.planner_setup import ensure_cost_center, ensure_planner_settings
from emc_planner.commercial.tests.test_conversions import sales_order_from
from emc_planner.commercial.tests.test_finance import cost_lines, latest_version, make_supplier

VERSION = "Commercial Planner Version"
PLAN = "Commercial Planner"
SETTINGS = "Commercial Planner Settings"
DIVISION = "Studio Division"  # an internal division: its PO settles by Journal Entry


class TestSourcing(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		ensure_planner_settings()
		self.supplier = make_supplier()

	def sourced_quotation(self, submit=False):
		"""Two priced lines on different items, in the lead cost center's company (the POs and the JE need one company)."""
		conf = frappe.get_single(SETTINGS)
		company = frappe.db.get_value("Cost Center", conf.lead_cost_center, "company")
		items = frappe.get_all("Item", {"disabled": 0, "is_stock_item": 0}, pluck="name", limit=2)
		if len(items) < 2:
			self.skipTest("Needs two non-stock items")
		quotation = frappe.get_doc({
			"doctype": "Quotation", "print_signature": "Eternal Test Signature", "currency": "ETB", "quotation_to": "Customer", "party_name": frappe.get_all("Customer", pluck="name", limit=1)[0],
			"company": company, "transaction_date": nowdate(), "valid_till": add_days(nowdate(), 30),
			"items": [{"item_code": code, "quantity": 1, "rate": rate} for code, rate in zip(items, (1000, 800))],
		}).insert()
		if submit:
			quotation.submit()
		return quotation

	def planned(self):
		quotation = self.sourced_quotation()
		plan = planning_api.open_for("Quotation", quotation.name)
		return plan, latest_version(plan)

	def rfq_item_of(self, version, row_key):
		return next(row.rfq_item for row in cost_lines(version) if row.row_key == row_key)

	def won_with_suppliers(self, suppliers, submit=True):
		"""A submitted quotation won as a Sales Order whose lines are bought from suppliers[i] (submitted unless asked not to)."""
		quotation = self.sourced_quotation(submit=True)
		plan = planning_api.open_for("Quotation", quotation.name)
		order = sales_order_from(quotation)
		version = frappe.db.get_value(VERSION, {"planning": plan, "source_doctype": "Sales Order", "source_name": order.name})
		for row, supplier in zip(cost_lines(version), suppliers):
			sourcing.set_links(row, supplier=supplier, unit_cost=100, estimate_pct=0)
		if submit:
			order.submit()
		return plan, order, version

	def test_bid_prices_the_line_it_answers(self):
		_plan, version = self.planned()
		first, second = cost_lines(version)
		rfq = sourcing.send_rfq(version, [first.row_key, second.row_key], [self.supplier, DIVISION])
		bid = sourcing.enter_bid(version, rfq, self.supplier, {self.rfq_item_of(version, first.row_key): 300}, submit=1)
		self.assertEqual(frappe.db.get_value("Supplier Quotation", bid, "docstatus"), 1)
		sourcing.pull_quotes(version)
		priced = {row.row_key: row for row in cost_lines(version)}
		self.assertEqual(
			(priced[first.row_key].supplier, flt(priced[first.row_key].unit_cost), priced[first.row_key].supplier_quotation),
			(self.supplier, 300, bid),
		)
		self.assertNotEqual(priced[second.row_key].supplier, self.supplier)  # not quoted, so not priced

	def test_a_bid_cannot_change_the_requested_items_or_qty(self):
		_plan, version = self.planned()
		first, second = cost_lines(version)
		rfq = sourcing.send_rfq(version, [first.row_key, second.row_key], [self.supplier])
		bid = sourcing.enter_bid(version, rfq, self.supplier, {self.rfq_item_of(version, first.row_key): 300})
		quote = frappe.get_doc("Supplier Quotation", bid)
		quote.items[0].qty = 99
		with self.assertRaises(frappe.ValidationError):
			quote.save()

	def test_sales_order_raises_one_draft_po_per_supplier(self):
		plan, order, version = self.won_with_suppliers((self.supplier, self.supplier))
		pos = {row.purchase_order for row in cost_lines(version)}
		self.assertEqual(len(pos), 1)
		po = frappe.get_doc("Purchase Order", pos.pop())
		self.assertEqual((po.docstatus, po.supplier, len(po.items)), (0, self.supplier, 2))
		self.assertEqual(frappe.db.get_value(PLAN, plan, "sales_order"), order.name)

	def test_cancelled_po_frees_its_lines_to_be_ordered_again(self):
		_plan, _order, version = self.won_with_suppliers((self.supplier, self.supplier))
		old = cost_lines(version)[0].purchase_order
		po = frappe.get_doc("Purchase Order", old)
		po.submit()
		po.cancel()
		created = sourcing.create_purchase_orders(version)
		self.assertEqual(len(created), 1)
		self.assertNotEqual(created[0]["purchase_order"], old)
		self.assertEqual({row.purchase_order for row in cost_lines(version)}, {created[0]["purchase_order"]})

	def test_deleting_a_draft_po_or_request_frees_its_lines(self):
		_plan, _order, version = self.won_with_suppliers((self.supplier, self.supplier))
		old = cost_lines(version)[0].purchase_order
		frappe.delete_doc("Purchase Order", old)  # the lines of a locked version pointed at it
		self.assertEqual({row.purchase_order for row in cost_lines(version)}, {None})
		self.assertEqual(len(sourcing.create_purchase_orders(version)), 1)
		_plan, version = self.planned()
		rfq = frappe.get_doc("Request for Quotation", sourcing.send_rfq(version, [cost_lines(version)[0].row_key], [self.supplier]))
		self.assertRaises(frappe.ValidationError, frappe.delete_doc, "Request for Quotation", rfq.name)  # submitted
		rfq.reload()
		rfq.cancel()
		frappe.delete_doc("Request for Quotation", rfq.name)
		self.assertFalse(cost_lines(version)[0].rfq)

	def test_a_live_po_is_not_ordered_twice(self):
		_plan, _order, version = self.won_with_suppliers((self.supplier, self.supplier))
		self.assertRaises(frappe.ValidationError, sourcing.create_purchase_orders, version)  # nothing waiting: the draft PO holds both lines

	def test_a_line_is_ordered_only_while_its_po_is_live(self):
		_plan, _order, version = self.won_with_suppliers((self.supplier, self.supplier))
		self.assertTrue(sourcing.has_live_po(cost_lines(version)[0]))
		po = frappe.get_doc("Purchase Order", cost_lines(version)[0].purchase_order)
		po.submit()
		po.cancel()
		self.assertFalse(sourcing.has_live_po(cost_lines(version)[0]))

	def test_division_po_is_settled_by_a_journal_entry(self):
		_plan, _order, version = self.won_with_suppliers((DIVISION, DIVISION))
		po = cost_lines(version)[0].purchase_order
		frappe.get_doc("Purchase Order", po).submit()
		result = sourcing.settle_internal(version)
		self.assertEqual([row["purchase_order"] for row in result["settled"]], [po])
		self.assertEqual(frappe.db.get_value("Purchase Order", po, "status"), "Closed")
		self.assertEqual(frappe.db.get_value("Journal Entry", result["settled"][0]["journal_entry"], "docstatus"), 1)

	def settled_centers(self, project_center):
		"""(charged, credited) cost centers of a settled division PO, after checking the Sourcing page plans the same."""
		plan, _order, version = self.won_with_suppliers((DIVISION, DIVISION))
		frappe.db.set_value("Project", frappe.db.get_value(PLAN, plan, "project"), "cost_center", project_center)
		frappe.get_doc("Purchase Order", cost_lines(version)[0].purchase_order).submit()
		entry = frappe.get_doc("Journal Entry", sourcing.settle_internal(version)["settled"][0]["journal_entry"])
		charged = next(row.cost_center for row in entry.accounts if row.debit)
		credited = next(row.cost_center for row in entry.accounts if row.credit)
		planned = sourcing.get_sourcing(version)["cost_centers"]
		self.assertEqual([row["cost_center"] for row in planned], list(dict.fromkeys([charged, credited])))
		self.assertEqual(sum(row["revenue"] - row["cost"] for row in planned), 1800)  # the client price: moving work inside adds nothing
		return charged, credited

	def test_a_division_is_charged_to_the_projects_cost_center(self):
		conf = frappe.get_single(SETTINGS)
		division = sourcing.divisions(conf)[DIVISION]
		job = ensure_cost_center("CP Test Job")
		self.assertEqual(self.settled_centers(job), (job, division))
		self.assertEqual(self.settled_centers(None), (conf.lead_cost_center, division))  # the project has none
		self.assertEqual(self.settled_centers(division), (division, division))  # the division's own job

	def test_outside_costs_land_on_the_projects_cost_center(self):
		conf = frappe.get_single(SETTINGS)
		job = ensure_cost_center("CP Test Job")
		for project_center, expected in ((job, job), (None, conf.lead_cost_center)):
			plan, _order, version = self.won_with_suppliers((self.supplier, DIVISION))
			for row in cost_lines(version):  # drop the draft POs, to order again once the project has its cost center
				frappe.delete_doc("Purchase Order", row.purchase_order, force=True)
				sourcing.set_links(row, purchase_order=None, po_item=None, cost_center=None)
			frappe.db.set_value("Project", frappe.db.get_value(PLAN, plan, "project"), "cost_center", project_center)
			outside, division = cost_lines(version)
			expense = finance.record_expense(version, outside.row_key, 50, "Taxi")  # before the line has a PO
			self.assertEqual(set(frappe.get_all("Journal Entry Account", {"parent": expense}, pluck="cost_center")), {expected})
			sourcing.create_purchase_orders(version)
			outside, division = cost_lines(version)
			self.assertEqual(frappe.db.get_value("Purchase Order Item", {"parent": outside.purchase_order}, "cost_center"), expected)
			self.assertEqual(frappe.db.get_value("Purchase Order Item", {"parent": division.purchase_order}, "cost_center"), sourcing.divisions(conf)[DIVISION])

	def test_purchase_orders_raised_on_submit_use_the_departments_cost_center(self):
		if not (frappe.get_meta("Sales Order").has_field("department") and frappe.get_meta("Department").has_field("payroll_cost_center")):
			self.skipTest("Needs a department on Sales Order and HRMS's Payroll Cost Center")
		job = ensure_cost_center("CP Test Job")
		_plan, order, version = self.won_with_suppliers((self.supplier, self.supplier), submit=False)
		order.department = frappe.get_doc({"doctype": "Department", "department_name": "CP Test Job", "company": order.company, "payroll_cost_center": job}).insert().name
		order.submit()  # makes the Project, then its draft POs
		self.assertEqual(set(frappe.get_all("Purchase Order Item", {"parent": cost_lines(version)[0].purchase_order}, pluck="cost_center")), {job})

	def test_cancelled_division_po_is_not_waiting_for_settlement(self):
		_plan, _order, version = self.won_with_suppliers((DIVISION, DIVISION))
		po = frappe.get_doc("Purchase Order", cost_lines(version)[0].purchase_order)
		po.submit()
		po.cancel()
		self.assertEqual(sourcing.settle_internal(version), {"settled": [], "waiting_submit": []})

	def test_failed_purchase_orders_are_noted_on_the_plan(self):
		plan, order, version = self.won_with_suppliers((self.supplier, self.supplier), submit=False)
		lead = frappe.db.get_single_value(SETTINGS, "lead_cost_center")
		frappe.db.set_single_value(SETTINGS, "lead_cost_center", None)  # POs need the lead cost center
		try:
			order.submit()  # the Sales Order still submits
		finally:
			frappe.db.set_single_value(SETTINGS, "lead_cost_center", lead)
		self.assertEqual(frappe.db.get_value("Sales Order", order.name, "docstatus"), 1)
		notes = frappe.get_all("Comment", {"reference_doctype": PLAN, "reference_name": plan, "content": ["like", "%Purchase Orders were not raised%"]})
		self.assertEqual(len(notes), 1)
		self.assertFalse(any(row.purchase_order for row in cost_lines(version)))
