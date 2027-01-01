import re

import frappe
from frappe import _
from frappe.model.document import Document

from emc_planner.planner import access


def type_name(title, project=None):
	"""Two projects can each have a type with the same title."""
	return f"{title} - {project}" if project else title


class EMCEventActivity(Document):
	def autoname(self):
		self.name = type_name(self.activity_name, self.project)

	def validate(self):
		self.check_access()
		before = self.get_doc_before_save()
		if before and before.project != self.project:
			before.check_access()
		others = frappe.get_all(self.doctype, filters={"activity_name": self.activity_name, "name": ["!=", "" if self.is_new() else self.name]}, pluck="project")
		if any(not project or project == self.project for project in others):
			frappe.throw(_("There is already a type called {0}.").format(self.activity_name))
		if self.color and not re.fullmatch(r"#[0-9a-fA-F]{6}", self.color):
			frappe.throw(_("Pick a color such as #3B82F6."))

	def before_rename(self, old, new, merge=False):
		self.check_access()

	def on_trash(self):
		self.check_access()

	def check_access(self):
		"""A type of all projects is a manager's; a project's own type follows the right to edit that project."""
		if self.project:
			frappe.has_permission("Project", "write", self.project, throw=True)
		elif not access.is_manager():
			frappe.throw(_("All projects share {0}. Only a Planner Manager can change it.").format(self.activity_name), frappe.PermissionError)
