"""Job access for restricted planner users: who sees which job, and whether they may change it.

Run: bench --site erp16.localhost run-tests --module emc_planner.planner.test_job_access
"""

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from emc_planner.planner import access, job_access


def row(access_type, level="View", department=None, user=None):
	return frappe._dict(access_type=access_type, department=department, user=user, level=level)


def unique(label):
	return f"zz {label} {frappe.generate_hash(length=6)}"


def make_user(email, *roles):
	if frappe.db.exists("User", email):
		frappe.delete_doc("User", email, force=True, ignore_permissions=True)
	user = frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0})
	user.insert(ignore_permissions=True)
	if roles:
		user.add_roles(*roles)
	frappe.clear_cache(user=email)
	return email


def make_project():
	company = frappe.get_all("Company", pluck="name", limit=1)[0]
	frappe.flags.in_job_planner = True  # no commercial plan for these tests
	try:
		return frappe.get_doc({"doctype": "Project", "project_name": unique("job"), "company": company}).insert().name
	finally:
		frappe.flags.in_job_planner = False


class TestJobAccessRules(IntegrationTestCase):
	"""The pure rule: no database, no hooks."""

	def test_department_row_gives_view_to_its_members(self):
		rows = [row("Department", department="Studio - EMC")]
		self.assertEqual(job_access.level_from_rows(rows, "a@example.com", {"Studio - EMC"}), "View")

	def test_other_department_gives_nothing(self):
		rows = [row("Department", department="Studio - EMC")]
		self.assertIsNone(job_access.level_from_rows(rows, "a@example.com", {"Events - EMC"}))

	def test_user_row_is_for_that_user_only(self):
		rows = [row("User", user="a@example.com")]
		self.assertEqual(job_access.level_from_rows(rows, "a@example.com", set()), "View")
		self.assertIsNone(job_access.level_from_rows(rows, "b@example.com", set()))

	def test_edit_beats_view(self):
		rows = [row("Department", "View", department="Studio - EMC"), row("User", "Edit", user="a@example.com")]
		self.assertEqual(job_access.level_from_rows(rows, "a@example.com", {"Studio - EMC"}), "Edit")

	def test_no_rows_gives_nothing(self):
		self.assertIsNone(job_access.level_from_rows([], "a@example.com", {"Studio - EMC"}))


class TestJobAccessOnProject(IntegrationTestCase):
	"""The Project hook and list filter, with a restricted user on a real job."""

	def setUp(self):
		frappe.set_user("Administrator")
		access.ensure_department_permissions()
		self.email = make_user(f"{frappe.generate_hash(length=6)}@example.com", job_access.ROLE)
		self.addCleanup(lambda: frappe.delete_doc("User", self.email, force=True, ignore_permissions=True))
		self.project = make_project()
		self.addCleanup(lambda: frappe.delete_doc("Project", self.project, force=True, ignore_permissions=True))
		self.other = make_project()
		self.addCleanup(lambda: frappe.delete_doc("Project", self.other, force=True, ignore_permissions=True))

	def grant(self, project, *rows):
		doc = frappe.get_doc("Project", project)
		for r in rows:
			doc.append("ep_access", r)
		doc.save(ignore_permissions=True)

	def can(self, ptype, project, departments):
		with patch.object(job_access, "user_departments", return_value=departments):
			return frappe.has_permission("Project", ptype, project, user=self.email)

	def test_restricted_user_without_a_row_cannot_open_the_job(self):
		self.assertFalse(self.can("read", self.project, {"Studio - EMC"}))

	def test_department_view_opens_for_read_but_not_write(self):
		self.grant(self.project, {"access_type": "Department", "department": "Studio - EMC", "level": "View"})
		self.assertTrue(self.can("read", self.project, {"Studio - EMC"}))
		self.assertFalse(self.can("write", self.project, {"Studio - EMC"}))

	def test_department_edit_allows_write(self):
		self.grant(self.project, {"access_type": "Department", "department": "Studio - EMC", "level": "Edit"})
		self.assertTrue(self.can("write", self.project, {"Studio - EMC"}))

	def test_user_row_opens_the_job_for_that_user_only(self):
		self.grant(self.project, {"access_type": "User", "user": self.email, "level": "View"})
		self.assertTrue(self.can("read", self.project, set()))

	def test_a_different_department_is_refused(self):
		self.grant(self.project, {"access_type": "Department", "department": "Studio - EMC", "level": "Edit"})
		self.assertFalse(self.can("read", self.project, {"Events - EMC"}))

	def test_list_holds_only_the_open_jobs(self):
		self.grant(self.project, {"access_type": "Department", "department": "Studio - EMC", "level": "Edit"})
		frappe.set_user(self.email)
		try:
			with patch.object(job_access, "user_departments", return_value={"Studio - EMC"}):
				names = frappe.get_list("Project", filters={"name": ["in", [self.project, self.other]]}, pluck="name")
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(names, [self.project])

	def test_only_planner_department_role_is_restricted(self):
		plain = make_user(f"{frappe.generate_hash(length=6)}@example.com", "Technical Planner")
		self.addCleanup(lambda: frappe.delete_doc("User", plain, force=True, ignore_permissions=True))
		self.assertFalse(job_access.is_restricted(plain))
		self.assertTrue(job_access.is_restricted(self.email))

	def test_a_view_row_does_not_list_the_job(self):
		self.grant(self.project, {"access_type": "Department", "department": "Studio - EMC", "level": "View"})
		frappe.set_user(self.email)
		try:
			with patch.object(job_access, "user_departments", return_value={"Studio - EMC"}):
				names = frappe.get_list("Project", filters={"name": ["in", [self.project, self.other]]}, pluck="name")
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(names, [])
