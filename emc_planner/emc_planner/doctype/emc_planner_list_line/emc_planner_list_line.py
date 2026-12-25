import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from emc_planner.planner.parts import list_company
from emc_planner.emc_planner.doctype.emc_planner_view.emc_planner_view import can_lock
from emc_planner.emc_planner.doctype.emc_planner_list_type.emc_planner_list_type import clean_values, columns

TECH_FIELDS = ("item", "qty", "unit", "sourcing", "note")


class EMCPlannerListLine(Document):
	"""One line of a project's item list (e.g. a department's tech BOM): what the tech team asks the warehouse for."""

	def validate(self):
		self.check_lock()
		if self.datasheet:
			project, list_type = frappe.db.get_value("EMC Planner Datasheet", self.datasheet, ["project", "list_type"]) or (None, None)
			self.page = None
		else:
			project, kind, list_type = frappe.db.get_value("EMC Planner Page", self.page, ["project", "page_kind", "list_type"]) or (None, None, None)
			if kind != "List":
				frappe.throw(_("List lines belong on a list page or a datasheet."))
		self.project = project
		company = list_company(page=self.page, datasheet=self.datasheet)
		if company and self.item and (self.is_new() or self.has_value_changed("item")):
			if not frappe.db.exists("Item Default", {"parent": self.item, "company": company}):
				frappe.throw(_("{0} is not an item of {1}. Pick it from the list.").format(self.item, company))
		cols = columns(list_type)
		values = clean_values(cols, self.extra)
		self.extra = frappe.as_json(values, indent=None) if values else None
		if self.is_new() or any(self.has_value_changed(f) for f in TECH_FIELDS) or self.tech_values_changed(cols, values):
			self.tech_modified = now_datetime()

	def check_lock(self):
		"""A locked page or datasheet keeps its rows too: the ones it has, and any moved into it."""
		for row in filter(None, (self, self.get_doc_before_save())):
			doctype, name = ("EMC Planner Datasheet", row.datasheet) if row.datasheet else ("EMC Planner Page", row.page)
			owner = frappe.db.get_value(doctype, name, ["is_locked", "owner"], as_dict=True)
			if owner and owner.is_locked and not can_lock(owner):
				frappe.throw(_("{0} is locked. Only its owner can change its rows.").format(frappe.db.get_value(doctype, name, "title")))

	def tech_values_changed(self, cols, values):
		before = frappe.parse_json((self.get_doc_before_save() or {}).get("extra") or "{}") or {}
		return any(before.get(c.key) != values.get(c.key) for c in cols if c.filled_by == "Tech team")

	def on_trash(self):
		self.check_lock()
		# the warehouse cannot see a deleted line, so the page remembers that lines went away
		if self.datasheet:
			frappe.db.set_value("EMC Planner Datasheet", self.datasheet, "lines_removed_at", now_datetime(), update_modified=False)
		elif self.page:
			frappe.db.set_value("EMC Planner Page", self.page, "lines_removed_at", now_datetime(), update_modified=False)


def has_permission(doc, ptype=None, user=None):
	"""A row follows its page or datasheet, not the project it names itself."""
	from emc_planner.planner import job_access

	for row in job_access.stored_and_new(doc, ["page", "datasheet"]):
		doctype, name = ("EMC Planner Datasheet", row.datasheet) if row.datasheet else ("EMC Planner Page", row.page)
		if not job_access.can_open_job(name and frappe.db.get_value(doctype, name, "project"), ptype, user):
			return False
	return True
