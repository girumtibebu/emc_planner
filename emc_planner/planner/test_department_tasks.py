"""Tasks for departments: members are told when a task is given to their department.

Run: bench --site erp16.localhost run-tests --module emc_planner.planner.test_department_tasks
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from emc_planner.planner import department_tasks

REAL_MEMBERS = department_tasks.department_members

def ensure_user(email):
	if not frappe.db.exists("User", email):
		frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0}).insert(ignore_permissions=True)

def ensure_user(email):
	if not frappe.db.exists("User", email):
		frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0}).insert(ignore_permissions=True)


def make_project():
	company = frappe.get_all("Company", pluck="name", limit=1)[0]
	frappe.flags.in_job_planner = True
	try:
		return frappe.get_doc({"doctype": "Project", "project_name": f"zz tasks {frappe.generate_hash(length=6)}", "company": company}).insert().name
	finally:
		frappe.flags.in_job_planner = False


def alerts_for(task):
	return frappe.get_all("Notification Log", filters={"document_type": "Task", "document_name": task}, fields=["for_user", "link", "subject"], order_by="for_user asc")


class TestDepartmentTasks(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.project = make_project()
		self.members = ["zz.studio1@example.com", "zz.studio2@example.com", "zz.head@example.com"]
		for email in [*self.members, "zz.events@example.com"]:
			ensure_user(email)
		for email in [*self.members, "zz.events@example.com"]:
			ensure_user(email)
		self.patch = patch.object(department_tasks, "department_members", side_effect=lambda dept: self.members if dept == "Studio - EMC" else ["zz.events@example.com"])
		self.patch.start()
		self.addCleanup(self.patch.stop)

	def make_task(self, department, subject="Build the stage"):
		return frappe.get_doc({"doctype": "Task", "subject": subject, "project": self.project, "department": department}).insert()

	def test_members_are_told_with_a_planner_link(self):
		task = self.make_task("Studio - EMC")
		alerts = alerts_for(task.name)
		self.assertEqual([a.for_user for a in alerts], sorted(self.members))
		self.assertTrue(all(a.link.endswith(f"/project-planner/{self.project}") for a in alerts))
		self.assertTrue(all("Build the stage" in a.subject for a in alerts))

	def test_no_department_no_alerts(self):
		task = self.make_task(None)
		self.assertEqual(alerts_for(task.name), [])

	def test_moving_to_another_department_tells_the_new_members(self):
		task = self.make_task("Studio - EMC")
		before = len(alerts_for(task.name))
		task.department = "Events - EMC"
		task.save()
		after = alerts_for(task.name)
		self.assertEqual(len(after), before + 1)
		self.assertIn("zz.events@example.com", [a.for_user for a in after])

	def test_saving_without_a_department_change_adds_no_alerts(self):
		task = self.make_task("Studio - EMC")
		before = len(alerts_for(task.name))
		task.subject = "Build the stage again"
		task.save()
		self.assertEqual(len(alerts_for(task.name)), before)

	def test_the_actor_is_not_told(self):
		# Administrator is the signed-in user who gives the task, so they are not told
		with patch.object(department_tasks, "department_members", return_value=["Administrator", self.members[0]]):
			task = self.make_task("Studio - EMC", subject="By the actor")
		for_users = [a.for_user for a in alerts_for(task.name)]
		self.assertNotIn("Administrator", for_users)
		self.assertIn(self.members[0], for_users)

	def test_members_include_the_head_once(self):
		with patch.object(department_tasks.frappe, "get_all", return_value=["zz.studio1@example.com", "zz.studio1@example.com"]):
			with patch.object(department_tasks.frappe.db, "get_value", return_value="zz.head@example.com"):
				members = REAL_MEMBERS("Studio - EMC")
		self.assertEqual(members, ["zz.head@example.com", "zz.studio1@example.com"])
