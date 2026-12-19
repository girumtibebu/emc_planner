import frappe

SETTINGS = "Commercial Planner Settings"


def execute():
	"""Starting values for the profit share fields. Only fills a field that is still empty."""
	for field, value in (("margin_floor_pct", 25), ("division_share_pct", 50)):
		if not frappe.db.get_single_value(SETTINGS, field):
			frappe.db.set_single_value(SETTINGS, field, value)
