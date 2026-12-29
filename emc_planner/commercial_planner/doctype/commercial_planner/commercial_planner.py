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
		"""Only checks: the plan's own rows go in after_delete, so a refused delete changes nothing."""
		locked = frappe.db.exists("Commercial Planner Version", {"planning": self.name, "status": ["in", ["Frozen", "Approved"]]})
		if locked and self.status != "Cancelled":
			frappe.throw(_("Plan {0} has locked versions. Set its status to Cancelled first, then delete it").format(self.name))
		in_use = links.live_documents(self)
		if in_use:
			frappe.throw(_("Plan {0} is in use. Cancel or delete these first: {1}").format(self.name, ", ".join(in_use)))
		if frappe.db.exists("Commercial Planner Actual", {"planning": self.name}):
			frappe.throw(_("Plan {0} has actual costs and cannot be deleted").format(self.name))

	def after_delete(self):
		for version in frappe.get_all("Commercial Planner Version", {"planning": self.name}, pluck="name"):
			frappe.delete_doc("Commercial Planner Version", version, force=True, ignore_permissions=True, flags={"with_plan": True})
		for doctype in ("Commercial Vendor Quote", "Commercial Planner Expense"):
			frappe.db.delete(doctype, {"planning": self.name})
		frappe.db.set_value("Quotation", {"cp_plan": self.name}, "cp_plan", None, update_modified=False)
