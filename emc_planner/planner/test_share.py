"""Public links: only the exact token opens one, and only while it is active.

Run: bench --site <site> run-tests --module emc_planner.planner.test_share
"""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from emc_planner.planner import share
from emc_planner.planner.test_planner import make_project


class TestShare(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.project = make_project("_Share Test").name

	def link(self):
		made = share.create_share(self.project, "Public link", expires_days=7)
		return made, made["url"].split("t=", 1)[1]

	def test_token_opens_the_link(self):
		_made, token = self.link()
		self.assertNotIn("error", share.get_shared(token))

	def test_filter_or_empty_token_opens_nothing(self):
		self.link()
		for bad in (["!=", ""], ["is", "set"], {"token": "x"}, "", None):
			self.assertIn("error", share.get_shared(bad))

	def test_revoked_and_expired_links_are_closed(self):
		made, token = self.link()
		share.revoke_share(made["name"])
		self.assertIn("error", share.get_shared(token))
		made, token = self.link()
		frappe.db.set_value("EMC Planner Share", made["name"], "expires_on", add_days(nowdate(), -1))
		self.assertIn("error", share.get_shared(token))
