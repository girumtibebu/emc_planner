import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, flt, nowdate

from emc_planner.commercial.api import planning as planning_api
from emc_planner.commercial.tests.test_finance import cost_lines, latest_version

SELLING = "Standard Selling"  # what the client pays: fills the Quotation's rate
BUYING = "Standard Buying"  # what we pay: the cost line's price
VERSION = "Commercial Planner Version"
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
