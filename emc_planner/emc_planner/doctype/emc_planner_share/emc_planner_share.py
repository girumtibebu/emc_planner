import secrets

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

FIXED = ("project", "kind", "token", "all_pages", "pages", "source", "source_name", "expires_on", "owner")


class EMCPlannerShare(Document):
	"""A link to pages, a view, a datasheet or the schedule. It shows what its maker may read, so it cannot change hands or target."""

	def before_insert(self):
		self.token = secrets.token_urlsafe(24)
		self.owner = frappe.session.user

	def validate(self):
		if not self.is_new():
			if any(self.has_value_changed(field) for field in FIXED) or (self.get_doc_before_save().revoked and not cint(self.revoked)):
				frappe.throw(_("A shared link does not change. Revoke it and make a new one."))
			return
		if self.kind not in ("Public link", "PDF"):
			frappe.throw(_("Choose a public link or a PDF."))
		if self.kind == "Public link" and not self.expires_on:
			frappe.throw(_("Set how many days the public link lasts."))
		self.check_source()

	def check_source(self):
		"""Its maker must be able to read what it shows."""
		from emc_planner.planner import share

		if self.source in share.SOURCE_TYPES:
			share._source_data(self.project, self.source, self.source_name)  # refuses one of another project
		elif not share.can_share_pages(self.project, frappe.session.user):
			frappe.throw(_("You do not have access to the pages of this project."), frappe.PermissionError)
