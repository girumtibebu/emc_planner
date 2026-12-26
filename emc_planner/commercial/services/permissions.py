"""Version-aware editing rules layered on top of DocType permissions."""

import frappe
from frappe import _

PLANNER = "Commercial Planner"
MANAGEMENT = "Commercial Management"
PROJECTS_MANAGER = "Projects Manager"
ADMIN_ROLES = (MANAGEMENT, "System Manager")
# who works in the commercial planner. A Projects Manager only reads plans: give such users Commercial Planner too
PLAN_ROLES = (PLANNER, MANAGEMENT, "System Manager")

# Used when a version has no template (ad-hoc versions).
STAGE_EDITORS = {
	"Quotation": (PLANNER,),
	"Sales Order": (PLANNER,),
	"Project": (PLANNER,),
	"Execution": (PLANNER,),
}

EDITABLE_STATUS = "Working"


def has_any_role(roles, user=None):
	return bool(set(frappe.get_roles(user)) & set(roles))


def can_view_plans(user=None):
	return has_any_role(PLAN_ROLES, user)


def can_view_billing():
	"""What the client was billed and paid: for the commercial roles, and for whoever reads invoices anyway."""
	return can_view_plans() or bool(frappe.has_permission("Sales Invoice", "read"))


def has_plan_child_permission(doc, ptype=None, user=None):
	"""Hook for actual costs, expenses and vendor quotes: they follow their plan, its company limit included."""
	return not doc.get("planning") or bool(frappe.has_permission(PLANNER, "read", doc=doc.planning, user=user))


def plan_child_conditions(user=None, doctype=None):
	from frappe.desk.reportview import build_match_conditions

	plans = build_match_conditions("Commercial Planner", user=user)
	return f"`tab{doctype}`.planning in (select `tabCommercial Planner`.name from `tabCommercial Planner` where {plans})" if plans else ""


def editor_roles(version):
	if version.template:
		roles = frappe.get_all(
			"Commercial Template Role", {"parent": version.template, "parenttype": "Commercial Version Template"}, pluck="role"
		)
		if roles:
			return tuple(roles) + ADMIN_ROLES
	return STAGE_EDITORS.get(version.stage, (PLANNER,)) + ADMIN_ROLES


def requires_approval(version):
	return bool(version.template and frappe.db.get_value("Commercial Version Template", version.template, "requires_approval"))


def can_edit_version(version, user=None):
	if version.status != EDITABLE_STATUS:
		return False
	return has_any_role(editor_roles(version), user) and bool(
		frappe.has_permission(version.doctype, "write", doc=version, user=user)
	)


def can_freeze_version(version, user=None):
	if version.status != EDITABLE_STATUS:
		return False
	if requires_approval(version):
		return has_any_role(ADMIN_ROLES, user)
	return can_edit_version(version, user)


def can_approve_version(version, user=None):
	return version.status in (EDITABLE_STATUS, "Frozen") and has_any_role(ADMIN_ROLES, user)


def can_reopen_version(version, user=None):
	return version.status in ("Frozen", "Approved") and has_any_role(ADMIN_ROLES, user)


def can_set_role(version, role, user=None):
	"""Budget needs Management and an Approved version; Baseline/Forecast need an editor of the plan."""
	if role == "Budget":
		return version.status == "Approved" and has_any_role(ADMIN_ROLES, user)
	return has_any_role(PLAN_ROLES, user)


SALES_ONLY_FIELDS = {"important"}


def is_sales_only(changes):
	"""True when every change only marks lines important: that work belongs to sales."""
	return bool(changes) and all(
		change.get("op") == "update" and set(change.get("values") or {}) <= SALES_ONLY_FIELDS for change in changes
	)


def require(condition, message):
	if not condition:
		frappe.throw(message, frappe.PermissionError)


def require_edit(version):
	require(can_edit_version(version), _("You cannot edit {0}").format(version.name))
