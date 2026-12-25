import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, flt, nowdate

from emc_planner.commercial.api import planning as planning_api
from emc_planner.commercial.tests.test_finance import cost_lines, latest_version

SELLING = "Standard Selling"  # what the client pays: fills the Quotation's rate
BUYING = "Standard Buying"  # what we pay: the cost line's price
VERSION = "Commercial Planner Version"
PLAN = "Commercial Planner"
DEMO = {"CP-COST-LED-WALL": (1200, 700), "CP-COST-RIGGING": (300, 150)}  # item: (selling, costing)


def ensure_price_list(name, buying, selling):
	if not frappe.db.exists("Price List", name):
		frappe.get_doc({"doctype": "Price List", "price_list_name": name, "buying": buying, "selling": selling, "currency": "ETB"}).insert()


def ensure_item(code, selling, costing):
	"""A demo item with a selling price and a costing price in the two standard price lists."""
	if not frappe.db.exists("Item", code):
		doc = frappe.get_doc({
			"doctype": "Item", "item_code": code, "item_name": code, "is_stock_item": 0,
			"item_group": frappe.get_all("Item Group", {"is_group": 0}, pluck="name", limit=1)[0], "stock_uom": "Nos",
		})
		doc.name = code  # Items may be named by a series; the tests link by code
		doc.flags.name_set = True
		doc.insert()
	ensure_price_list(BUYING, buying=1, selling=0)  # ERPNext does not create it on every site
	ensure_price_list(SELLING, buying=0, selling=1)
	for price_list, rate in ((SELLING, selling), (BUYING, costing)):
		# Price lists default to USD: a currency mismatch converts the rates, so match the quotations (ETB).
		frappe.db.set_value("Price List", price_list, "currency", "ETB")
		name = frappe.db.get_value("Item Price", {"item_code": code, "price_list": price_list}, "name")
		if name:
			frappe.db.set_value("Item Price", name, "price_list_rate", rate)
		else:
			frappe.get_doc({"doctype": "Item Price", "item_code": code, "price_list": price_list, "price_list_rate": rate}).insert()
	return code


def quotation_for(items):
	"""A draft Quotation with no rates typed in: ERPNext fills each rate from the selling price list."""
	company = frappe.db.get_value("Cost Center", frappe.get_single("Commercial Planner Settings").lead_cost_center, "company")
	return frappe.get_doc({
		"doctype": "Quotation", "print_signature": "Eternal Test Signature", "currency": "ETB", "quotation_to": "Customer", "party_name": frappe.get_all("Customer", pluck="name", limit=1)[0],
		"company": company, "transaction_date": nowdate(), "valid_till": add_days(nowdate(), 30),
		"items": [{"item_code": code, "quantity": qty} for code, qty in items],
	}).insert()


class TestCosting(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		for code, (selling, costing) in DEMO.items():
			ensure_item(code, selling, costing)

	def test_quotation_rate_comes_from_the_selling_price_list(self):
		quotation = quotation_for([("CP-COST-LED-WALL", 2), ("CP-COST-RIGGING", 1)])
		self.assertEqual([flt(row.rate) for row in quotation.items], [1200, 300])
		self.assertEqual(flt(quotation.items[0].amount), 2400)

	def test_first_cost_line_starts_at_the_costing_price_not_the_selling_price(self):
		quotation = quotation_for([("CP-COST-LED-WALL", 2)])
		plan = planning_api.open_for("Quotation", quotation.name)
		first = cost_lines(latest_version(plan))[0]
		self.assertEqual((first.item_code, flt(first.unit_cost)), ("CP-COST-LED-WALL", 700))

	def test_a_new_cost_line_takes_the_costing_price_unless_one_is_typed(self):
		quotation = quotation_for([("CP-COST-LED-WALL", 2)])
		plan = planning_api.open_for("Quotation", quotation.name)
		version = latest_version(plan)
		category = next(row for row in frappe.get_doc(VERSION, version).items if row.row_type == "Category")
		added = planning_api.apply_ops(version, [
			{"op": "add", "temp_id": "a", "parent_key": category.row_key, "values": {"row_type": "Cost Item", "item_code": "CP-COST-RIGGING", "qty": 1, "description": "Rigging"}},
			{"op": "add", "temp_id": "b", "parent_key": category.row_key, "values": {"row_type": "Cost Item", "item_code": "CP-COST-RIGGING", "qty": 1, "unit_cost": 175, "description": "Rigging, agreed"}},
		])["created"]
		rows = {row.row_key: row for row in cost_lines(version)}
		self.assertEqual(flt(rows[added["a"]].unit_cost), 150)
		self.assertEqual(flt(rows[added["b"]].unit_cost), 175)

	def test_changing_the_selling_rate_on_the_quotation_leaves_the_costing_price(self):
		quotation = quotation_for([("CP-COST-LED-WALL", 2)])
		plan = planning_api.open_for("Quotation", quotation.name)
		quotation.reload()
		quotation.items[0].rate = 1350
		quotation.save()
		planning_api.sync_quotation(latest_version(plan))
		version = latest_version(plan)
		first = cost_lines(version)[0]
		self.assertEqual(flt(first.unit_cost), 700)  # the costing price did not move with the client's price
		category = next(row for row in frappe.get_doc(VERSION, version).items if row.row_type == "Category")
		self.assertEqual(flt(category.rate), 1350)


class TestEstimatedCost(IntegrationTestCase):
	"""An item with no cost of its own starts at its item group's share of the price."""

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.set_value("Item Group", {"ep_cost_pct": [">", 0]}, "ep_cost_pct", 0)
		self.parent = self.group("CP Estimate Parent", frappe.db.get_value("Item Group", {"lft": 1}), 60, is_group=1)
		self.child = self.group("CP Estimate Child", self.parent, 0)
		self.item = "CP-COST-NO-PRICE"
		ensure_item(self.item, 1000, 0)
		frappe.db.set_value("Item", self.item, {"item_group": self.child, "valuation_rate": 0})

	def group(self, name, parent, pct, is_group=0):
		if not frappe.db.exists("Item Group", name):
			frappe.get_doc({"doctype": "Item Group", "item_group_name": name, "parent_item_group": parent, "is_group": is_group}).insert()
		frappe.db.set_value("Item Group", name, "ep_cost_pct", pct)
		return name

	def plan(self, qty=2):
		self.quotation = quotation_for([(self.item, qty)])
		self.plan_name = planning_api.open_for("Quotation", self.quotation.name)
		return latest_version(self.plan_name)

	def line(self, version, **values):
		return next(row for row in cost_lines(version) if all(row.get(key) == value for key, value in values.items()))

	def test_the_nearest_group_with_a_percentage_counts(self):
		from emc_planner.commercial.services.cost_template import group_cost_pct

		self.assertEqual(group_cost_pct(self.item), 60)
		frappe.db.set_value("Item Group", self.child, "ep_cost_pct", 45)
		self.assertEqual(group_cost_pct(self.item), 45)
		frappe.db.set_value("Item Group", {"name": ["in", [self.parent, self.child]]}, "ep_cost_pct", 0)
		self.assertEqual(group_cost_pct(self.item), 0)

	def test_an_item_without_a_cost_starts_at_its_groups_share(self):
		version = self.plan()
		line = cost_lines(version)[0]
		self.assertEqual((flt(line.unit_cost), flt(line.estimate_pct), flt(line.cost_amount)), (600, 60, 1200))
		summary = planning_api.get_workspace(self.plan_name)["summary"]
		self.assertEqual((flt(summary["estimated_pct"]), summary["lines_without_cost"], flt(summary["margin"])), (100, 0, 40))

	def test_an_items_own_cost_comes_first(self):
		ensure_item("CP-COST-LED-WALL", *DEMO["CP-COST-LED-WALL"])
		frappe.db.set_value("Item", "CP-COST-LED-WALL", "item_group", self.child)
		plan = planning_api.open_for("Quotation", quotation_for([("CP-COST-LED-WALL", 1)]).name)
		line = cost_lines(latest_version(plan))[0]
		self.assertEqual((flt(line.unit_cost), flt(line.estimate_pct)), (700, 0))

	def test_without_a_percentage_the_line_has_no_cost(self):
		frappe.db.set_value("Item Group", self.parent, "ep_cost_pct", 0)
		self.assertEqual(flt(cost_lines(self.plan())[0].unit_cost), 0)
		self.assertEqual(planning_api.get_workspace(self.plan_name)["summary"]["lines_without_cost"], 1)

	def test_real_cost_lines_use_the_estimate_up(self):
		version = self.plan()
		first = cost_lines(version)[0]
		add = lambda cost: planning_api.apply_ops(version, [{"op": "add", "parent_key": first.parent_key, "values": {"row_type": "Cost Item", "description": f"Real {cost}", "qty": 1, "unit_cost": cost}}])
		add(500)
		self.assertEqual(flt(self.line(version, row_key=first.row_key).cost_amount), 700)
		self.assertEqual(flt(frappe.db.get_value(VERSION, version, "total_cost")), 1200)
		add(900)  # more than the estimate: only the real costs are left
		self.assertEqual(flt(self.line(version, row_key=first.row_key).cost_amount), 0)
		self.assertEqual(flt(frappe.db.get_value(VERSION, version, "total_cost")), 1400)

	def test_a_typed_cost_replaces_the_estimate(self):
		version = self.plan()
		key = cost_lines(version)[0].row_key
		planning_api.apply_ops(version, [{"op": "update", "row_key": key, "values": {"unit_cost": 850}}])
		self.assertEqual((flt(cost_lines(version)[0].unit_cost), flt(cost_lines(version)[0].estimate_pct)), (850, 0))

	def test_the_estimate_follows_the_price_until_the_quotation_was_sent(self):
		version = self.plan()
		self.quotation.reload()
		self.quotation.items[0].rate = 2000
		self.quotation.save()
		planning_api.sync_quotation(version)
		self.assertEqual(flt(cost_lines(version)[0].unit_cost), 1200)
		# an amended quotation: the lower price is a discount
		frappe.db.set_value("Quotation", self.quotation.name, "amended_from", self.quotation.name)
		self.quotation.reload()
		self.quotation.items[0].rate = 1500
		self.quotation.save()
		planning_api.sync_quotation(version)
		self.assertEqual(flt(frappe.db.get_value(VERSION, version, "total_selling")), 3000)
		self.assertEqual(flt(cost_lines(version)[0].unit_cost), 1200)

	def test_an_estimate_is_never_ordered_nor_shared(self):
		from unittest.mock import patch

		from emc_planner.commercial.services import profit_share, sourcing

		version = self.plan()
		supplier = frappe.get_all("Supplier", pluck="name", limit=1)[0]
		line = cost_lines(version)[0]
		frappe.db.set_value("Commercial Planner Item", line.name, "supplier", supplier)
		frappe.db.set_value(PLAN, self.plan_name, {"profit_share_locked": 1, "profit_share_floor_pct": 25, "profit_share_pct": 50})
		with patch.object(sourcing, "divisions", return_value={supplier: {}}):
			self.assertEqual(profit_share.division_shares(version), {})
			frappe.db.set_value("Commercial Planner Item", line.name, "estimate_pct", 0)
			self.assertEqual(profit_share.division_shares(version), {line.row_key: 150})
		frappe.db.set_value("Commercial Planner Item", line.name, "estimate_pct", 60)
		order = frappe.get_all("Sales Order", pluck="name", limit=1)[0]
		frappe.db.set_value("Sales Order", order, "docstatus", 1)
		frappe.db.set_value(PLAN, {"sales_order": order}, "sales_order", None)  # an order belongs to one plan
		frappe.db.set_value(PLAN, self.plan_name, "sales_order", order)
		self.assertRaisesRegex(frappe.ValidationError, "No priced lines", sourcing.create_purchase_orders, version)
