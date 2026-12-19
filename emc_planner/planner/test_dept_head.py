"""The department head assigns members to a department task and marks it done; nobody else can.

Run: bench --site erp16.localhost run-tests --module emc_planner.planner.test_dept_head
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from emc_planner.planner import access, department_tasks, job_access

STUDIO = "Studio - EMC"


def ensure_user(email, *roles):
	if not frappe.db.exists("User", email):
		user = frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0}).insert(ignore_permissions=True)
		user.add_roles(*roles)
	frappe.clear_cache(user=email)
	return email


def make_project():
	company = frappe.get_all("Company", pluck="name", limit=1)[0]
	frappe.flags.in_job_planner = True
	try:
		return frappe.get_doc({"doctype": "Project", "project_name": f"zz head {frappe.generate_hash(length=6)}", "company": company}).insert().name
	finally:
		frappe.flags.in_job_planner = False


class TestDepartmentHead(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		access.ensure_department_permissions()
		self.head = ensure_user("zz.head.dept@example.com", job_access.ROLE, access.TECHNICAL)
		self.member = ensure_user("zz.member.dept@example.com", access.TECHNICAL)
		self.outsider = ensure_user("zz.outsider.dept@example.com", access.TECHNICAL)
		frappe.db.set_value("Department", STUDIO, "ep_department_head", self.head)
		self.project = make_project()
		doc = frappe.get_doc("Project", self.project)
		doc.append("ep_access", {"access_type": "User", "user": self.head, "level": "Edit"})
		doc.save(ignore_permissions=True)
		members = [self.head, self.member]
		self.patch = patch.object(department_tasks, "department_members", side_effect=lambda dept: members if dept == STUDIO else [])
		self.patch.start()
		self.addCleanup(self.patch.stop)
		self.task = frappe.get_doc({"doctype": "Task", "subject": "Build the stage", "project": self.project, "department": STUDIO}).insert(ignore_permissions=True).name

	def as_user(self, user):
		frappe.set_user(user)
		self.addCleanup(frappe.set_user, "Administrator")

	def test_head_assigns_a_member(self):
		self.as_user(self.head)
		department_tasks.assign_task(self.task, self.member)
		assigned = frappe.get_all("ToDo", filters={"reference_type": "Task", "reference_name": self.task, "allocated_to": self.member, "status": "Open"})
		self.assertTrue(assigned)
		told = frappe.get_all("Notification Log", filters={"document_name": self.task, "for_user": self.member, "subject": ["like", "%assigned to you%"]})
		self.assertTrue(told)

	def test_head_cannot_assign_someone_outside_the_department(self):
		self.as_user(self.head)
		with self.assertRaises(frappe.ValidationError):
			department_tasks.assign_task(self.task, self.outsider)

	def test_member_cannot_assign_or_complete(self):
		self.as_user(self.member)
		with self.assertRaises(frappe.PermissionError):
			department_tasks.assign_task(self.task, self.member)
		with self.assertRaises(frappe.PermissionError):
			department_tasks.complete_task(self.task)
		self.assertNotEqual(frappe.db.get_value("Task", self.task, "status"), department_tasks.DONE)

	def test_head_marks_the_task_done(self):
		self.as_user(self.head)
		department_tasks.complete_task(self.task)
		self.assertEqual(frappe.db.get_value("Task", self.task, "status"), department_tasks.DONE)

	def test_planner_manager_may_act_for_any_department(self):
		self.as_user("Administrator")
		department_tasks.complete_task(self.task)
		self.assertEqual(frappe.db.get_value("Task", self.task, "status"), department_tasks.DONE)

	def test_head_without_job_access_is_refused(self):
		frappe.set_user("Administrator")
		doc = frappe.get_doc("Project", self.project)
		doc.ep_access = []
		doc.save(ignore_permissions=True)
		self.as_user(self.head)
		with self.assertRaises(frappe.PermissionError):
			department_tasks.complete_task(self.task)

	def test_head_lists_the_departments_they_head(self):
		self.as_user(self.head)
		self.assertIn(STUDIO, department_tasks.my_head_departments())

	def test_member_does_not_see_the_head_list(self):
		self.as_user(self.member)
		self.assertNotIn(STUDIO, department_tasks.my_head_departments())

	def test_only_the_head_sees_the_members(self):
		self.as_user(self.member)
		with self.assertRaises(frappe.PermissionError):
			department_tasks.department_members_for_head(STUDIO)
		self.as_user(self.head)
		self.assertIn(self.member, department_tasks.department_members_for_head(STUDIO))
