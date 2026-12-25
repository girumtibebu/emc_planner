"""A second click, a second version or a cancelled document must not count money twice or block it for good.

Run: bench --site <site> run-tests --module emc_planner.commercial.tests.test_repeat_and_cancel
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from emc_planner.commercial import events
from emc_planner.commercial.api import actuals as actuals_api
from emc_planner.commercial.api import details
from emc_planner.commercial.api import planning as planning_api
from emc_planner.commercial.api import version as version_api
from emc_planner.commercial.services import cost_template, revisions, sourcing, workspace
from emc_planner.commercial.tests.planner_setup import ensure_planner_settings
from emc_planner.commercial.tests.test_amended_order import amend
from emc_planner.commercial.tests.test_finance import cost_lines, make_item, make_supplier
from emc_planner.commercial.tests import test_sourcing
from emc_planner.commercial.tests.test_sourcing import DIVISION, PLAN, VERSION
from emc_planner.planner.test_job_access import make_user


class Base(IntegrationTestCase):
	sourced_quotation = test_sourcing.TestSourcing.sourced_quotation
	won_with_suppliers = test_sourcing.TestSourcing.won_with_suppliers

	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")
		ensure_planner_settings()
		self.supplier = make_supplier()

	def next_version(self, plan, version):
		return version_api.create(plan, reason="Later round", from_version=version)["version"]


class TestOrdersAndSettlement(Base):
	def settled(self):
		plan, _order, version = self.won_with_suppliers((DIVISION, DIVISION))
		copy = self.next_version(plan, version)
		po = cost_lines(version)[0].purchase_order
		frappe.get_doc("Purchase Order", po).submit()
		return version, copy, po, sourcing.settle_internal(version)["settled"][0]["journal_entry"]

	def test_an_order_is_settled_once_whatever_the_version(self):
		_version, copy, _po, entry = self.settled()
		self.assertEqual({row.settlement for row in cost_lines(copy)}, {entry})
		self.assertEqual(sourcing.settle_internal(copy)["settled"], [])

	def test_a_cancelled_settlement_can_be_made_again(self):
		version, _copy, po, entry = self.settled()
		frappe.get_doc("Journal Entry", entry).cancel()
		self.assertNotEqual(frappe.db.get_value("Purchase Order", po, "status"), "Closed")
		self.assertFalse(any(row["settlement"] for row in sourcing.get_sourcing(version)["rows"]))
		again = sourcing.settle_internal(version)["settled"]
		self.assertEqual([row["purchase_order"] for row in again], [po])
		self.assertNotEqual(again[0]["journal_entry"], entry)
		self.assertEqual(frappe.db.get_value("Purchase Order", po, "status"), "Closed")

	def test_an_amended_settlement_takes_the_place_of_the_old_one(self):
		version, copy, po, entry = self.settled()
		new = amend(frappe.get_doc("Journal Entry", entry))
		self.assertEqual(sourcing.settle_internal(version)["settled"], [])  # the draft amendment holds it
		new.submit()
		self.assertEqual({row.settlement for row in cost_lines(version) + cost_lines(copy)}, {new.name})
		self.assertEqual(frappe.db.get_value("Purchase Order", po, "status"), "Closed")

	def test_an_older_version_does_not_order_a_line_again(self):
		plan, _order, version = self.won_with_suppliers((self.supplier, self.supplier))
		copy = self.next_version(plan, version)
		po = cost_lines(version)[0].purchase_order
		for row in cost_lines(copy):  # as a version copied before the order was made
			sourcing.set_links(row, purchase_order=None, po_item=None)
		self.assertRaises(frappe.ValidationError, sourcing.create_purchase_orders, copy)
		order = frappe.get_doc("Purchase Order", po)
		order.submit()
		order.cancel()
		self.assertEqual(len(sourcing.create_purchase_orders(copy)), 1)  # free again once the order is cancelled


class TestVariationOrder(Base):
	def test_a_cancelled_variation_frees_its_line(self):
		plan, order, version = self.won_with_suppliers((self.supplier, self.supplier))
		change = self.next_version(plan, revisions.estimate_version(plan).name)
		planning_api.apply_ops(change, [{"op": "add", "values": {"row_type": "Category", "description": "Extra banner", "item_code": make_item("CP-TEST-EXTRA", stock=0), "qty": 1, "rate": 300}}])
		doc = frappe.get_doc(VERSION, change)
		row = next(r for r in doc.items if r.description == "Extra banner" and r.row_type == "Category")
		cancelled = frappe.get_all("Sales Order", {"docstatus": 2}, pluck="name", limit=1)
		self.assertEqual(revisions.live_order(order.name), order.name)
		if not cancelled:
			self.skipTest("Needs a cancelled Sales Order")
		frappe.db.set_value("Commercial Planner Item", row.name, "variation_order", order.name)
		self.assertIn(row.row_key, revisions.billed_lines(plan))
		frappe.db.set_value("Commercial Planner Item", row.name, "variation_order", cancelled[0])
		if not frappe.db.exists("Sales Order", {"amended_from": cancelled[0]}):
			self.assertNotIn(row.row_key, revisions.billed_lines(plan))
			shown = next(r for r in workspace.version_rows(change) if r.row_key == row.row_key)
			self.assertFalse(shown.variation_order)


class TestPrices(Base):
	def price(self, item, rate, **values):
		buying = frappe.db.get_single_value("Buying Settings", "buying_price_list")
		frappe.get_doc({"doctype": "Item Price", "item_code": item, "price_list": buying, "buying": 1, "price_list_rate": rate, **values}).insert()

	def test_only_a_price_in_force_today_is_used(self):
		if not frappe.db.get_single_value("Buying Settings", "buying_price_list"):
			self.skipTest("Needs a buying price list")
		item = make_item(f"CP-{frappe.generate_hash(length=6)}", stock=0)
		self.price(item, 10, valid_from=add_days(nowdate(), -30), valid_upto=add_days(nowdate(), -1))
		self.price(item, 99, valid_from=add_days(nowdate(), 5))
		self.assertFalse(cost_template.buying_price(item))
		self.price(item, 40, valid_from=add_days(nowdate(), -20))
		self.price(item, 50, valid_from=add_days(nowdate(), -10))
		self.price(item, 60, valid_from=add_days(nowdate(), -5), supplier=self.supplier)
		self.assertEqual(cost_template.buying_price(item), 50)


class TestGuarded(Base):
	def guarded(self, step):
		"""Run it as on a real site: in tests a failure is raised instead."""
		frappe.flags.in_test = False
		try:
			with patch("frappe.log_error"):
				events.guarded(step)
		finally:
			frappe.flags.in_test = True

	def test_a_failed_step_leaves_nothing_behind(self):
		note = frappe.generate_hash()

		def step():
			frappe.get_doc({"doctype": "ToDo", "description": note}).insert()
			raise frappe.ValidationError

		self.guarded(step)
		self.assertFalse(frappe.db.exists("ToDo", {"description": ["like", f"%{note}%"]}))

	def test_a_deadlock_is_not_hidden(self):
		def step():
			raise frappe.QueryDeadlockError

		self.assertRaises(frappe.QueryDeadlockError, self.guarded, step)


class TestPlanGuards(Base):
	def setUp(self):
		super().setUp()
		self.plan, self.order, self.version = self.won_with_suppliers((self.supplier, self.supplier))
		self.user = make_user(f"{frappe.generate_hash(length=6)}@example.com", "Commercial Planner")

	def test_a_document_the_user_cannot_read_is_not_linked(self):
		other_plan, other_order, _v = self.won_with_suppliers((self.supplier, self.supplier))
		mine = self.next_version(self.plan, self.version)
		frappe.set_user(self.user)
		if frappe.has_permission("Sales Order", "read", doc=other_order.name):
			self.skipTest("Commercial Planner reads Sales Orders on this site")
		doc = frappe.get_doc(VERSION, mine)
		cost_row = next(row for row in doc.items if row.row_type == "Cost Item")
		cost_row.variation_order = other_order.name
		self.assertRaises(frappe.PermissionError, doc.save)
		plan = frappe.get_doc(PLAN, self.plan)
		plan.sales_order = other_order.name
		self.assertRaises(frappe.PermissionError, plan.save)
		doc = frappe.get_doc(VERSION, mine)
		doc.version_name = "Mine"
		doc.save()  # the plan's own documents stay

	def test_costs_follow_the_company_limit_of_their_plan(self):
		name = actuals_api.add_manual(self.plan, 100, description="Taxi")
		company = frappe.db.get_value(PLAN, self.plan, "company")
		other = frappe.get_all("Company", {"name": ["!=", company]}, pluck="name", limit=1)
		if not other:
			self.skipTest("Needs two companies")
		frappe.set_user(self.user)
		self.assertIn(name, frappe.get_list("Commercial Planner Actual", pluck="name", limit=0))
		frappe.set_user("Administrator")
		frappe.get_doc({"doctype": "User Permission", "user": self.user, "allow": "Company", "for_value": other[0]}).insert()
		frappe.set_user(self.user)
		self.assertNotIn(name, frappe.get_list("Commercial Planner Actual", pluck="name", limit=0))
		self.assertFalse(frappe.has_permission("Commercial Planner Actual", "read", doc=name))
		self.assertRaises(frappe.PermissionError, actuals_api.add_manual, self.plan, 5)

	def test_the_owner_is_an_active_desk_user_and_the_old_one_loses_the_right(self):
		# users without a right of their own on plans, so the ownership is what gives it
		first, second = (make_user(f"{frappe.generate_hash(length=6)}@example.com", "Projects User") for _ in range(2))
		shared = lambda user: frappe.db.exists("DocShare", {"share_doctype": PLAN, "share_name": self.plan, "user": user})
		for user in (first, second):
			plan = frappe.get_doc(PLAN, self.plan)
			plan.plan_owner = user
			plan.save()
		self.assertTrue(shared(second))
		self.assertFalse(shared(first))
		frappe.db.set_value("User", first, "enabled", 0)
		plan = frappe.get_doc(PLAN, self.plan)
		plan.plan_owner = first
		self.assertRaises(frappe.ValidationError, plan.save)

	def test_people_and_templates_are_listed_for_planners_only(self):
		frappe.set_user(make_user(f"{frappe.generate_hash(length=6)}@example.com", "Projects User"))
		self.assertRaises(frappe.PermissionError, details.users)
		self.assertRaises(frappe.PermissionError, planning_api.cost_templates)
