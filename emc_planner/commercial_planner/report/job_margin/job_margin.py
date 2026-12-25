"""Planned and actual margin of each won job, side by side. The figures are those of the plan's own summary."""

import frappe
from frappe import _
from frappe.utils import flt

from emc_planner.commercial.services import closing, finance, revisions


def execute(filters=None):
	rows = jobs(frappe._dict(filters or {}))
	return columns(), rows, None, None, summary(rows)


def jobs(filters):
	# shortcut: a few queries for each job, move to one grouped query when a run lists more than some hundred jobs
	conditions = {"sales_order": ["is", "set"], "status": ["!=", "Cancelled"]}
	if filters.company:
		conditions["company"] = filters.company
	rows = []
	for name in frappe.get_list("Commercial Planner", conditions, pluck="name", order_by="creation desc", limit=0):
		plan = frappe.get_doc("Commercial Planner", name)
		order = frappe.db.get_value("Sales Order", plan.sales_order, ["transaction_date", "conversion_rate", "docstatus"], as_dict=True)
		if not order or order.docstatus == 2 or not in_dates(order.transaction_date, filters):
			continue
		project = frappe.db.get_value("Project", plan.project, ["project_name", "ep_closing_status", "status"], as_dict=True) if plan.project else None
		stage = (project and (project.ep_closing_status or project.status)) or plan.status
		if filters.closed_only and stage != closing.CLOSED:
			continue
		agreed = revisions.agreed_totals(name)
		if agreed:
			rows.append(job_row(plan, order, project, stage, agreed))
	return rows


def in_dates(date, filters):
	return (not filters.from_date or date >= frappe.utils.getdate(filters.from_date)) and (not filters.to_date or date <= frappe.utils.getdate(filters.to_date))


def job_row(plan, order, project, stage, agreed):
	rate = flt(order.conversion_rate) or 1  # invoices and costs are in the company's currency, so the plan's figures follow
	price, planned_cost = agreed["price"] * rate, agreed["cost"] * rate
	invoiced, actual_cost = finance.billing(plan)["billed"], flt(plan.actual_cost)
	planned, actual = margin(price, planned_cost), margin(invoiced, actual_cost)
	return {
		"plan": plan.name,
		"job": (project and project.project_name) or plan.title,
		"customer": plan.customer,
		"order_date": order.transaction_date,
		"stage": stage,
		"price": price,
		"planned_cost": planned_cost,
		"planned_margin": planned,
		"invoiced": invoiced,
		"actual_cost": actual_cost,
		"actual_profit": invoiced - actual_cost,
		"actual_margin": actual,
		"difference": actual - planned if None not in (actual, planned) else None,
		"currency": frappe.get_cached_value("Company", plan.company, "default_currency"),
	}


def margin(income, cost):
	return (flt(income) - flt(cost)) / flt(income) * 100 if flt(income) else None


def columns():
	money = {"fieldtype": "Currency", "options": "currency", "width": 130}
	percent = {"fieldtype": "Percent", "width": 110}
	return [
		{"fieldname": "plan", "label": _("Plan"), "fieldtype": "Link", "options": "Commercial Planner", "width": 130},
		{"fieldname": "job", "label": _("Job"), "fieldtype": "Data", "width": 260},
		{"fieldname": "customer", "label": _("Customer"), "fieldtype": "Link", "options": "Customer", "width": 160},
		{"fieldname": "order_date", "label": _("Ordered"), "fieldtype": "Date", "width": 105},
		{"fieldname": "stage", "label": _("Stage"), "fieldtype": "Data", "width": 110},
		{"fieldname": "price", "label": _("Agreed price"), **money},
		{"fieldname": "planned_cost", "label": _("Planned cost"), **money},
		{"fieldname": "planned_margin", "label": _("Planned margin"), **percent},
		{"fieldname": "invoiced", "label": _("Invoiced"), **money},
		{"fieldname": "actual_cost", "label": _("Actual cost"), **money},
		{"fieldname": "actual_profit", "label": _("Actual profit"), **money},
		{"fieldname": "actual_margin", "label": _("Actual margin"), **percent},
		{"fieldname": "difference", "label": _("Difference (points)"), "fieldtype": "Float", "precision": 1, "width": 130},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Link", "options": "Currency", "hidden": 1},
	]


def summary(rows):
	"""The margin of all listed jobs together: large jobs count for more, as they do in the money."""
	if not rows or len({row["currency"] for row in rows}) > 1:
		return None
	total = {key: sum(flt(row[key]) for row in rows) for key in ("price", "planned_cost", "invoiced", "actual_cost")}
	planned, actual = margin(total["price"], total["planned_cost"]), margin(total["invoiced"], total["actual_cost"])
	return [
		{"label": _("Jobs"), "value": len(rows), "datatype": "Int"},
		{"label": _("Planned margin"), "value": flt(planned), "datatype": "Percent"},
		{"label": _("Actual margin"), "value": flt(actual), "datatype": "Percent", "indicator": "Red" if flt(actual) < flt(planned) else "Green"},
	]
