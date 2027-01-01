"""The schedule in the share dialog: a public link, and the print format in its three layouts.

Run: bench --site <site> run-tests --module emc_planner.planner.test_schedule_print
"""

import json
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

from emc_planner.planner import schedule, schedule_print, share
from emc_planner.planner.test_planner import make_project
from emc_planner.www import emc_planner as emc_planner_page

ROWS = [
	{"event_activity": "Truss & rig", "from_datetime": "2026-12-11T08:00", "to_datetime": "2026-12-11T12:00", "remark": "Gate 3"},
	{"event_activity": "Cables", "from_datetime": "2026-12-11T09:00", "to_datetime": "2026-12-11T10:00"},
	{"event_activity": "Catering", "from_datetime": "2026-12-11T22:00", "to_datetime": "2026-12-12T02:00", "done_by": "External", "company_name": "Tasty", "contact": "0911 000 000"},
	{"event_activity": "Someday"},
]


class TestSchedulePrint(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.project = make_project("_Schedule Print").name
		cls.other = make_project("_Schedule Print Other").name
		schedule.save_schedule(cls.project, json.dumps(ROWS), "**Bring** cables<script>alert(1)</script>", "Gala", "Hall A", 1)

	def preview(self, layout):
		return share.print_preview(
			self.project, source="Schedule", source_name=self.project, print_format="Planner Schedule", view_config=json.dumps({"layout": layout})
		)

	def link(self):
		made = share.create_share(self.project, "Public link", expires_days=7, source="Schedule", source_name=self.project)
		return made["url"].split("/shared-schedule/", 1)[1]

	def open(self, path, **route):
		request = Request(EnvironBuilder(path=path).get_environ())
		with patch.object(frappe.local, "request", request, create=True), patch.object(frappe.local, "form_dict", frappe._dict(route)):
			return emc_planner_page.get_context(frappe._dict()).boot

	def test_public_link_opens_the_schedule_alone_and_read_only(self):
		token = self.link()
		frappe.set_user("Guest")
		self.addCleanup(frappe.set_user, "Administrator")
		boot = self.open(f"/shared-schedule/{token}", schedule_token=token)
		self.assertEqual(list(boot), ["shared_schedule"])  # nothing about the site or the session
		data = boot["shared_schedule"]
		self.assertEqual((data["title"], data["location"], data["can_write"]), ("Gala", "Hall A", False))
		self.assertEqual([row["event_activity"] for row in data["time"]], ["Truss & rig", "Cables", "Catering"])
		self.assertEqual(data["time"][2]["contact"], "0911 000 000")
		self.assertNotIn("owner", data["time"][0])
		self.assertNotIn("preview", data)
		self.assertNotIn("open_url", data)
		self.assertIn("error", self.open("/shared-schedule/x", schedule_token="x")["shared_schedule"])
		# the token must come from the address, not from a query on another page
		with self.assertRaises(frappe.Redirect):
			self.open("/emc-planner", schedule_token=token)

	def test_private_link_needs_sign_in_and_access(self):
		path = f"/schedule-view/{self.project}"
		data = self.open(path, schedule_project=self.project)["shared_schedule"]
		self.assertFalse(data["can_write"])  # also for people who can edit: they open the planner for that
		self.assertEqual(data["open_url"], f"/project-planner/{self.project}/schedule")
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.set_user("Guest")
		with self.assertRaises(frappe.Redirect):
			self.open(path, schedule_project=self.project)
		with self.assertRaises(frappe.PermissionError):
			share.schedule_view(self.project)

	def test_every_layout_prints_the_work_and_the_note(self):
		for layout in ("list", "calendar", "gantt"):
			html = self.preview(layout)
			for text in ("Gala", "Hall A", "Truss &amp; rig", "Catering", "Bring</strong> cables"):
				self.assertIn(text, html, layout)
			self.assertNotIn("Someday", html)
			self.assertNotIn("<script>alert", html)
		self.assertIn("0911 000 000", self.preview("list"))

	def test_charts_split_the_days_and_stack_work_at_the_same_time(self):
		doc = frappe.get_doc("Project", self.project)
		first, second = schedule_print._charts(doc, "gantt")
		self.assertEqual([(lane["name"], lane["tracks"]) for lane in first["lanes"]], [("General", 2), ("Tasty", 1)])
		self.assertEqual([(event["start"], event["end"]) for event in second["lanes"][0]["timed"]], [(0, 120)])

	def test_many_departments_take_more_pages(self):
		lanes = [{"tracks": 1}] * 9
		self.assertEqual([len(part) for part in schedule_print._by_page(lanes, "calendar")], [7, 2])
		self.assertEqual([len(part) for part in schedule_print._by_page([{"tracks": 5}, {"tracks": 5}, {"tracks": 12}], "gantt")], [1, 1, 1])

	def test_options_and_refusals(self):
		options = share.print_options(self.project, "Schedule")
		self.assertEqual(options["format"], "Planner Schedule")
		self.assertNotIn("Standard", options["formats"])
		with self.assertRaises(frappe.ValidationError):
			share.print_preview(self.other, source="Schedule", source_name=self.project)
		frappe.set_user("Guest")
		self.addCleanup(frappe.set_user, "Administrator")
		with self.assertRaises(frappe.PermissionError):
			self.preview("list")
