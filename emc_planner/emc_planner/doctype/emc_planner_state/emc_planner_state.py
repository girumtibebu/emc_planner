import frappe
from frappe import _
from frappe.model.document import Document


class EMCPlannerState(Document):
	"""A Kanban column of one project (or, in the older setup, of a Project Type). Its group decides the Task status."""

	def validate(self):
		if bool(self.project) == bool(self.project_type):
			frappe.throw(_("A state belongs to a project or to a project type."))
		if self.state_group != "Started":
			self.is_review = 0
		if self.is_default:
			owner = {"project": self.project} if self.project else {"project_type": self.project_type}
			frappe.db.set_value("EMC Planner State", {**owner, "is_default": 1, "name": ["!=", self.name]}, "is_default", 0)

	def on_trash(self):
		if frappe.db.exists("Task", {"ep_state": self.name}):
			frappe.throw(_("Move the work items in state {0} to another state first.").format(frappe.bold(self.title)))
