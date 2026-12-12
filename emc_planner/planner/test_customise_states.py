import json

import frappe
from frappe.tests import IntegrationTestCase

from emc_planner.planner import api, boards
from emc_planner.planner.work_items import customise_states, project_states


def unique(label):
	return f"zz {label} {frappe.generate_hash(length=6)}"


class TestProjectStates(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.type = frappe.get_doc({"doctype": "Project Type", "project_type": unique("type")}).insert().name
		self.project = self.make_project()

	def make_project(self):
		company = frappe.get_all("Company", pluck="name", limit=1)[0]
		frappe.flags.in_job_planner = True  # no commercial plan for these
		try:
			return frappe.get_doc({"doctype": "Project", "project_name": unique("project"), "company": company, "project_type": self.type}).insert().name
		finally:
			frappe.flags.in_job_planner = False

	def task(self, status, project=None):
		return frappe.get_doc({"doctype": "Task", "subject": status, "project": project or self.project, "status": status}).insert().name

	def type_state(self, title, group, order):
		return frappe.get_doc({"doctype": "EMC Planner State", "project_type": self.type, "title": title, "state_group": group, "sort_order": order}).insert().name

	def test_standard_statuses_become_the_projects_own(self):
		done, review, todo = (self.task(s) for s in ("Completed", "Pending Review", "Open"))
		self.assertFalse(frappe.db.get_value("Task", done, "ep_state"))
		states = {s.title: s.name for s in customise_states(self.project)}
		self.assertEqual(list(states), ["Open", "Working", "Pending Review", "Completed", "Cancelled"])
		for task, title in ((done, "Completed"), (review, "Pending Review"), (todo, "Open")):
			self.assertEqual(frappe.db.get_value("Task", task, "ep_state"), states[title])
		self.assertEqual(frappe.db.get_value("Task", done, "status"), "Completed")
		self.assertRaises(frappe.ValidationError, customise_states, self.project)

	def test_type_states_are_copied_and_the_others_keep_them(self):
		ideas, live = self.type_state("Ideas", "Backlog", 0), self.type_state("Live", "Started", 1)
		self.type_state("Done", "Completed", 2)
		other = self.make_project()
		task = self.task("Open")
		frappe.db.set_value("Task", task, "ep_state", live)
		view = frappe.get_doc(
			{"doctype": "EMC Planner View", "project": self.project, "title": "Live only", "layout": "List", "filters": json.dumps([["state", "in", [live]]])}
		).insert().name
		states = {s.title: s.name for s in customise_states(self.project)}
		self.assertEqual(list(states), ["Ideas", "Live", "Done"])
		self.assertNotIn(ideas, states.values())
		self.assertEqual(frappe.db.get_value("Task", task, "ep_state"), states["Live"])  # same column
		self.assertIn(states["Live"], frappe.db.get_value("EMC Planner View", view, "filters"))
		self.assertEqual([s.name for s in project_states(other)][:2], [ideas, live])  # the other project is untouched
		frappe.db.set_value("EMC Planner State", states["Live"], "title", "On air")
		self.assertEqual(project_states(other)[1].title, "Live")

	def test_a_template_carries_states_and_types(self):
		customise_states(self.project)
		first = project_states(self.project)[0]
		frappe.db.set_value("EMC Planner State", first.name, "title", "Briefed")
		types = frappe.get_all("Task Type", pluck="name", limit=2)
		api.set_project_types(self.project, json.dumps(types))
		board = boards.take(self.project)
		new = self.make_project()
		boards.apply(new, board)
		titles = [s.title for s in project_states(new)]
		self.assertEqual(titles[0], "Briefed")
		self.assertNotIn(first.name, [s.name for s in project_states(new)])  # copies, not shared
		self.assertEqual(json.loads(frappe.db.get_value("Project", new, "ep_types")), types)

	def test_types_offered(self):
		all_types = frappe.get_all("Task Type", pluck="name")
		if len(all_types) < 2:
			self.skipTest("needs two task types")
		api.set_project_types(self.project, json.dumps([all_types[0]]))
		frappe.get_doc({"doctype": "Task", "subject": "typed", "project": self.project, "type": all_types[1]}).insert()
		offered = [t.name for t in api.project_types(frappe.get_doc("Project", self.project))]
		self.assertEqual(sorted(offered), sorted(all_types[:2]))  # the choice, plus a type already in use
		api.set_project_types(self.project, "[]")
		self.assertEqual(len(api.project_types(frappe.get_doc("Project", self.project))), len(all_types))
