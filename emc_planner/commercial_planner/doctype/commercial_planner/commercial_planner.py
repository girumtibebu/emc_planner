import frappe
from frappe import _
from frappe.model.document import Document

from emc_planner.commercial.services import version as version_service


class CommercialPlanner(Document):
	def validate(self):
		self.current_stage = version_service.derive_stage(self)

	def on_update(self):
		if self.plan_owner and self.has_value_changed("plan_owner"):
			from emc_planner.commercial.services import job

			job.give_plan_to(self, self.plan_owner)

	def on_trash(self):
		if frappe.db.exists("Commercial Planner Version", {"planning": self.name, "status": ["in", ["Frozen", "Approved"]]}):
			frappe.throw(_("A plan with frozen versions cannot be deleted; set its status to Cancelled instead"))
		for version in frappe.get_all("Commercial Planner Version", {"planning": self.name}, pluck="name"):
			frappe.delete_doc("Commercial Planner Version", version, force=True)
		for doctype in ("Commercial Planner Actual", "Commercial Vendor Quote"):
			frappe.db.delete(doctype, {"planning": self.name})
