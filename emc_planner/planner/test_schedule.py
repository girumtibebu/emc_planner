"""Event schedule: activities, the note, the On switch, sending and updating and the team text.

Run: bench --site <site> run-tests --module emc_planner.planner.test_schedule
"""

import json
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from emc_planner.planner import access, activity_types, notify, schedule
from emc_planner.planner.test_dept_head import ensure_user
from emc_planner.planner.test_planner import make_project

NAME = "_Schedule Test"
TIME = [
	{"event_activity": "Setup Day", "from_datetime": "2026-12-11T08:00", "to_datetime": "2026-12-11T12:00", "remark": "Truss first"},
	{"event_activity": "Event Day", "from_datetime": "2026-12-12T17:30", "to_datetime": "2026-12-12T22:00", "remark": ""},
]


class TestSchedule(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.project = make_project(NAME).name

	def save(self, time=TIME, note="", title="Gala", location="Hall A", on=1):
		return schedule.save_schedule(self.project, json.dumps(time), note, title, location, on)

	def test_save_then_read_back_in_time_order(self):
		data = self.save(time=list(reversed(TIME)), note="Bring spare cables")
		self.assertEqual([r["event_activity"] for r in data["time"]], ["Setup Day", "Event Day"])
		self.assertEqual(data["note"], "Bring spare cables")
		self.assertEqual((data["title"], data["location"], data["on"]), ("Gala", "Hall A", True))

	def test_any_text_is_an_activity(self):
		data = self.save(time=[dict(TIME[0], event_activity="Load-in, then sound check")])
		self.assertEqual(data["time"][0]["event_activity"], "Load-in, then sound check")

	def test_half_filled_rows_save_but_sending_checks_every_row(self):
		draft = {"event_activity": "", "from_datetime": "2026-12-11T13:00", "to_datetime": "", "remark": ""}
		self.assertEqual(len(self.save(time=TIME + [draft])["time"]), 3)
		with self.assertRaises(frappe.ValidationError):
			schedule.send_schedule(self.project)
		self.save(time=TIME + [dict(draft, event_activity="Dry Run", from_datetime="2026-12-11T13:00", to_datetime="2026-12-11T14:00")])
		with self.assertRaises(frappe.ValidationError):
			self.save(time=[dict(TIME[0], to_datetime="2026-12-11T07:00")])
			schedule.send_schedule(self.project)

	def test_first_send_then_update_after_a_change(self):
		self.save()
		data = schedule.send_schedule(self.project)
		self.assertIsNotNone(data["sent_at"])
		self.assertFalse(data["changed"])
		data = self.save(note="Doors moved to 18:00")
		self.assertTrue(data["changed"])
		data = schedule.send_schedule(self.project)
		self.assertFalse(data["changed"])

	def test_cannot_send_while_off(self):
		self.save(on=0)
		with self.assertRaises(frappe.ValidationError):
			schedule.send_schedule(self.project)

	def test_the_message_has_the_title_remarks_and_note(self):
		preview = self.save(note="Bring spare cables")["preview"]
		self.assertIn("Title: Gala", preview)
		self.assertIn("12:00 (Truss first)", preview)
		self.assertIn("Note: Bring spare cables", preview)
		alert = notify.build_text(self.project)  # a status change says none of it
		for text in ("Gala", "Truss first", "spare cables"):
			self.assertNotIn(text, alert)

	def test_alert_follows_the_project_update_sample(self):
		self.save(note="")
		text = notify.refresh(self.project, headline="New Project Schedule")
		self.assertTrue(text.startswith("New Project Schedule\n\nProject:"))
		self.assertIn("Project: _Schedule Test\nLocation: Hall A", text)  # the location sits under the project
		self.assertIn("PROJECT TIMELINE:\n•  Setup Day: 11 Dec 2026, 08:00 to 11 Dec 2026, 12:00", text)
		html = frappe.db.get_value("Project", self.project, "ep_notify_html")
		self.assertIn("<b>PROJECT TIMELINE:</b>", html)
		self.assertNotIn("<p>", html)

	def test_the_note_is_markdown_and_telegram_gets_tags(self):
		note = "## Load-in\n\n- **Gate 3** only\n- [x] *Badges* a &lt; b\n\n[Map](https://x.test/a?b=1&c=2) 5 \\* 2 ***both*** <script>"
		data = self.save(note=note)
		self.assertEqual(data["note"], note)
		self.assertIn("Note:\n## Load-in", data["preview"])
		shown = data["preview_html"].split("<b>Note:</b>\n")[1].split("\n\nOpen project")[0]
		self.assertEqual(
			shown,
			"<b>Load-in</b>\n\n•  <b>Gate 3</b> only\n☑ <i>Badges</i> a &lt; b\n\n"
			'<a href="https://x.test/a?b=1&amp;c=2">Map</a> 5 * 2 <b><i>both</i></b> &lt;script&gt;',
		)

	def test_items_a_project_already_has_are_kept_but_not_sent(self):
		doc = frappe.get_doc("Project", self.project)
		doc.set("ep_equipment_schedule", [{"equipment_bundle": "Stage truss 6m", "quantity": 4}, {"equipment_bundle": ""}])
		doc.save()
		self.assertNotIn("Stage truss", self.save()["preview"])
		self.assertEqual(frappe.db.count("EMC Equipment Schedule", {"parent": self.project}), 2)
		schedule.send_schedule(self.project)  # an empty item row nobody can see does not stop it
		self.assertFalse(self.save()["changed"])

	def employee(self):
		return frappe.db.get_value("Employee", {"status": "Active"}, ["name", "employee_name"]) or self.skipTest("no employee")

	def test_who_does_it_follows_the_done_by_choice(self):
		department = frappe.db.get_value("Department", {"is_group": 0, "disabled": 0})
		vendor = frappe.db.get_value("Supplier", {"disabled": 0})
		employee, employee_name = self.employee()
		everything = {"department": department, "vendor": vendor, "company_name": "Hotel security", "team": [employee], "contact": "Bekele"}
		rows = [dict(TIME[0], done_by=kind, activity_type="Setup", **everything) for kind in ("Internal", "Vendor", "External")]
		data = self.save(time=rows)
		kept = [{key: row[key] for key in everything if row[key]} for row in data["time"]]
		self.assertEqual(kept, [
			{"department": department, "team": [employee]},
			{"vendor": vendor, "contact": "Bekele"},
			{"company_name": "Hotel security", "contact": "Bekele"},
		])
		self.assertEqual(data["people"], {employee: employee_name})
		self.assertIn("Setup, Setup Day · Hotel security: 11 Dec 2026, 08:00", data["preview"])

	def test_an_activity_without_a_time_waits_and_does_not_stop_the_message(self):
		data = self.save(time=[*TIME, {"event_activity": "Strike the stage", "from_datetime": "", "to_datetime": ""}])
		self.assertEqual(len(data["time"]), 3)
		self.assertNotIn("Strike the stage", data["preview"])
		self.assertIsNotNone(schedule.send_schedule(self.project)["sent_at"])

	def test_a_new_department_makes_a_sent_schedule_changed(self):
		self.save()
		schedule.send_schedule(self.project)
		self.assertFalse(self.save(time=[dict(row, done_by="Internal", team=[]) for row in TIME])["changed"])
		department = frappe.db.get_value("Department", {"is_group": 0, "disabled": 0})
		self.assertTrue(self.save(time=[dict(TIME[0], department=department), TIME[1]])["changed"])

	def test_the_columns_and_days_are_kept(self):
		layout = {"lanes": [{"kind": "External", "party": "Police", "manual": True}, {"kind": "Nobody", "party": "x"}], "days": ["2026-12-13"]}
		args = (self.project, json.dumps(TIME), "", "", "", 1)
		data = schedule.save_schedule(*args, layout=json.dumps(layout))
		self.assertEqual(data["layout"], {"lanes": layout["lanes"][:1], "days": ["2026-12-13"]})
		self.assertEqual(schedule.save_schedule(*args)["layout"], data["layout"])  # a save without one leaves it

	def test_the_lists_need_the_right_to_edit_the_project(self):
		self.assertTrue(schedule.schedule_options(self.project)["departments"])
		with self.set_user("Guest"), self.assertRaises(frappe.PermissionError):
			schedule.schedule_options(self.project)

	def test_a_department_on_a_row_does_not_hide_the_project(self):
		"""Frappe checks User Permissions on the links of child rows too, unless the field says not to."""
		meta = frappe.get_meta("EMC Time Schedule")
		self.assertTrue(meta.get_field("department").ignore_user_permissions and meta.get_field("vendor").ignore_user_permissions)

	def test_activity_types_are_added_renamed_and_kept_while_used(self):
		def names(project=None):
			return {row["label"]: row["id"] for row in activity_types.list_types(project)}

		new = {"icon": "lucide-hammer", "color": "#F59E0B", "duration": 30}
		activity_types.save_activity_type("_Rig", **new, project=self.project)
		for label in ("_Rig", "Setup"):  # one of its own, one of the app
			with self.assertRaisesRegex(frappe.ValidationError, "already a type"):
				activity_types.save_activity_type(label, **new, project=self.project)
		self.assertNotIn("_Rig", names())  # not in the settings, and free for another project
		activity_types.save_activity_type("_Rig", **new, project=make_project("_Types project").name)
		self.save(time=[dict(TIME[0], activity_type=names(self.project)["_Rig"])])
		activity_types.save_activity_type("_Rigging", **new, name=names(self.project)["_Rig"])
		data = schedule.get_schedule(self.project)
		rigging = names(self.project)["_Rigging"]
		self.assertEqual(data["time"][0]["activity_type"], rigging)
		self.assertIn("•  _Rigging, Setup Day:", data["preview"])
		with self.assertRaises(frappe.LinkExistsError):
			activity_types.delete_activity_type(rigging)
		self.save()
		activity_types.delete_activity_type(rigging)
		self.assertNotIn("_Rigging", names(self.project))

	def test_deleting_a_project_deletes_its_own_types(self):
		with patch.dict(frappe.flags, in_job_planner=True):  # no commercial plan, which would block the delete
			project = make_project("_Types deleted").name
		mine = activity_types.save_activity_type("_Rig", "lucide-hammer", "#F59E0B", 30, project=project)[-1]["id"]
		schedule.save_schedule(project, json.dumps([dict(TIME[0], activity_type=mine)]))
		frappe.delete_doc("Project", project)
		self.assertFalse(frappe.db.exists("EMC Event Activity", mine))
		self.assertTrue(frappe.db.exists("EMC Event Activity", "Setup"))

	def test_only_a_manager_changes_the_types_of_all_projects(self):
		new = {"icon": "lucide-star", "color": "#3B82F6", "duration": 30}

		def find(label):
			return next((row for row in activity_types.list_types(self.project) if row["label"] == label), None)

		activity_types.save_activity_type("_App", **new, skips='["party"]')
		self.assertEqual((find("_App")["skips"], find("_App")["custom"], find("_App")["can_delete"]), (["party"], False, True))
		activity_types.save_activity_type("_Theirs", **new, project=self.project)
		planner = ensure_user("zz.types@example.com", access.TECHNICAL, "Projects User")
		with self.set_user(planner):
			for call in (
				lambda: activity_types.save_activity_type("_App 2", **new),
				lambda: activity_types.save_activity_type("_App", **new, name="_App"),
				lambda: activity_types.save_activity_type("_Renamed", **new, name="_App"),
				lambda: activity_types.delete_activity_type("_App"),
				lambda: activity_types.delete_activity_type(find("_Theirs")["id"]),
			):
				self.assertRaises(frappe.PermissionError, call)
			activity_types.save_activity_type("_Mine", **new, project=self.project)
			self.assertEqual([find(label)["can_delete"] for label in ("_App", "_Theirs", "_Mine")], [False, False, True])
			activity_types.delete_activity_type(find("_Mine")["id"])
		self.assertIsNone(find("_Mine"))
		activity_types.delete_activity_type("_App")
		self.assertIsNone(find("_App"))

	def test_a_type_needs_a_real_color(self):
		with self.assertRaises(frappe.ValidationError):
			activity_types.save_activity_type("_Rig", "lucide-hammer", "url(x)", 30)
