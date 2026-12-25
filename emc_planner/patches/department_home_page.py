"""Department users land on My Workspace (EMC Utils) when they sign in."""

import frappe

HOME = "app/my-workspace"


def execute():
	if not frappe.db.exists("Workspace", "My Workspace"):
		return  # the page comes with EMC Utils, which a site need not have
	if frappe.db.exists("Custom Workspace", "Home"):
		frappe.delete_doc("Custom Workspace", "Home", force=True, ignore_permissions=True)
	if frappe.db.exists("Role", "Planner Department") and frappe.db.get_value("Role", "Planner Department", "home_page") != HOME:
		frappe.db.set_value("Role", "Planner Department", "home_page", HOME)
