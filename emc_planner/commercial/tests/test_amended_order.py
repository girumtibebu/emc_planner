"""An amended Sales Order keeps its plan, and only the planner's own services approve a budget.

Run: bench --site <site> run-tests --module emc_planner.commercial.tests.test_amended_order
"""

import frappe
from frappe.exceptions import FrappeTypeError
from frappe.tests import IntegrationTestCase
from frappe.utils import flt

from emc_planner.commercial.api import activity, details
from emc_planner.commercial.api import planning as planning_api
from emc_planner.commercial.api import version as version_api
from emc_planner.commercial.services import revisions, workspace
from emc_planner.commercial.tests.test_conversions import PLAN, VERSION, TestConversions, sales_order_from
from emc_planner.planner.test_job_access import make_user


def amend(order):
	order.reload()
	order.cancel()
	new = frappe.copy_doc(order)
	for row in [new, *new.get_all_children()]:
		row.docstatus = 0  # copy_doc keeps it in tests
	new.amended_from = order.name
	return new.insert()


class TestAmendedOrder(IntegrationTestCase):
	planned_quotation = TestConversions.planned_quotation

	def setUp(self):
		frappe.set_user("Administrator")
		self.quotation, self.plan, _v1 = self.planned_quotation(cost=700)
		self.order = sales_order_from(self.quotation)
		self.order.submit()

	def draft_revision(self, cost):
		version = version_api.create(self.plan, reason="Extra crew", from_version=revisions.estimate_version(self.plan).name)["version"]
		line = next(row for row in frappe.get_doc(VERSION, version).items if row.row_type == "Cost Item")
		planning_api.apply_ops(version, [{"op": "update", "row_key": line.row_key, "values": {"unit_cost": cost}}])
		return version

	def test_the_plan_and_its_project_follow_the_amended_order(self):
		project = frappe.db.get_value(PLAN, self.plan, "project")
		agreed = revisions.agreed_version(self.plan)
		new = amend(self.order)
		self.assertEqual(frappe.db.get_value(PLAN, self.plan, "sales_order"), new.name)
		self.assertEqual(frappe.db.get_value("Project", project, "sales_order"), new.name)
		draft = frappe.get_last_doc(VERSION, {"planning": self.plan, "source_name": new.name})
		self.assertEqual((draft.status, len(draft.items), flt(draft.total_cost)), ("Working", len(agreed.items), flt(agreed.total_cost)))
		new.items[0].rate = 1500
		new.save()
		planning_api.apply_ops(draft.name, [])
		new.submit()
		again = revisions.agreed_version(self.plan)
		self.assertEqual((again.name, again.source_name), (draft.name, new.name))
		self.assertEqual(revisions.estimate_version(self.plan).name, again.name)
		self.assertEqual(frappe.db.count("Project", {"sales_order": ["in", [self.order.name, new.name]]}), 1)
		self.assertEqual(frappe.db.get_value(PLAN, self.plan, "project"), project)
		self.assertEqual(frappe.db.count(PLAN, {"customer": new.customer, "sales_order": new.name}), 1)

	def test_a_draft_revision_is_not_agreed_through_an_amendment(self):
		agreed_cost = flt(revisions.agreed_version(self.plan).total_cost)
		revision = self.draft_revision(99999)
		new = amend(self.order)
		draft = frappe.get_last_doc(VERSION, {"planning": self.plan, "source_name": new.name, "lock_kind": ["is", "not set"]})
		self.assertEqual(flt(draft.total_cost), agreed_cost)
		self.assertEqual(frappe.db.get_value(VERSION, revision, "lock_kind"), "Superseded")

	def test_an_added_line_is_counted_once_after_the_amendment(self):
		estimate = revisions.estimate_version(self.plan)
		row = next(row for row in estimate.items if row.row_type == "Category")
		frappe.db.set_value("Commercial Planner Item", row.name, {"added_to_order": self.order.name, "order_item": self.order.items[0].name, "after_agreement": 1})
		frappe.db.delete("Commercial Planner Item Link", {"parent": estimate.name, "row_key": row.row_key})  # as a change request leaves it
		new = amend(self.order)
		new.submit()
		agreed = revisions.agreed_version(self.plan)
		self.assertFalse([r.row_key for r in agreed.items if r.added_to_order])
		self.assertEqual(flt(revisions.agreed_totals(self.plan)["price"]), flt(new.net_total))

	def test_a_second_order_does_not_take_a_live_one(self):
		sales_order_from(self.quotation)
		self.assertEqual(frappe.db.get_value(PLAN, self.plan, "sales_order"), self.order.name)


class TestApprovalGuard(IntegrationTestCase):
	planned_quotation = TestConversions.planned_quotation
	draft_revision = TestAmendedOrder.draft_revision

	def setUp(self):
		TestAmendedOrder.setUp(self)
		self.revision = self.draft_revision(99999)
		self.user = make_user(f"{frappe.generate_hash(length=6)}@example.com", "Commercial Planner")
		self.addCleanup(frappe.set_user, "Administrator")

	def test_a_planner_cannot_write_the_approval(self):
		frappe.set_user(self.user)
		for values in ({"revision_status": "Approved"}, {"status": "Approved"}, {"is_revision": 0}, {"contingency_used": 5}, {"lock_kind": "Agreed"}):
			doc = frappe.get_doc(VERSION, self.revision)
			doc.update(values)
			self.assertRaises(frappe.PermissionError, doc.save)
		doc = frappe.get_doc(VERSION, self.revision)
		doc.version_name = "Crew"
		doc.save()  # what a form may change still saves

	def test_a_version_cannot_arrive_approved(self):
		frappe.set_user(self.user)
		doc = frappe.get_doc({"doctype": VERSION, "planning": self.plan, "version_name": "Mine", "reason": "x", "is_revision": 1, "revision_status": "Approved"})
		self.assertRaises(frappe.PermissionError, doc.insert)

	def test_a_plan_is_opened_by_its_name_only(self):
		other = {"name": ["!=", self.plan]}
		for call in (planning_api.get_workspace, planning_api.sync_status, details.get_details, activity.get_comments, activity.get_activity):
			self.assertRaises(FrappeTypeError, call, other)
		self.assertTrue(workspace.get_workspace(self.plan))
