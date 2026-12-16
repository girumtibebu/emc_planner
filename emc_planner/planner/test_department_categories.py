"""Department categories: a department's tasks are filed under its category, and views can filter by department.

Run: bench --site erp16.localhost run-tests --module emc_planner.planner.test_department_categories
"""

import frappe
from frappe.tests import IntegrationTestCase

from emc_planner.planner import department_categories, filters

STUDIO = "Studio - EMC"
EVENTS = "Events - EMC"


def make_project():
	company = frappe.get_all("Company", pluck="name", limit=1)[0]
	frappe.flags.in_job_planner = True
	try:
		return frappe.get_doc({"doctype": "Project", "project_name": f"zz cat {frappe.generate_hash(length=6)}", "company": company}).insert().name
	finally:
		frappe.flags.in_job_planner = False


class TestDepartmentCategories(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.project = make_project()

	def make_task(self, **fields):
		return frappe.get_doc({"doctype": "Task", "subject": "A task", "project": self.project, **fields}).insert()

	def test_a_department_task_is_filed_under_the_departments_category(self):
		task = self.make_task(department=STUDIO)
		category = frappe.db.get_value("EMC Action Category", {"project": self.project, "department": STUDIO}, ["name", "title"], as_dict=True)
		self.assertEqual(task.ep_action_category, category.name)
		self.assertEqual(category.title, frappe.db.get_value("Department", STUDIO, "department_name"))

	def test_second_task_reuses_the_category(self):
		first = self.make_task(department=STUDIO)
		second = self.make_task(department=STUDIO, subject="Another")
		self.assertEqual(first.ep_action_category, second.ep_action_category)
		self.assertEqual(frappe.db.count("EMC Action Category", {"project": self.project, "department": STUDIO}), 1)

	def test_a_task_in_a_department_category_takes_the_department(self):
		category = department_categories.ensure_department_category(self.project, EVENTS)
		task = self.make_task(ep_action_category=category)
		self.assertEqual(task.department, EVENTS)

	def test_a_task_with_no_department_stays_unfiled(self):
		task = self.make_task()
		self.assertFalse(task.ep_action_category)
		self.assertFalse(task.department)

	def test_one_category_per_department_in_a_job(self):
		department_categories.ensure_department_category(self.project, STUDIO)
		other = frappe.get_doc({"doctype": "EMC Action Category", "title": "Studio again", "project": self.project, "department": STUDIO})
		with self.assertRaises(frappe.ValidationError):
			other.insert()

	def test_views_can_filter_by_department(self):
		self.assertEqual(filters.ATTRIBUTES["department"], "department")
		filters.validate_filters([["department", "=", STUDIO]])


class TestMovingBetweenDepartments(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.project = make_project()
		self.task = frappe.get_doc({"doctype": "Task", "subject": "Moves", "project": self.project, "department": STUDIO}).insert()

	def reload(self):
		return frappe.get_doc("Task", self.task.name)

	def test_moving_a_task_moves_it_to_the_new_departments_category(self):
		task = self.reload()
		task.department = EVENTS
		task.save()
		category = department_categories.ensure_department_category(self.project, EVENTS)
		self.assertEqual(self.reload().ep_action_category, category)

	def test_clearing_the_department_takes_the_task_out_of_its_category(self):
		task = self.reload()
		task.department = None
		task.save()
		fresh = self.reload()
		self.assertFalse(fresh.department)
		self.assertFalse(fresh.ep_action_category)

	def test_a_task_in_a_generic_category_keeps_it_when_given_a_department(self):
		generic = frappe.get_doc({"doctype": "EMC Action Category", "title": "Generic", "project": self.project}).insert()
		task = self.reload()
		task.department = None
		task.ep_action_category = generic.name
		task.save()
		task = self.reload()
		task.department = EVENTS
		task.save()
		self.assertEqual(self.reload().ep_action_category, generic.name)


class TestTaskFollowsProjectDepartment(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.project = make_project()
		frappe.db.set_value("Project", self.project, "department", STUDIO)

	def test_a_new_task_takes_the_projects_department(self):
		task = frappe.get_doc({"doctype": "Task", "subject": "Follows", "project": self.project}).insert()
		self.assertEqual(task.department, STUDIO)
		self.assertEqual(task.ep_action_category, frappe.db.get_value("EMC Action Category", {"project": self.project, "department": STUDIO}))

	def test_a_task_can_have_another_department(self):
		task = frappe.get_doc({"doctype": "Task", "subject": "Other", "project": self.project, "department": EVENTS}).insert()
		self.assertEqual(task.department, EVENTS)
