"""Cost lines from a Commercial Cost Template. A row's cost is its override, else the item's buying price."""

import frappe
from frappe import _
from frappe.utils import flt, nowdate



def valid_rate(filters):
	"""The rate of the Item Price in force today, for the item's stock unit; None when there is none.
	A general price goes before the price of one supplier."""
	today, unit = nowdate(), frappe.db.get_value("Item", filters["item_code"], "stock_uom")
	rows = frappe.get_all("Item Price", filters, ["price_list_rate", "supplier", "uom", "valid_from", "valid_upto"], order_by="valid_from desc, creation desc")
	rows = [
		row for row in rows
		if row.uom in (None, "", unit) and str(row.valid_from or today) <= today and str(row.valid_upto or today) >= today
	]
	rows.sort(key=lambda row: bool(row.supplier))  # stable: the newest stays first in each part
	return flt(rows[0].price_list_rate) if rows else None


def buying_price(item_code):
	"""What we pay suppliers: the site's default buying price list, then ERPNext's Standard Buying."""
	for price_list in (frappe.db.get_single_value("Buying Settings", "buying_price_list"), "Standard Buying"):
		price = price_list and valid_rate({"item_code": item_code, "price_list": price_list})
		if price:
			return price


def group_cost_pct(item_code):
	"""Cost as a share of the price, from the item's group or the nearest group above it that has one; 0 when none has."""
	bounds = frappe.db.get_value("Item Group", frappe.db.get_value("Item", item_code, "item_group"), ["lft", "rgt"])
	if not bounds:
		return 0
	groups = {"lft": ["<=", bounds[0]], "rgt": [">=", bounds[1]], "ep_cost_pct": [">", 0]}
	return flt(next(iter(frappe.get_all("Item Group", groups, pluck="ep_cost_pct", order_by="lft desc", limit=1)), 0))


def item_cost(item_code):
	"""The buying price, else the item's valuation rate; 0 when neither is set."""
	return flt(buying_price(item_code) or frappe.db.get_value("Item", item_code, "valuation_rate"))


def load_for_categories(version_name, template_name):
	"""Load a cost template on every client line of a version (the rows for each line's item)."""
	from emc_planner.commercial.api import planning as planning_api

	keys = frappe.get_all("Commercial Planner Item", {"parent": version_name, "row_type": "Category"}, pluck="row_key")
	if keys:
		planning_api.apply_ops(version_name, [{"op": "load_template", "row_key": key, "template": template_name} for key in keys])


def line_values(template_name, category):
	"""One cost line per template row, scaled by the client line's qty. Unpriced rows are marked in their notes."""
	from emc_planner.commercial.services.tree import COST_ITEM, new_row_key

	template = frappe.get_doc("Commercial Cost Template", template_name)
	label = _("From {0}").format(template.name)
	lines = []
	for row in template.items:
		if row.for_item and row.for_item != category.item_code:
			continue
		unit = flt(row.unit_cost) or item_cost(row.item_code)
		notes = label if unit else _("{0} · no buying price").format(label)
		lines.append({
			"row_type": COST_ITEM, "row_key": new_row_key(), "notes": notes,
			"description": row.description or frappe.db.get_value("Item", row.item_code, "item_name"),
			"item_code": row.item_code, "qty": flt(row.qty or 1) * flt(category.qty or 1),
			"days": category.days or 1, "uom": category.uom, "unit_cost": unit, "pricing_basis": "Manual",
		})
	return lines
