"""Pages, views, datasheets, list rows and links follow their job, judged by what is stored.

Run: bench --site <site> run-tests --module emc_planner.planner.test_record_access
"""

import frappe
from frappe.exceptions import FrappeTypeError
from frappe.tests import IntegrationTestCase

from emc_planner.planner import api, datasheets, job_access, share
from emc_planner.planner.test_job_access import make_user
from emc_planner.planner.test_task_only import make_project

SCRIPT = '"<img src=x onerror=alert(1)>"'  # valid JSON, which Frappe's sanitiser passes as it is


class TestRecordAccess(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")
		self.user = make_user(f"{frappe.generate_hash(length=6)}@example.com", job_access.ROLE, "Technical Planner", "Projects User")
		self.edit = make_project([{"access_type": "User", "user": self.user, "level": "Edit"}])
		self.view = make_project([{"access_type": "User", "user": self.user, "level": "View"}])
		self.closed = make_project([])
		self.records = {project: self.make_records(project) for project in (self.edit, self.view, self.closed)}

	def make_records(self, project):
		page = self.insert("EMC Planner Page", project, title="Rows", page_kind="List", content="<p>x</p>")
		sheet = self.insert("EMC Planner Datasheet", project, title="Kit", source="Own table")
		return {
			"EMC Planner Page": page,
			"EMC Planner Datasheet": sheet,
			"EMC Planner View": self.insert("EMC Planner View", project, title="List", layout="List", filters="[]"),
			"EMC Planner List Line": self.insert("EMC Planner List Line", datasheet=sheet, item="Cable", qty=1),
			"EMC Planner Share": share.create_share(project, "Public link", expires_days=7)["name"],
			"Task": self.insert("Task", project, subject="Rig"),
		}

	def insert(self, doctype, project=None, **values):
		return frappe.get_doc({"doctype": doctype, **({"project": project} if project else {}), **values}).insert().name

	def test_lists_hold_only_the_jobs_the_user_edits(self):
		frappe.set_user(self.user)
		for doctype, name in self.records[self.edit].items():
			names = frappe.get_list(doctype, pluck="name")
			self.assertIn(name, names, doctype)
			self.assertNotIn(self.records[self.view][doctype], names, doctype)
			self.assertNotIn(self.records[self.closed][doctype], names, doctype)

	def test_records_of_other_jobs_do_not_open(self):
		for doctype, name in self.records[self.edit].items():
			self.assertTrue(frappe.has_permission(doctype, "write", doc=name, user=self.user), doctype)
			for project in (self.view, self.closed):
				self.assertFalse(frappe.has_permission(doctype, "read", doc=self.records[project][doctype], user=self.user), doctype)

	def test_naming_an_open_job_does_not_open_a_record(self):
		frappe.set_user(self.user)
		for doctype in ("EMC Planner Page", "EMC Planner Datasheet", "EMC Planner View", "Task"):
			doc = frappe.get_doc(doctype, self.records[self.closed][doctype])
			doc.project = self.edit
			self.assertFalse(doc.has_permission("write"), doctype)
		line = frappe.get_doc("EMC Planner List Line", self.records[self.closed]["EMC Planner List Line"])
		line.project, line.datasheet = self.edit, self.records[self.edit]["EMC Planner Datasheet"]
		self.assertFalse(line.has_permission("write"))
		view = {"name": self.records[self.closed]["EMC Planner View"], "project": self.edit, "title": "Mine"}
		self.assertRaises(frappe.PermissionError, api.save_view, view)

	def test_datasheets_are_made_and_listed_only_in_an_open_job(self):
		template = frappe.get_all("EMC Planner List Template", pluck="name", limit=1)[0]
		frappe.set_user(self.user)
		for project in (self.view, self.closed):
			self.assertRaises(frappe.PermissionError, datasheets.list_datasheets, project)
			self.assertRaises(frappe.PermissionError, datasheets.create_datasheet, project, "Mine")
			self.assertRaises(frappe.PermissionError, datasheets.create_from_template, project, template)
			self.assertRaises(frappe.PermissionError, datasheets.datasheet_rows, self.records[project]["EMC Planner Datasheet"])
		self.assertTrue(datasheets.create_datasheet(self.edit, "Mine"))

	def test_a_view_user_makes_and_sees_no_links(self):
		frappe.set_user(self.user)
		self.assertRaises(frappe.PermissionError, share.create_share, self.view, "Public link", expires_days=7)
		self.assertEqual(share.list_shares(self.view), [])
		self.assertTrue(share.create_share(self.edit, "Public link", expires_days=7))

	def test_a_link_keeps_its_target_token_and_maker(self):
		frappe.set_user(self.user)
		made = share.create_share(self.edit, "Public link", expires_days=7)["name"]
		changes = {"project": self.closed, "token": "guessme", "owner": "Administrator", "expires_on": "2099-01-01", "source": "Datasheet", "source_name": "x"}
		for field, value in changes.items():
			doc = frappe.get_doc("EMC Planner Share", made)
			doc.set(field, value)
			self.assertRaises((frappe.ValidationError, frappe.PermissionError), doc.save)
		share.revoke_share(made)
		doc = frappe.get_doc("EMC Planner Share", made)
		doc.revoked = 0
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_a_link_made_directly_gets_its_own_token_and_an_end(self):
		frappe.set_user(self.user)
		values = {"doctype": "EMC Planner Share", "project": self.edit, "kind": "Public link", "all_pages": 1, "token": "guessme", "owner": "Administrator"}
		self.assertRaises(frappe.ValidationError, frappe.get_doc(values).insert)  # no expiry date
		doc = frappe.get_doc({**values, "expires_on": "2099-01-01"}).insert()
		self.assertNotEqual(doc.token, "guessme")
		self.assertEqual(doc.owner, self.user)

	def test_a_page_link_closes_when_its_maker_loses_the_job(self):
		frappe.set_user(self.user)
		token = share.create_share(self.edit, "Public link", expires_days=7)["url"].split("t=", 1)[1]
		self.assertNotIn("error", share.get_shared(token))
		frappe.set_user("Administrator")
		job = frappe.get_doc("Project", self.edit)
		job.set("ep_access", [])
		job.save()
		self.assertIn("error", share.get_shared(token))

	def test_a_page_that_is_json_is_still_cleaned(self):
		self.assertNotIn("onerror", share._body(SCRIPT))

	def test_a_task_is_opened_by_its_name_only(self):
		other = {"name": ["!=", self.records[self.edit]["Task"]]}
		self.assertRaises(FrappeTypeError, api.get_item, other)
		self.assertRaises(FrappeTypeError, api.update_item, other, {})
		self.assertRaises(frappe.DoesNotExistError, api.check_project, {"name": ["!=", self.closed]})


class TestLocks(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")
		self.user = make_user(f"{frappe.generate_hash(length=6)}@example.com", "Technical Planner", "Projects User")
		self.project = make_project([])
		self.sheet = frappe.get_doc({"doctype": "EMC Planner Datasheet", "project": self.project, "title": "Kit", "source": "Own table"}).insert()
		self.line = self.row(self.sheet.name).insert()
		self.sheet.set("is_locked", 1)
		self.sheet.save()

	def row(self, sheet):
		return frappe.get_doc({"doctype": "EMC Planner List Line", "datasheet": sheet, "item": "Cable", "qty": 1})

	def test_others_cannot_change_a_locked_datasheet_or_its_rows(self):
		frappe.set_user(self.user)
		for values in ({"title": "Mine"}, {"is_locked": 0}, {"is_locked": 0, "owner": self.user}, {"content": "<p>x</p>"}):
			doc = frappe.get_doc("EMC Planner Datasheet", self.sheet.name)
			doc.update(values)
			self.assertRaises(frappe.ValidationError, doc.save)
		self.assertRaises(frappe.ValidationError, self.row(self.sheet.name).insert)
		line = frappe.get_doc("EMC Planner List Line", self.line.name)
		line.qty = 5
		self.assertRaises(frappe.ValidationError, line.save)
		self.assertRaises(frappe.ValidationError, frappe.delete_doc, "EMC Planner List Line", self.line.name)

	def test_the_owner_still_can(self):
		self.line.qty = 5
		self.line.save()
		self.sheet.content = "<p>x</p>"
		self.sheet.save()
		self.sheet.set("is_locked", 0)
		self.sheet.save()
		frappe.set_user(self.user)
		doc = frappe.get_doc("EMC Planner Datasheet", self.sheet.name)
		doc.title = "Shared kit"
		doc.save()

	def test_a_locked_page_keeps_its_title_and_rows(self):
		page = frappe.get_doc({"doctype": "EMC Planner Page", "project": self.project, "title": "Audio", "page_kind": "List", "is_locked": 1}).insert()
		frappe.set_user(self.user)
		self.assertRaises(frappe.ValidationError, frappe.get_doc({"doctype": "EMC Planner List Line", "page": page.name, "item": "Cable", "qty": 1}).insert)
		page = frappe.get_doc("EMC Planner Page", page.name)
		page.title = "Mine"
		self.assertRaises(frappe.ValidationError, page.save)


class TestActionPlanPrint(IntegrationTestCase):
	def test_it_prints_the_tasks_the_reader_may_open(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.set_user, "Administrator")
		user = make_user(f"{frappe.generate_hash(length=6)}@example.com", job_access.ROLE, "Technical Planner", "Projects User")
		project = make_project([{"access_type": "User", "user": user, "level": "View"}])
		mine, other = (frappe.get_doc({"doctype": "Task", "project": project, "subject": s}).insert() for s in ("Rig <b>truss</b>", "Secret task"))
		mine.db_set("_assign", frappe.as_json([user]))
		html = frappe.get_print("Task", mine.name, "Action Plan")
		self.assertIn("Rig &lt;b&gt;truss&lt;/b&gt;", html)
		self.assertIn("Secret task", html)
		self.assertIn(user, html)
		frappe.set_user(user)
		html = frappe.get_print("Task", mine.name, "Action Plan")
		self.assertIn("Rig &lt;b&gt;truss", html)
		self.assertNotIn("Secret task", html)
