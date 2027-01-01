"""Activity types of the schedule (EMC Event Activity): setup, dry run, meal and so on.

A type gives an activity its icon, color and usual length, and says which fields it does not need: a meal has
no department. Dragging a type onto the schedule starts a new activity from it.

Types with no project are the app's own: every project has them, and a Planner Manager keeps them in the settings.
Types with a project are custom: only that project has them, and its planners add and delete them in the schedule.
"""

import frappe
from frappe import _
from frappe.utils import cint

from emc_planner.emc_planner.doctype.emc_event_activity.emc_event_activity import type_name
from emc_planner.planner import access

DOCTYPE = "EMC Event Activity"
GRAY = "#6B7280"
# what a type can leave out, by the name the page uses
SKIPS = {"party": "skip_department", "team": "skip_team", "remark": "skip_remark"}
STARTERS = (
	("Setup", "lucide-hammer", "#F59E0B", 240, ()),
	("Dry run", "lucide-rotate-ccw", "#8B5CF6", 90, ()),
	("Meal", "lucide-utensils", "#10B981", 90, ("party", "team")),
	("Performance", "lucide-music", "#EC4899", 45, ()),
	("Take down", "lucide-package", "#6B7280", 180, ()),
)


def ensure_starters():
	"""The types the app comes with, once: a type with a color shows a site already has them. Later changes by a manager stay."""
	if frappe.db.exists(DOCTYPE, {"color": ["is", "set"]}):
		return
	for name, icon, color, duration, skips in STARTERS:
		doc = frappe.get_doc(DOCTYPE, name) if frappe.db.exists(DOCTYPE, name) else frappe.new_doc(DOCTYPE, activity_name=name)
		doc.update({"icon": icon, "color": color, "duration": duration, **_skip_fields(skips)})
		doc.save(ignore_permissions=True)


@frappe.whitelist()
def list_types(project: str | None = None):
	"""The app's types, then the project's own."""
	scope = [["project", "is", "not set"]]
	if project:
		frappe.has_permission("Project", "read", project, throw=True)
		scope.append(["project", "=", project])
	rows = frappe.get_all(
		DOCTYPE, or_filters=scope, fields=["name", "activity_name", "project", "icon", "color", "duration", "owner", *SKIPS.values()], order_by="creation asc", limit=0
	)
	rows.sort(key=lambda row: bool(row.project))
	manager = access.is_manager()
	return [
		{
			"id": row.name,
			"label": row.activity_name,
			"icon": row.icon or "lucide-calendar",
			"color": row.color or GRAY,
			"duration": row.duration or 60,
			"skips": [key for key, field in SKIPS.items() if row[field]],
			"custom": bool(row.project),
			"can_delete": manager or bool(row.project and row.owner == frappe.session.user),
		}
		for row in rows
	]


@frappe.whitelist(methods=["POST"])
def save_activity_type(
	label: str, icon: str, color: str, duration: int, skips: str | list | None = None, project: str | None = None, name: str | None = None
):
	"""Add a type to the project, or to all projects without one; or change the type `name`. Returns the list of types."""
	label = label.strip()
	if not label:
		frappe.throw(_("Give the type a name."))
	if name:
		new_name = type_name(label, frappe.db.get_value(DOCTYPE, name, "project"))
		if new_name != name:
			frappe.rename_doc(DOCTYPE, name, new_name)  # also changes the rows that use it
		doc = frappe.get_doc(DOCTYPE, new_name)
	else:
		doc = frappe.new_doc(DOCTYPE, project=project)
	doc.update({"activity_name": label, "icon": icon, "color": color, "duration": cint(duration), **_skip_fields(frappe.parse_json(skips) or [])})
	doc.save()
	return list_types(project)


@frappe.whitelist(methods=["POST"])
def delete_activity_type(name: str, project: str | None = None):
	"""Frappe refuses this while a project still uses the type."""
	frappe.delete_doc(DOCTYPE, name)
	return list_types(project)


def _skip_fields(skips):
	return {field: cint(key in skips) for key, field in SKIPS.items()}
