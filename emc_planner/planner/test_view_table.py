"""A printed or shared view keeps the planner's groups, columns, order and widths.

Run: bench --site <site> run-tests --module emc_planner.planner.test_view_table
"""

import json
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from emc_planner.planner import share
from emc_planner.planner.test_planner import make_project
from emc_planner.planner.view_table import _time_text, _tree_order, view_table


class TestViewTable(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.project = make_project("_View Table Test").name
		if not frappe.db.exists("Task Type", "_Show Row"):
			frappe.get_doc({"doctype": "Task Type", "name": "_Show Row"}).insert()
		cls.add("Dinner", "2027-03-02 19:00:00", "2027-03-02 20:30:00", priority="High")
		cls.add("Doors open", "2027-03-01 17:30:00", "2027-03-01 18:00:00", priority="Low")
		cls.add("Load in", "2027-03-01 08:00:00", "2027-03-01 12:00:00", priority="High")
		cls.add("Unplanned", None, None, status="Completed")

	@classmethod
	def add(cls, subject, start, end, **values):
		doc = {"doctype": "Task", "subject": subject, "project": cls.project, "type": "_Show Row", "exp_start_date": start, "exp_end_date": end}
		return frappe.get_doc({**doc, **values}).insert()

	def view(self, group_by="day", layout="Table", **display):
		doc = {"doctype": "EMC Planner View", "title": "Show", "project": self.project, "layout": layout, "group_by": group_by, "order_by": "start_date asc"}
		return frappe.get_doc({**doc, "filters": '[["type", "in", ["_Show Row"]]]', "display": json.dumps(display)}).insert()

	def letterhead(self):
		# a letterhead reads the whole document, which a plain preview does not
		doc = {"doctype": "Letter Head", "letter_head_name": "_View Head", "source": "HTML", "content": "<b>{{ doc.title }}</b>"}
		return frappe.get_doc(doc).insert().name

	def table(self, *args, **kwargs):
		return view_table(self.project, self.view(*args, **kwargs))

	def test_run_of_show_table_is_grouped_by_day(self):
		table = self.table(card_fields=["time", "assignees"])
		self.assertEqual([c["label"] for c in table["columns"]], ["Title", "Start", "End", "People"])
		rows = [r for r in table["rows"] if r["subject"] != "Unplanned"]
		self.assertEqual([r["subject"] for r in rows], ["Load in", "Doors open", "Dinner"])
		self.assertEqual((rows[0]["start"], rows[0]["end"]), ("08:00", "12:00"))
		self.assertEqual(rows[0]["_group"], "Monday, 1 March 2027")
		self.assertEqual(rows[1]["_group"], rows[0]["_group"])
		self.assertEqual(table["rows"][-1]["_group"], "No date")

	def test_other_layouts_put_the_time_first_under_a_day(self):
		table = self.table("day", "List", card_fields=["time", "assignees"])
		self.assertEqual([c["key"] for c in table["columns"]], ["time", "subject", "assignees"])
		self.assertIn("08:00 – 12:00", [r["time"] for r in table["rows"]])

	def test_action_plan_shows_state_titles_and_dates(self):
		table = self.table("state", "List", card_fields=["state", "time", "assignees"])
		self.assertEqual([c["key"] for c in table["columns"]], ["subject", "start", "end", "assignees"])
		self.assertEqual(table["group_by"], "State")
		self.assertTrue(all(row["_group"] for row in table["rows"]))

	def test_hidden_completed_items_stay_hidden(self):
		self.assertNotIn("Unplanned", [r["subject"] for r in self.table(show_completed=False)["rows"]])

	def test_priority_groups_keep_the_planner_order(self):
		groups = list(dict.fromkeys(r["_group"] for r in self.table("priority")["rows"]))
		self.assertEqual([g for g in groups if g in ("High", "Low")], ["High", "Low"])

	def test_arranged_columns_keep_their_order_and_widths(self):
		table = self.table(card_fields=["time", "priority"], col_order=["priority", "exp_end_date"], col_widths={"subject": 404})
		self.assertEqual([c["key"] for c in table["columns"]], ["priority", "end", "subject", "start"])
		self.assertEqual(table["columns"][2]["width"], 404)

	def test_print_uses_the_table_on_screen_without_saving_it(self):
		view = self.view(card_fields=["time"])
		screen = {"layout": "Table", "filters": json.loads(view.filters), "group_by": "none", "order_by": "start_date asc", "display": {"card_fields": ["priority"]}}
		html = share.print_preview(self.project, source="View", source_name=view.name, print_format="Planner View", letterhead=self.letterhead(), view_config=json.dumps(screen))
		self.assertIn(">Priority</th>", html)
		self.assertNotIn(">Start</th>", html)
		self.assertNotIn('<tr class="planner-group">', html)
		self.assertEqual(frappe.db.get_value("EMC Planner View", view.name, "group_by"), "day")

	def test_bad_screen_settings_are_refused(self):
		view = self.view()
		for bad in ("[]", '{"display": []  , "filters": [["owner; drop", "=", 1]]}', '{"group_by": "x"}', '{"order_by": "x"}', '{"display": "x"}'):
			with self.assertRaises(frappe.ValidationError):
				share.print_preview(self.project, source="View", source_name=view.name, view_config=bad)

	def test_every_grouping_and_layout_prints(self):
		for group_by in ("day", "state", "state_group", "priority", "type", "group", "assignee", "created_by", "none", "milestone", "parent"):
			self.assertEqual(len(self.table(group_by)["rows"]), 4, group_by)
		for layout in ("List", "Table", "Kanban", "Gantt", "Calendar"):
			self.assertEqual(len(self.table("state", layout)["rows"]), 4, layout)

	def test_type_properties_have_their_own_column(self):
		# a real property alters the Task table, which would commit the test's records: stand one in on a field Task has
		prop = frappe._dict(label="Stage area", fieldname="color", task_type="_Show Row", property_type="Text", options="")
		frappe.db.set_value("Task", {"project": self.project, "subject": "Dinner"}, "color", "Main <hall>")
		view = self.view(card_fields=["time", "properties"])
		with patch("emc_planner.planner.view_table.properties", return_value=[prop]):
			table = view_table(self.project, view)
			html = share.print_preview(self.project, source="View", source_name=view.name, print_format="Planner View")
		self.assertEqual([c["label"] for c in table["columns"]], ["Title", "Start", "End", "Stage area"])
		self.assertIn("Main &lt;hall&gt;", html)
		self.assertNotIn("Main <hall>", html)

	def test_time_text(self):
		self.assertEqual(_time_text("2027-03-01 18:00:00", "2027-03-01 18:20:00"), "18:00 – 18:20")
		self.assertEqual(_time_text("2027-03-01 00:00:00", "2027-03-01 00:00:00"), "")
		self.assertEqual(_time_text(None, None), "")
		self.assertRegex(_time_text("2027-03-01 22:00:00", "2027-03-02 02:00:00"), r"^22:00 – .*2027.* 02:00$|^22:00 – .*02.*02:00$")

	def test_sub_items_follow_their_parent_even_in_a_loop(self):
		rows = [frappe._dict(name=n, parent_task=p) for n, p in (("a", None), ("b", None), ("a1", "a"), ("x", "y"), ("y", "x"))]
		self.assertEqual([r.name for r in _tree_order(rows)], ["a", "a1", "b", "x", "y"])

	def test_public_link_carries_only_the_view_columns(self):
		view = self.view(card_fields=["time"])
		data = share._source_data(self.project, "View", view.name)
		self.assertEqual(set(data["rows"][0]), {"subject", "start", "end", "_group", "_sort"})
		self.assertEqual(data["group_by"], "Day")

	def test_print_has_a_heading_for_each_day(self):
		view = self.view(card_fields=["time"])
		html = share.print_preview(self.project, source="View", source_name=view.name, print_format="Planner View")
		self.assertEqual(html.count('<tr class="planner-group">'), 3)
