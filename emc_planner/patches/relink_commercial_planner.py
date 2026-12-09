"""The commercial plan doctype is now Commercial Planner. Point old link fields at it.

Quotation.cp_plan was created by the removed commercial_planning app and still names
"Commercial Planning". Frappe cannot load that link, so move the option to the new name.
"""

import frappe


def execute():
	frappe.db.sql(
		"update `tabCustom Field` set options = 'Commercial Planner' where options = 'Commercial Planning'"
	)
	frappe.clear_cache()
