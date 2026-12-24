import frappe

from emc_planner.planner.datasheets import validate_definition
from emc_planner.planner.requests import on_page_deleted


class EMCPlannerDatasheet(frappe.model.document.Document):
	def validate(self):
		validate_definition(self)

	def before_print(self, settings=None):
		from emc_planner.planner.share import print_table

		self.print_table = print_table(self)

	def on_trash(self):
		if self.is_locked and frappe.session.user not in (self.owner, "Administrator"):
			frappe.throw("This datasheet is locked. Only its owner can delete it.")
		for line in frappe.get_all("EMC Planner List Line", filters={"datasheet": self.name}, pluck="name"):
			frappe.delete_doc("EMC Planner List Line", line, ignore_permissions=True, force=True)  # its own rows go with it
		on_page_deleted(self)  # a sent table leaves the warehouse request with it
