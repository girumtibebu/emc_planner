"""Work item templates: save an item with its sub-items, make them again in another project.

Run: bench --site <site> run-tests --module emc_planner.planner.test_item_templates
"""

import frappe
from frappe.tests import IntegrationTestCase

from emc_planner.planner import item_templates
from emc_planner.planner.test_planner import make_project

NAME = "_Item Template Test"


class TestItemTemplates(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		if frappe.db.exists(item_templates.DOCTYPE, NAME):
			frappe.delete_doc(item_templates.DOCTYPE, NAME, force=True)
		for task_type in ("_Tpl Parent", "_Tpl Child", "_Tpl View"):
			if not frappe.db.exists("Task Type", task_type):
				frappe.get_doc({"doctype": "Task Type", "name": task_type}).insert()
		self.source = make_project("_Item Tpl Source")
		self.target = make_project("_Item Tpl Target")
		self.root = self.task(self.source, "Plan the event", is_group=1)
		self.task(self.source, "Book the venue", parent_task=self.root, type="_Tpl Child", priority="High")
		self.task(self.source, "Send invites", parent_task=self.root)

	def task(self, project, subject, **values):
		return frappe.get_doc({"doctype": "Task", "project": project.name, "subject": subject, **values}).insert().name

	def test_save_and_apply_keeps_the_tree(self):
		item_templates.save_item_template(self.root, NAME, "Steps for an event")
		listed = {t["name"]: t for t in item_templates.list_item_templates()}
		self.assertEqual(listed[NAME]["count"], 3)
		result = item_templates.apply_item_template(self.target.name, NAME, frappe.as_json({"type": "_Tpl View", "ep_state": None}))
		self.assertIsNone(result["view"])
		made = result["items"]
		self.assertEqual([m["subject"] for m in made], ["Plan the event", "Book the venue", "Send invites"])
		self.assertTrue(all(frappe.db.get_value("Task", m["name"], "project") == self.target.name for m in made))
		parent = made[0]["name"]
		self.assertEqual({frappe.db.get_value("Task", m["name"], "parent_task") for m in made[1:]}, {parent})
		# the view's type fills what the template leaves empty; a sub-item of its own type keeps it
		types = [frappe.db.get_value("Task", m["name"], "type") for m in made]
		self.assertEqual(types, ["_Tpl View", "_Tpl Child", "_Tpl View"])
		self.assertEqual(frappe.db.get_value("Task", made[1]["name"], "priority"), "High")

	def test_view_template_brings_its_view_and_items(self):
		self.task(self.source, "Loose item")
		config = {"title": "Event plan", "layout": "Kanban", "filters": [], "group_by": "state", "display": {"show_sub": True}}
		item_templates.save_view_template(self.source.name, frappe.as_json(config), NAME)
		listed = {t["name"]: t for t in item_templates.list_item_templates()}
		self.assertEqual((listed[NAME]["count"], listed[NAME]["view"]), (4, "Event plan"))
		result = item_templates.apply_item_template(self.target.name, NAME, frappe.as_json({"type": "_Tpl View"}))
		view = frappe.get_doc("EMC Planner View", result["view"])
		self.assertEqual((view.project, view.title, view.layout, view.group_by), (self.target.name, "Event plan", "Kanban", "state"))
		self.assertEqual(sorted(m["subject"] for m in result["items"]), ["Book the venue", "Loose item", "Plan the event", "Send invites"])
		# its items keep their own (empty) type: the view on screen does not give them its type
		self.assertIsNone(frappe.db.get_value("Task", result["items"][0]["name"], "type"))
		again = item_templates.apply_item_template(self.target.name, NAME)
		self.assertEqual(frappe.db.get_value("EMC Planner View", again["view"], "title"), "Event plan 2")

	def test_same_name_needs_replace(self):
		item_templates.save_item_template(self.root, NAME)
		with self.assertRaises(frappe.DuplicateEntryError):
			item_templates.save_item_template(self.root, NAME)
		item_templates.save_item_template(self.root, NAME, "new", replace=1)
		self.assertEqual(frappe.db.get_value(item_templates.DOCTYPE, NAME, "description"), "new")

	def test_tags_are_kept_and_removed_with_the_tag_list(self):
		from emc_planner.planner import library

		item_templates.save_item_template(self.root, NAME, tags='["_Outdoor", " _Outdoor ", "_Gala"]')
		self.assertEqual(frappe.db.get_value(item_templates.DOCTYPE, NAME, "tags"), "_Outdoor\n_Gala")
		self.assertIn("_Gala", library.template_tags())
		listed = next(t for t in item_templates.list_item_templates() if t["name"] == NAME)
		self.assertEqual(listed["tags"], ["_Outdoor", "_Gala"])
		# taking a tag off the list takes it off the templates too
		library.save_template_tags([t for t in library.template_tags() if t != "_Gala"])
		self.assertEqual(frappe.db.get_value(item_templates.DOCTYPE, NAME, "tags"), "_Outdoor")

	def test_tags_set_from_the_card(self):
		from emc_planner.planner import library

		item_templates.save_item_template(self.root, NAME)
		got = library.set_template_props("item", NAME, '["_Night", "_Night"]', " lucide-moon#text-ink-blue-7 ")
		self.assertEqual(got, {"tags": ["_Night"], "icon": "lucide-moon#text-ink-blue-7"})
		self.assertEqual(library.set_template_props("item", NAME, icon="")["tags"], ["_Night"])  # tags left out stay
		self.assertIsNone(frappe.db.get_value(item_templates.DOCTYPE, NAME, "icon"))
		self.assertEqual(library.set_template_props("item", NAME, "[]")["tags"], [])
		item_templates.save_item_template(self.root, NAME, replace=1, icon="lucide-star")
		self.assertEqual(frappe.db.get_value(item_templates.DOCTYPE, NAME, "icon"), "lucide-star")
		with self.assertRaises(frappe.ValidationError):
			library.set_template_props("Task", NAME, "[]")  # only the four template kinds

	def test_only_owner_or_manager_deletes(self):
		item_templates.save_item_template(self.root, NAME)
		user = "_tpl_other@example.com"
		if not frappe.db.exists("User", user):
			frappe.get_doc({"doctype": "User", "email": user, "first_name": "Tpl", "send_welcome_email": 0}).insert()
		frappe.set_user(user)
		try:
			with self.assertRaises(frappe.PermissionError):
				item_templates.delete_item_template(NAME)
		finally:
			frappe.set_user("Administrator")
		item_templates.delete_item_template(NAME)
		self.assertFalse(frappe.db.exists(item_templates.DOCTYPE, NAME))
