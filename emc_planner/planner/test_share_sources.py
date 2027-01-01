"""Public links to a view or a datasheet: they read live rows, refuse other projects, and stop when revoked.

Run: bench --site <site> run-tests --module emc_planner.planner.test_share_sources
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

from emc_planner.planner import share
from emc_planner.planner.datasheets import create_datasheet
from emc_planner.planner.test_planner import make_project
from emc_planner.www import emc_planner as emc_planner_page


class TestShareSources(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.project = make_project("_Share Source Test").name
		cls.other = make_project("_Share Source Other").name
		cls.view = (
			frappe.get_doc(
				{"doctype": "EMC Planner View", "title": "Shared list", "project": cls.project, "layout": "List", "filters": "[]"}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def token_of(self, made):
		return made["url"].split("t=", 1)[1]

	def test_view_link_returns_live_columns_and_rows(self):
		made = share.create_share(self.project, "Public link", expires_days=7, source="View", source_name=self.view)
		data = share.get_shared(self.token_of(made))
		self.assertNotIn("error", data)
		self.assertEqual(data["kind"], "View")
		self.assertEqual(data["title"], "Shared list")
		self.assertEqual([c["key"] for c in data["columns"]], ["id", "subject", "type", "end", "assignees", "priority", "category", "labels"])
		self.assertIsInstance(data["rows"], list)

	def test_view_of_another_project_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			share.create_share(self.other, "Public link", expires_days=7, source="View", source_name=self.view)

	def test_revoked_view_link_opens_nothing(self):
		made = share.create_share(self.project, "Public link", expires_days=7, source="View", source_name=self.view)
		token = self.token_of(made)
		share.revoke_share(made["name"])
		self.assertIn("error", share.get_shared(token))

	def test_datasheet_link_returns_its_columns(self):
		made_sheet = create_datasheet(self.project, "Kit list")
		sheet = made_sheet if isinstance(made_sheet, str) else made_sheet["name"]
		made = share.create_share(self.project, "Public link", expires_days=7, source="Datasheet", source_name=sheet)
		data = share.get_shared(self.token_of(made))
		self.assertNotIn("error", data)
		self.assertEqual(data["kind"], "Datasheet")
		self.assertTrue(data["columns"])
		self.assertIsInstance(data["rows"], list)

	def test_page_link_still_serves_pages(self):
		made = share.create_share(self.project, "Public link", expires_days=7)
		data = share.get_shared(self.token_of(made))
		self.assertEqual(data["kind"], "Page")
		self.assertIn("sections", data)

	def test_a_private_link_asks_to_sign_in_and_keeps_the_view(self):
		frappe.set_user("Guest")
		self.addCleanup(frappe.set_user, "Administrator")
		request = Request(EnvironBuilder(path=f"/project-planner/{self.project}/items", query_string="view=V1").get_environ())
		with patch.object(frappe.local, "request", request, create=True), self.assertRaises(frappe.Redirect):
			emc_planner_page.get_context(frappe._dict())
		self.assertEqual(frappe.local.flags.redirect_location, f"/login?redirect-to=/project-planner/{self.project}/items%3Fview%3DV1")
