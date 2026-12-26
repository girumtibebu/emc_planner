"""Smaller guards of the technical planner: task-only users, share links, properties, repeated setup.

Run: bench --site <site> run-tests --module emc_planner.planner.test_planner_guards
"""

from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from emc_planner.planner import access, agent, api, boards, clashes, history, parts, share, view_charts
from emc_planner.planner.test_job_access import make_user
from emc_planner.planner import test_task_only
from emc_planner.planner.test_task_only import make_project


class TestTaskOnlyReads(IntegrationTestCase):
	"""The same user and jobs as test_task_only, read through the other endpoints."""

	setUp = test_task_only.TestTaskOnly.setUp
	task = test_task_only.TestTaskOnly.task

	def test_the_other_lists_hold_their_own_tasks_only(self):
		page = frappe.get_doc({"doctype": "EMC Planner Page", "project": self.project, "title": "Kit", "page_kind": "List"}).insert().name
		frappe.get_doc("User", self.user).add_roles("Projects User")
		frappe.set_user(self.user)
		shown = frappe.as_json(agent.list_work_items(self.project)) + frappe.as_json(agent.project_status(self.project))
		shown += frappe.as_json(clashes.get_clashes(self.project))
		self.assertNotIn(self.other_task, shown)
		self.assertNotIn("Other team job", shown)
		self.assertEqual(api.get_project(self.project)["pages"], [])
		self.assertRaises(frappe.PermissionError, parts.sales_order_items, page=page)


class TestPlannerGuards(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")
		self.project = make_project([])

	def insert(self, doctype, **values):
		return frappe.get_doc({"doctype": doctype, "project": self.project, **values}).insert()

	def test_cmd_is_gated_like_the_path(self):
		user = make_user(f"{frappe.generate_hash(length=6)}@example.com", "Commercial Planner")
		frappe.set_user(user)
		self.addCleanup(setattr, frappe.local, "request", getattr(frappe.local, "request", None))
		self.addCleanup(frappe.local.form_dict.pop, "cmd", None)
		frappe.local.request = SimpleNamespace(path="/api/method/ping", headers={})
		frappe.local.form_dict.cmd = "emc_planner.planner.api.get_project"
		self.assertRaises(frappe.PermissionError, access.gate_technical_api)

	def test_a_link_ends_with_the_account_of_its_maker(self):
		maker = make_user(f"{frappe.generate_hash(length=6)}@example.com", "Technical Planner", "Projects Manager")
		frappe.set_user(maker)
		token = share.create_share(self.project, "Public link", expires_days=7)["url"].split("t=", 1)[1]
		frappe.set_user("Administrator")
		self.assertNotIn("error", share.get_shared(token))
		frappe.db.set_value("User", maker, "enabled", 0)
		self.assertIn("error", share.get_shared(token))

	def test_opening_a_link_keeps_the_visitors_session(self):
		token = share.create_share(self.project, "Public link", expires_days=7)["url"].split("t=", 1)[1]
		frappe.local.session.data.csrf_token = "mine"
		before = (frappe.session.user, frappe.session.sid)
		share.get_shared(token)
		self.assertEqual((frappe.session.user, frappe.session.sid), before)
		self.assertEqual(frappe.local.session.data.get("csrf_token"), "mine")

	def test_a_property_in_use_stays_and_keeps_its_field(self):
		# not inserted: a new property adds a column to Task, which would commit the test's data
		prop = frappe.get_doc({"doctype": "EMC Planner Property", "label": "Lens", "property_type": "Text", "task_type": "Studio", "fieldname": "ep_p_cp_test_lens"})
		prop.check_unused()
		self.insert("EMC Planner View", title="By lens", layout="List", filters="[]").db_set("group_by", prop.fieldname)
		self.assertRaisesRegex(frappe.ValidationError, "By lens", prop.check_unused)
		stored = frappe.get_all("EMC Planner Property", pluck="name", limit=1)
		if stored:
			doc = frappe.get_doc("EMC Planner Property", stored[0])
			doc.load_doc_before_save()
			doc.fieldname = "subject"
			self.assertRaises(frappe.PermissionError, doc.validate)

	def test_only_a_system_manager_sets_the_webhook(self):
		doc = frappe.get_doc("EMC Planner Settings")
		doc.n8n_webhook_url = "http://10.0.0.1/hook"
		frappe.set_user(make_user(f"{frappe.generate_hash(length=6)}@example.com", "Projects Manager"))
		self.assertRaises(frappe.PermissionError, doc.validate)

	def test_shared_templates_belong_to_managers(self):
		name = frappe.get_doc({"doctype": "EMC Planner Template", "template_name": frappe.generate_hash(length=8), "parts": "[]"}).insert().name
		frappe.db.set_value("Project", self.project, "ep_template", name)
		frappe.set_user(make_user(f"{frappe.generate_hash(length=6)}@example.com", "Projects User", "Technical Planner"))
		self.assertFalse(parts.new_project_options()["can_delete_templates"])
		self.assertRaises(frappe.PermissionError, boards.delete_template, name)
		self.assertRaises(frappe.PermissionError, frappe.get_doc("EMC Planner Template", name).save)
		self.assertEqual(frappe.db.get_value("Project", self.project, "ep_template"), name)
		frappe.set_user(make_user(f"{frappe.generate_hash(length=6)}@example.com", "Projects Manager"))
		boards.delete_template(name)
		self.assertFalse(frappe.db.exists("EMC Planner Template", name))

	def test_the_debrief_fits_the_project_type(self):
		names = {row.category: row.name for row in frappe.get_all("EMC Page Template", {"kind": "debrief", "is_active": 1}, ["name", "category"])}
		if "Conference" not in names:
			self.skipTest("Needs the starter debriefs")
		self.assertEqual(parts.debrief_template("Conference"), names["Conference"])
		self.assertIn(parts.debrief_template(None), names.values())

	def test_a_chart_over_too_many_years_names_the_dates(self):
		self.insert("Task", subject="Typing error", exp_start_date="2026-01-01", exp_end_date="2026-01-02")
		self.insert("Task", subject="Typing error 2", exp_start_date="2226-01-01", exp_end_date="2226-01-02")
		view = self.insert("EMC Planner View", title="Plan", layout="Gantt", filters="[]")
		self.assertRaisesRegex(frappe.ValidationError, "2226", view_charts.gantt, self.project, view)

	def test_reorder_keeps_the_order_asked_for(self):
		names = [self.insert("Task", subject=f"T{n}").name for n in range(4)]
		asked = [names[2], names[0], names[3], names[1]]
		api.reorder(asked)
		self.assertEqual(frappe.get_all("Task", {"name": ["in", names]}, pluck="name", order_by="ep_sort_order asc"), asked)

	def test_change_log_labels_are_escaped(self):
		sheet = self.insert("EMC Planner Page", title="Kit", page_kind="List")
		line = frappe.get_doc({"doctype": "EMC Planner List Line", "page": sheet.name, "item": "Cable", "qty": 1}).insert()
		change = SimpleNamespace(docname=line.name, owner="Administrator", creation=line.creation, changed=[("extra", '{"x": "a"}', '{"x": "b"}')])
		column = SimpleNamespace(key="x", label="<img src=x onerror=1>")
		where = "emc_planner.emc_planner.doctype.emc_planner_list_type.emc_planner_list_type.columns"
		with patch(where, return_value=[column]), patch.object(history, "versions", return_value=[change]):
			found = frappe.as_json(history.line_events(sheet.name))
		self.assertIn("&lt;img", found)
		self.assertNotIn("<img", found)
