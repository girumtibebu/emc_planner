"""A calendar or Gantt view prints as it looks: its mode, zoom, colours, lanes and the dates on screen.

Run: bench --site <site> run-tests --module emc_planner.planner.test_view_charts
"""

import json

import frappe
from frappe.tests import IntegrationTestCase

from emc_planner.planner import share
from emc_planner.planner.test_planner import make_project
from emc_planner.planner.view_charts import PAGE_ROWS, _by_page, calendar, gantt


class TestViewCharts(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.project = make_project("_View Charts Test").name
		cls.rig = cls.add("Rig", "2027-03-01 00:00:00", "2027-03-03 00:00:00", priority="High")
		# Frappe strips tags from a title on save: an older or imported record can still hold them
		frappe.db.set_value("Task", cls.rig, "subject", "Rig <lights>")
		cls.add("Sound check", "2027-03-03 14:00:00", "2027-03-03 16:00:00", priority="Low")
		cls.add("Rehearsal", "2027-03-03 15:00:00", "2027-03-03 17:00:00", priority="Low", depends_on=[{"task": cls.rig}])
		cls.add("Report", "2027-04-20 00:00:00", "2027-04-20 00:00:00", priority="Low")
		cls.add("Someday", None, None)

	@classmethod
	def add(cls, subject, start, end, **values):
		doc = {"doctype": "Task", "subject": subject, "project": cls.project, "exp_start_date": start, "exp_end_date": end}
		return frappe.get_doc({**doc, **values}).insert().name

	def view(self, layout, group_by="priority", **display):
		doc = {"doctype": "EMC Planner View", "title": "Chart", "project": self.project, "layout": layout, "group_by": group_by}
		return frappe.get_doc({**doc, "order_by": "start_date asc", "display": json.dumps(display)}).insert()

	def test_month_shows_the_month_on_screen(self):
		cal = calendar(self.project, self.view("Calendar", cal_mode="month"), "2027-03-01")
		self.assertEqual(cal["title"], "March 2027")
		self.assertEqual(cal["weeks"][0][0]["name"], "Sun")
		self.assertTrue(cal["weeks"][0][0]["outside"])
		by_day = {d["number"]: [e["title"] for e in d["events"]] for w in cal["weeks"] for d in w if not d["outside"]}
		self.assertEqual(by_day[2], ["Rig <lights>"])
		self.assertEqual(by_day[3], ["Rig <lights>", "Sound check", "Rehearsal"])
		self.assertEqual(len(by_day), 31)
		self.assertIn("1 item has no date", cal["note"])

	def test_week_places_overlapping_events_side_by_side(self):
		cal = calendar(self.project, self.view("Calendar", cal_mode="week"), "2027-02-28")
		self.assertEqual(cal["title"], "28 February – 6 March 2027")
		check, rehearsal = cal["days"][3]["timed"]
		self.assertEqual((check["left"], rehearsal["left"], check["width"]), (0.0, 50.0, 50.0))
		self.assertEqual((check["top"], check["height"]), (60.0, 20.0))
		self.assertEqual([e["title"] for e in cal["days"][3]["all_day"]], ["Rig <lights>"])

	def test_day_shows_one_day(self):
		cal = calendar(self.project, self.view("Calendar", cal_mode="day"), "2027-03-03")
		self.assertEqual((len(cal["days"]), cal["title"]), (1, "Wednesday, 3 March 2027"))

	def test_calendar_without_a_date_opens_near_the_work(self):
		self.assertIn("2027", calendar(self.project, self.view("Calendar"))["title"])

	def test_zoom_sets_how_many_pages_the_gantt_takes(self):
		pages = {zoom: len(gantt(self.project, self.view("Gantt", zoom=zoom))["pages"]) for zoom in ("day", "week", "quarter")}
		# at day and week zoom the empty weeks before the report are left out
		self.assertEqual(pages, {"day": 2, "week": 2, "quarter": 1})

	def test_gantt_bars_lanes_and_links(self):
		page = gantt(self.project, self.view("Gantt", zoom="week"))["pages"][0]
		self.assertEqual([r["heading"] for r in page["rows"] if "heading" in r][:2], ["High", "Low"])
		rig = next(r for r in page["rows"] if r.get("title") == "Rig <lights>")
		self.assertAlmostEqual(rig["bar"]["width"], 3 * 100 / 28, places=2)
		self.assertEqual(len(page["links"]), 1)
		self.assertIsNone(next(r for r in page["rows"] if r.get("title") == "Someday")["bar"])

	def test_long_lanes_repeat_their_heading_and_no_heading_ends_a_page(self):
		def lane(name, count):
			return [{"heading": name}, *({"title": f"{name}{n}"} for n in range(count))]

		parts = _by_page([*lane("a", PAGE_ROWS - 2), *lane("b", PAGE_ROWS + 3)])
		self.assertEqual([part[0]["heading"] for part in parts], ["a", "b", "b"])
		self.assertTrue(all(len(part) <= PAGE_ROWS and "title" in part[-1] for part in parts))
		self.assertEqual(sum("title" in row for part in parts for row in part), 2 * PAGE_ROWS + 1)

	def test_closed_lanes_stay_closed(self):
		page = gantt(self.project, self.view("Gantt"), ["Low"])["pages"][0]
		self.assertNotIn("Sound check", [r.get("title") for r in page["rows"]])
		self.assertIn("Low", [r.get("heading") for r in page["rows"]])

	def test_each_layout_starts_on_its_own_format(self):
		for layout, name in (("Calendar", "Planner Calendar"), ("Gantt", "Planner Gantt"), ("Table", "Planner View"), (None, "Planner View")):
			self.assertEqual(share.print_options(self.project, "View", layout)["format"], name)
		self.assertEqual(share.print_options(self.project, "Page", "Gantt")["format"], "Planner Page")

	def test_formats_set_no_page_margin(self):
		# Frappe's Chrome engine puts this CSS on its header and footer pages too: a margin pushes the letterhead off them
		for name in ("Planner Calendar", "Planner Gantt"):
			self.assertNotIn("margin", frappe.db.get_value("Print Format", name, "css"))

	def test_print_draws_what_is_on_screen(self):
		view = self.view("List")
		screen = {"layout": "Calendar", "filters": [], "group_by": "none", "order_by": "manual asc", "display": {"cal_mode": "month"}, "screen": {"date": "2027-04-01"}}

		def html(print_format, **changes):
			config = json.dumps({**screen, **changes})
			return share.print_preview(self.project, source="View", source_name=view.name, print_format=print_format, view_config=config)

		month = html("Planner Calendar")
		self.assertIn("April 2027", month)
		self.assertIn("Report", month)
		self.assertNotIn("Sound check", month)
		chart = html("Planner Gantt", display={"zoom": "week"})
		self.assertIn("Rig &lt;lights&gt;", chart)
		self.assertNotIn("Rig <lights>", chart)
		self.assertIn("orientation: Landscape", chart)
		for mode in ("week", "day"):
			self.assertIn("08:00", html("Planner Calendar", display={"cal_mode": mode}))

	def test_colours_that_are_not_colours_are_dropped(self):
		if not frappe.db.exists("Task Type", "_Chart Type"):
			frappe.get_doc({"doctype": "Task Type", "name": "_Chart Type"}).insert()
		frappe.db.set_value("Task Type", "_Chart Type", "ep_color", 'red"><b>')
		frappe.db.set_value("Task", self.rig, "type", "_Chart Type")
		page = gantt(self.project, self.view("Gantt", bar_color="type"))["pages"][0]
		self.assertEqual(next(r for r in page["rows"] if r.get("title") == "Rig <lights>")["color"], "#8B95A1")

	def test_empty_view_prints_a_message(self):
		empty = make_project("_View Charts Empty").name
		view = frappe.get_doc({"doctype": "EMC Planner View", "title": "Empty", "project": empty, "layout": "Gantt"}).insert()
		html = share.print_preview(empty, source="View", source_name=view.name, print_format="Planner Gantt")
		self.assertIn("Nothing in this view has a date yet", html)
		self.assertTrue(share.print_preview(empty, source="View", source_name=view.name, print_format="Planner Calendar"))
