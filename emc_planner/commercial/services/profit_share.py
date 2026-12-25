"""Division profit share on one confirmed client sale (sourcing decision, section 10b).

The division shares only the margin that is above the margin floor. Below the floor it gets nothing.
"""


def profit_share(sale, cost, floor_pct, share_pct):
	"""Division's share of the sale's margin above the floor, never below zero."""
	if not sale:
		return 0.0
	above_floor = (sale - cost) - sale * floor_pct / 100
	return max(above_floor, 0) * share_pct / 100


def lock_rates(plan_name):
	"""Copy the rates in force onto the plan when its sale is confirmed; a later change in Settings leaves them alone."""
	import frappe

	if not plan_name or frappe.db.get_value("Commercial Planner", plan_name, "profit_share_locked"):
		return
	conf = frappe.get_single("Commercial Planner Settings")
	frappe.db.set_value(
		"Commercial Planner",
		plan_name,
		{"profit_share_floor_pct": conf.margin_floor_pct, "profit_share_pct": conf.division_share_pct, "profit_share_locked": 1},
		update_modified=False,
	)


def division_shares(version_name):
	"""{row_key: share} for the division cost lines of a version, from the plan's locked rates (empty until the sale
	is confirmed). A client line's sale is split across its cost lines in proportion to their cost."""
	import frappe
	from frappe.utils import flt

	from emc_planner.commercial.services import sourcing

	plan = frappe.db.get_value("Commercial Planner Version", version_name, "planning")
	rates = frappe.db.get_value("Commercial Planner", plan, ["profit_share_locked", "profit_share_floor_pct", "profit_share_pct"], as_dict=True)
	if not rates or not rates.profit_share_locked:
		return {}
	rows = frappe.get_all(
		"Commercial Planner Item",
		{"parent": version_name, "parenttype": "Commercial Planner Version"},
		["row_key", "parent_key", "row_type", "selling_amount", "cost_amount", "supplier", "estimate_pct"],
	)
	divisions = sourcing.divisions(sourcing.settings())
	sale_of = {row.row_key: flt(row.selling_amount) for row in rows}
	lines_of = {}
	for row in rows:
		if row.row_type == "Cost Item":
			lines_of.setdefault(row.parent_key, []).append(row)
	shares = {}
	for parent, lines in lines_of.items():
		total = sum(flt(line.cost_amount) for line in lines)
		for line in lines:
			if line.supplier not in divisions or flt(line.estimate_pct):  # no share of a margin that is only assumed
				continue
			cost = flt(line.cost_amount)
			sale = sale_of.get(parent, 0) * cost / total if total else 0
			shares[line.row_key] = round(profit_share(sale, cost, rates.profit_share_floor_pct, rates.profit_share_pct), 2)
	return shares
