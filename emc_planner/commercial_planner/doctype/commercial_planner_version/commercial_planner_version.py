import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, get_link_to_form

from emc_planner.commercial.services import links, selling, tree
from emc_planner.commercial.services import version as version_service

FROZEN = ("Frozen", "Approved")
# written only by the services that lock, approve and convert: read-only in a form, but a form is not a guard
APPROVAL_FIELDS = ("status", "lock_kind", "lock_reason", "round_no", "frozen_by", "frozen_on", "approved_by", "approved_on",
	"is_revision", "revision_status", "approval_reasons", "reject_reason", "contingency_used")
SERVICE_FIELDS = (*APPROVAL_FIELDS, "planning", "version_no", "reference_role", "template", "created_from_version",
	"source_doctype", "source_name", "currency", "company")


class CommercialPlannerVersion(Document):
	def autoname(self):
		self.name = f"{self.planning}-V{self.version_no:02d}"

	def before_insert(self):
		self.version_no = version_service.next_version_no(self.planning)
		plan = frappe.db.get_value("Commercial Planner", self.planning, ["currency", "company"], as_dict=True)
		self.currency, self.company = plan.currency, plan.company

	def validate(self):
		self.guard_frozen()
		self.require_reason()
		self.check_documents()
		selling.validate_links(self)
		self.compute()

	def on_update(self):
		version_service.refresh_pointers(self.planning)

	def on_trash(self):
		if self.flags.with_plan:
			return
		block = links.delete_block(self)
		if block:
			documents = [f"{_(ref['doctype'])} {get_link_to_form(ref['doctype'], ref['name'])} ({_(ref['status'])})" for ref in block["references"]]
			frappe.throw("<br>".join([block["reason"], *documents]), title=_("This version cannot be deleted"))
		# the versions made from this one now follow the one it was made from
		frappe.db.set_value(
			"Commercial Planner Version", {"created_from_version": self.name}, "created_from_version", self.created_from_version, update_modified=False
		)

	def after_delete(self):
		version_service.refresh_pointers(self.planning)

	def guard_frozen(self):
		if self.flags.allow_frozen_write:
			return
		if self.is_new():  # a version starts as a plain working one; the services lock or approve it after
			changed = [f for f in APPROVAL_FIELDS if self.get(f) and self.get(f) != "Working"]
			if self.reference_role == "Budget":
				changed.append("reference_role")
		else:
			changed = [f for f in SERVICE_FIELDS if self.has_value_changed(f)]
		if self.get_db_value("status") in FROZEN:
			frappe.throw(_("{0} is frozen and cannot be changed").format(self.name), frappe.ValidationError)
		if changed:
			labels = ", ".join(_(self.meta.get_label(f)) for f in changed)
			frappe.throw(_("{0} cannot be set by hand: use the planner's submit, approve and reject").format(labels), frappe.PermissionError)

	def check_documents(self):
		"""The planner shows the items and amounts of the documents named here. One the plan does not have yet must be
		one the user may read."""
		if self.flags.ignore_permissions:
			return
		named = {("Purchase Order", row.purchase_order) for row in self.items} | {("Sales Order", row.variation_order) for row in self.items}
		named.add((self.source_doctype, self.source_name))
		named -= version_service.known_documents(self.planning)
		for doctype, name in named:
			if doctype and name:
				frappe.has_permission(doctype, "read", doc=name, throw=True)

	def require_reason(self):
		if (self.version_no or 1) > 1 and not (self.reason or "").strip():
			frappe.throw(_("A reason is required for this version"))

	def compute(self):
		if self.is_new():
			selling.refresh_selling(self)
		else:
			selling.refresh_totals(self)  # selling is re-read only on request, never silently
		tree.recalculate(self)
		self.total_profit = flt(self.total_selling) - flt(self.total_cost)
		self.margin_pct = self.total_profit / self.total_selling * 100 if flt(self.total_selling) else 0
