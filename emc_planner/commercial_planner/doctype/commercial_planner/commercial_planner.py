import frappe
import frappe.share
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from emc_planner.commercial.services import links, permissions
from emc_planner.commercial.services import version as version_service


class CommercialPlanner(Document):
	def validate(self):
		self.current_stage = version_service.derive_stage(self)
		self.check_owner()
		self.check_contingency()
		self.check_documents()

	def check_owner(self):
		if self.plan_owner and self.has_value_changed("plan_owner"):
			if not frappe.db.exists("User", {"name": self.plan_owner, "enabled": 1, "user_type": "System User"}):
				frappe.throw(_("The plan owner must be an active desk user"))

	def check_contingency(self):
		"""A cost increase that fits in the contingency approves itself, so who asks for one must not raise it."""
		if self.flags.ignore_permissions or flt(self.contingency) <= flt(self.get_db_value("contingency")):
			return
		permissions.require(permissions.has_any_role(permissions.ADMIN_ROLES), _("Only Commercial Management can raise the contingency"))

	def check_documents(self):
		"""The plan shows the amounts of its documents, so a user links only what they may read themself."""
		if self.flags.ignore_permissions:
			return
		for doctype, field in version_service.PLAN_FIELD.items():
			if self.get(field) and self.has_value_changed(field):
				frappe.has_permission(doctype, "read", doc=self.get(field), throw=True)
			links.check_link_change(self, doctype, field, self.get(field) or None)

	def on_update(self):
		if not self.has_value_changed("plan_owner"):
			return
		before = self.get_doc_before_save()
		if before and before.plan_owner:  # the edit right of the owner ends with the ownership
			frappe.share.remove(self.doctype, self.name, before.plan_owner, flags={"ignore_permissions": True})
		if self.plan_owner:
			from emc_planner.commercial.services import job

			job.give_plan_to(self, self.plan_owner)

	def on_trash(self):
		if frappe.db.exists("Commercial Planner Version", {"planning": self.name, "status": ["in", ["Frozen", "Approved"]]}):
			frappe.throw(_("A plan with frozen versions cannot be deleted; set its status to Cancelled instead"))
		for version in frappe.get_all("Commercial Planner Version", {"planning": self.name}, pluck="name"):
			frappe.delete_doc("Commercial Planner Version", version, force=True)
		for doctype in ("Commercial Planner Actual", "Commercial Vendor Quote"):
			frappe.db.delete(doctype, {"planning": self.name})
