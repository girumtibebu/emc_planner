"""Planner roles: who opens which planner, and who changes its settings.

Run: bench --site <site> run-tests --module emc_planner.planner.test_access
"""

from types import SimpleNamespace

import frappe
from frappe.tests import IntegrationTestCase

from emc_planner.commercial.services import permissions
from emc_planner.patches import grant_planner_roles
from emc_planner.planner import access


def make_user(email, *roles):
	if frappe.db.exists("User", email):
		frappe.delete_doc("User", email, force=True, ignore_permissions=True)
	user = frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0})
	user.insert(ignore_permissions=True)
	if roles:
		user.add_roles(*roles)
	frappe.clear_cache(user=email)
	return email


class TestPlannerAccess(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		access.ensure_roles()
		cls.commercial = make_user("_cp_only@example.com", "Commercial Planner")
		cls.technical = make_user("_tp_only@example.com", "Technical Planner")
		cls.manager = make_user("_plan_mgr@example.com", "Planner Manager")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.local.request = None

	def call(self, user, method):
		"""Run the before_request gate as if `user` called `method`."""
		frappe.set_user(user)
		frappe.local.request = SimpleNamespace(path=f"/api/method/{method}")
		access.gate_technical_api()

	def test_commercial_only_user_cannot_call_the_technical_planner(self):
		with self.assertRaises(frappe.PermissionError):
			self.call(self.commercial, "emc_planner.planner.api.get_project")

	def test_technical_user_and_manager_can(self):
		self.call(self.technical, "emc_planner.planner.api.get_project")
		self.call(self.manager, "emc_planner.planner.api.get_project")

	def test_share_links_and_other_apis_are_not_gated(self):
		self.call(self.commercial, "emc_planner.planner.share.get_shared")
		self.call(self.commercial, "emc_planner.commercial.api.planning.plan_for")
		self.call("Guest", "emc_planner.planner.api.get_project")  # the method's own whitelist refuses guests

	def test_projects_manager_alone_has_no_commercial_access_or_settings(self):
		projects_manager = make_user("_pm_new@example.com", "Projects Manager")  # made after the patch ran
		self.assertFalse(permissions.can_view_plans(projects_manager))
		self.assertFalse(access.is_manager(projects_manager))
		self.assertTrue(permissions.can_view_plans(self.commercial))
		self.assertTrue(access.is_manager(self.manager))
		self.assertFalse(access.can_use_technical(self.commercial))

	def test_patch_keeps_projects_users_on_the_technical_planner(self):
		user = make_user("_pu_patch@example.com", "Projects User")
		manager = make_user("_pm_patch@example.com", "Projects Manager")
		grant_planner_roles.execute()
		grant_planner_roles.execute()  # safe to run twice
		frappe.clear_cache(user=user)
		frappe.clear_cache(user=manager)
		self.assertTrue(access.can_use_technical(user))
		self.assertFalse(access.is_manager(user))
		self.assertTrue(access.is_manager(manager))
		self.assertEqual(frappe.get_roles(manager).count("Technical Planner"), 1)
		# the patch gives technical roles only: commercial access stays a separate decision
		self.assertFalse(permissions.can_view_plans(manager))
