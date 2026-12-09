import frappe
from frappe.tests import IntegrationTestCase

from emc_planner.commercial.api import activity
from emc_planner.commercial.api import planning as planning_api
from emc_planner.commercial.tests.test_conversions import submitted_quotation


def comments(plan):
	return [event for event in activity.get_activity(plan) if event["type"] == "comment"]


class TestActivity(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")

	def test_comment_is_in_the_feed_and_deletable_by_its_author(self):
		plan = planning_api.open_for("Quotation", submitted_quotation().name)
		activity.add_comment(plan, "Check the rigging\nbefore Friday")
		found = comments(plan)
		self.assertEqual(len(found), 1)
		self.assertTrue(found[0]["mine"])
		self.assertIn("before Friday", found[0]["summary"])
		activity.delete_comment(plan, found[0]["comment"])
		self.assertEqual(comments(plan), [])
