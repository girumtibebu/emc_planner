"""Department users land on My workspace when they sign in."""

import frappe

HOME = "project-planner/my-workspace"


def execute():
	if frappe.db.exists("Role", "Planner Department") and frappe.db.get_value("Role", "Planner Department", "home_page") != HOME:
		frappe.db.set_value("Role", "Planner Department", "home_page", HOME)
