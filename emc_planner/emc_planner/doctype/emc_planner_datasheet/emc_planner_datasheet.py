import frappe
from frappe import _

from emc_planner.emc_planner.doctype.emc_planner_view.emc_planner_view import can_lock, check_lock
from emc_planner.planner.datasheets import validate_definition
from emc_planner.planner.requests import on_page_deleted


class EMCPlannerDatasheet(frappe.model.document.Document):
	def validate(self):
		validate_definition(self)
		check_lock(self)

	def before_print(self, settings=None):
		from emc_planner.planner.share import print_table

		self.print_table = print_table(self)

	def on_trash(self):
		if self.get("is_locked") and not can_lock(self):
			frappe.throw(_("This datasheet is locked. Only its owner can delete it."))
		for line in frappe.get_all("EMC Planner List Line", filters={"datasheet": self.name}, pluck="name"):
			frappe.delete_doc("EMC Planner List Line", line, ignore_permissions=True, force=True)  # its own rows go with it
		on_page_deleted(self)  # a sent table leaves the warehouse request with it
