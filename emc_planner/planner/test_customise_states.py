import frappe
from frappe.tests import IntegrationTestCase

from emc_planner.planner.work_items import customise_states


class TestCustomiseStates(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.type = frappe.get_doc({"doctype": "Project Type", "project_type": f"zz states {frappe.generate_hash(length=6)}"}).insert().name
		company = frappe.get_all("Company", pluck="name", limit=1)[0]
		self.project = frappe.get_doc(
			{"doctype": "Project", "project_name": f"zz states {frappe.generate_hash(length=6)}", "company": company, "project_type": self.type}
		).insert().name

	def task(self, status):
		return frappe.get_doc({"doctype": "Task", "subject": status, "project": self.project, "status": status}).insert().name

	def test_tasks_keep_their_column(self):
		done, working, review, todo = (self.task(s) for s in ("Completed", "Working", "Pending Review", "Open"))
		self.assertFalse(frappe.db.get_value("Task", done, "ep_state"))  # the standard statuses: no state saved
		states = {s.title: s.name for s in customise_states(self.type)}
		self.assertEqual(list(states), ["Open", "Working", "Pending Review", "Completed", "Cancelled"])
		for task, title in ((done, "Completed"), (working, "Working"), (review, "Pending Review"), (todo, "Open")):
			self.assertEqual(frappe.db.get_value("Task", task, "ep_state"), states[title])
		self.assertEqual(frappe.db.get_value("Task", done, "status"), "Completed")

	def test_only_once(self):
		customise_states(self.type)
		self.assertRaises(frappe.ValidationError, customise_states, self.type)
