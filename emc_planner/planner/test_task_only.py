"""Task-only access: a View-only department user sees their own tasks in a job, not the job list, pages or views.

Run through the planner runner with emc_planner.planner.test_task_only.
"""

import json

import frappe
from frappe.tests import IntegrationTestCase

from emc_planner.planner import boards, job_access

PRINT = "Studio - EMC"  # stands in for Print in the tests
OTHER = "Branding & Design - EMC"  # stands in for Events' other team


def make_user(email, roles):
	if not frappe.db.exists("User", email):
		frappe.get_doc({"doctype": "User", "email": email, "first_name": "Tester", "send_welcome_email": 0, "enabled": 1, "user_type": "System User"}).insert(ignore_permissions=True)
	user = frappe.get_doc("User", email)
	user.add_roles(*roles)
	return email


def make_employee(user, department, name):
	existing = frappe.db.get_value("Employee", {"user_id": user}, "name")
	if existing:
		return frappe.get_doc("Employee", existing)
	return frappe.get_doc({
		"doctype": "Employee",
		"first_name": f"Tester {name}",
		"gender": frappe.get_all("Gender", pluck="name", limit=1)[0],
		"date_of_birth": "1995-01-01",
		"date_of_joining": "2026-01-01",
		"company": frappe.get_all("Company", pluck="name", limit=1)[0],
		"department": department,
		"status": "Active",
		"user_id": user,
	}).insert(ignore_mandatory=True)


def make_project(rows):
	frappe.flags.in_job_planner = True
	try:
		project = frappe.get_doc({
			"doctype": "Project",
			"project_name": f"zz task only {frappe.generate_hash(length=6)}",
			"company": frappe.get_all("Company", pluck="name", limit=1)[0],
			"ep_access": rows,
		}).insert()
	finally:
		frappe.flags.in_job_planner = False
	return project.name


class TestTaskOnly(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.user = make_user("print.tester@example.com", [job_access.ROLE, "Technical Planner"])
		make_employee(self.user, PRINT, "print")
		self.project = make_project([{"access_type": "Department", "department": PRINT, "level": "View"}])
		self.edit_project = make_project([{"access_type": "Department", "department": PRINT, "level": "Edit"}])
		self.print_task = self.task(self.project, PRINT, "Print job")
		self.other_task = self.task(self.project, OTHER, "Other team job")
		self.assigned_task = self.task(self.project, OTHER, "Assigned to me")
		frappe.db.set_value("Task", self.assigned_task, "_assign", json.dumps([self.user]))
		self.edit_task = self.task(self.edit_project, OTHER, "Whole job")

	def task(self, project, department, subject):
		return frappe.get_doc({"doctype": "Task", "subject": subject, "project": project, "department": department}).insert().name

	def visible_names(self, project):
		frappe.set_user(self.user)
		return {row["name"] for row in boards.take(project)["items"]}

	def test_a_view_user_sees_their_own_tasks_in_the_job(self):
		self.assertEqual(self.visible_names(self.project), {self.print_task, self.assigned_task})

	def test_pages_views_and_parts_are_hidden_from_a_view_user(self):
		frappe.set_user(self.user)
		package = boards.take(self.project)
		self.assertEqual(package["pages"], [])
		self.assertEqual(package["views"], [])
		self.assertEqual(package["parts"], [])

	def test_the_job_is_not_in_the_project_list(self):
		frappe.set_user(self.user)
		self.assertNotIn(self.project, frappe.get_list("Project", pluck="name"))

	def test_the_task_check_refuses_other_teams_tasks(self):
		frappe.set_user(self.user)
		self.assertTrue(frappe.has_permission("Task", "read", doc=self.print_task, user=self.user))
		self.assertTrue(frappe.has_permission("Task", "read", doc=self.assigned_task, user=self.user))
		self.assertFalse(frappe.has_permission("Task", "read", doc=self.other_task, user=self.user))

	def test_a_task_list_query_holds_only_their_tasks(self):
		frappe.set_user(self.user)
		names = set(frappe.get_list("Task", filters={"project": self.project}, pluck="name"))
		self.assertEqual(names, {self.print_task, self.assigned_task})

	def test_an_edit_user_sees_the_whole_job(self):
		self.assertEqual(self.visible_names(self.edit_project), {self.edit_task})


class TestMyTasks(TestTaskOnly):
	_integration_test_case_class_setup_done = None  # inherited, it skips Frappe's rollback and the test data stays

	def test_my_tasks_holds_only_the_users_tasks(self):
		from emc_planner.planner import my_tasks

		frappe.set_user(self.user)
		names = {row["name"] for row in my_tasks.my_tasks()}
		self.assertTrue({self.print_task, self.assigned_task} <= names)
		self.assertNotIn(self.other_task, names)
		self.assertNotIn(self.edit_task, names)
