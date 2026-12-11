"""Work item templates, as in Plane: a work item and its sub-items kept as a pattern and made again in any project.

A template keeps what project templates keep of an item (boards.py): title, type, description, priority, category
(by its title, since categories belong to a project), milestone and the type's properties. No dates, people or
comments. Technical Planners save and use templates; a template is changed or deleted by its owner or a manager.
"""

import frappe
from frappe import _
from frappe.query_builder.functions import Max
from frappe.utils import cint

from emc_planner.planner import access
from emc_planner.planner.api import check_project, load_item, property_fieldnames

DOCTYPE = "EMC Planner Item Template"
KEPT = ["subject", "type", "description", "priority", "is_group", "is_milestone"]
DEFAULTS = ("type", "ep_state", "priority", "ep_action_category")  # what the view gives the items it makes
MAX_ITEMS = 300


@frappe.whitelist()
def list_item_templates():
	rows = frappe.get_all(DOCTYPE, fields=["name", "description", "items", "owner"], order_by="name asc")
	return [
		{"name": r.name, "description": r.description, "count": len(frappe.parse_json(r["items"]) or []), "owner": r.owner}
		for r in rows
	]


def take(root):
	"""The item and its sub-items, parents first, as template rows (key and parent stand for the tree)."""
	lft, rgt, project = frappe.db.get_value("Task", root, ["lft", "rgt", "project"])
	props = property_fieldnames()
	rows = frappe.get_all(
		"Task",
		filters={"project": project, "lft": [">=", lft], "rgt": ["<=", rgt], "status": ["!=", "Cancelled"]},
		fields=["name", "parent_task", "ep_action_category", *KEPT, *props],
		order_by="lft asc",
	)
	keys = {row.name for row in rows}
	titles = dict(frappe.get_all("EMC Action Category", filters={"project": project}, fields=["name", "title"], as_list=True))
	out = []
	for row in rows:
		values = {k: row[k] for k in [*KEPT, *props] if row.get(k) not in (None, "", 0)}
		values["key"] = row.name
		if row.name != root and row.parent_task in keys:
			values["parent"] = row.parent_task
		if titles.get(row.ep_action_category):
			values["category"] = titles[row.ep_action_category]
		out.append(values)
	return out


@frappe.whitelist(methods=["POST"])
def save_item_template(item, title, description=None, replace=0):
	"""Keep a work item and its sub-items as a template. replace: write over a template of the same name."""
	doc = frappe.get_doc("Task", item)
	doc.check_permission("read")
	title = (title or "").strip()
	if not title:
		frappe.throw(_("Give the template a name."))
	rows = take(item)
	if len(rows) > MAX_ITEMS:
		frappe.throw(_("A template holds at most {0} work items; this one has {1}.").format(MAX_ITEMS, len(rows)))
	values = {"description": (description or "").strip(), "items": frappe.as_json(rows, indent=None)}
	if frappe.db.exists(DOCTYPE, title):
		if not cint(replace):
			frappe.throw(_("A template called {0} already exists.").format(frappe.bold(title)), frappe.DuplicateEntryError)
		existing = frappe.get_doc(DOCTYPE, title)
		check_owner(existing)
		existing.update(values)
		existing.save(ignore_permissions=True)
		return existing.name
	frappe.has_permission(DOCTYPE, "create", throw=True)
	return frappe.get_doc({"doctype": DOCTYPE, "template_name": title, **values}).insert().name


def check_owner(doc):
	if doc.owner != frappe.session.user and not access.is_manager():
		frappe.throw(_("Only {0} or a Planner Manager can change this template.").format(frappe.utils.get_fullname(doc.owner)), frappe.PermissionError)


@frappe.whitelist(methods=["POST"])
def delete_item_template(name):
	"""Work items made from it stay as they are."""
	doc = frappe.get_doc(DOCTYPE, name)
	check_owner(doc)
	frappe.delete_doc(DOCTYPE, name, ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def apply_item_template(project, template, defaults=None):
	"""Make the template's work items in the project, in the view they are made from.

	defaults: what that view gives a new item (its type, state, priority, category). It fills what the template
	leaves empty, so a sub-item of another type keeps it. Returns the new items, the template's own item first."""
	check_project(project, "read")
	frappe.has_permission("Task", "create", throw=True)
	rows = frappe.parse_json(frappe.db.get_value(DOCTYPE, template, "items") or "null")
	if rows is None:
		frappe.throw(_("Work item template {0} not found.").format(frappe.bold(template)), frappe.DoesNotExistError)
	defaults = {k: v for k, v in (frappe.parse_json(defaults) or {}).items() if k in DEFAULTS and v}
	allowed = set(KEPT) | set(property_fieldnames())
	types = set(frappe.get_all("Task Type", pluck="name"))
	categories = dict(frappe.get_all("EMC Action Category", filters={"project": project}, fields=["title", "name"], as_list=True))
	task = frappe.qb.DocType("Task")
	last = frappe.qb.from_(task).select(Max(task.ep_sort_order)).where(task.project == project).run()
	order = cint(last[0][0] if last else 0)
	names, made = {}, []
	for row in rows:
		values = {k: v for k, v in row.items() if k in allowed}
		if values.get("type") not in types:
			values.pop("type", None)
		category = categories.get(row.get("category"))
		if category:
			values["ep_action_category"] = category
		for key, value in defaults.items():
			values.setdefault(key, value)
		order += 1
		doc = frappe.get_doc(
			{
				"doctype": "Task",
				"project": project,
				**values,
				"parent_task": names.get(row.get("parent")),
				"ep_sort_order": order,
			}
		)
		if row.get("parent") and not doc.parent_task:  # its parent was not made: keep it under the template's own item
			doc.parent_task = made[0] if made else None
		if doc.parent_task:  # a parent in ERPNext must be a group
			frappe.db.set_value("Task", doc.parent_task, "is_group", 1)
		doc.insert()
		names[row.get("key")] = doc.name
		made.append(doc.name)
	return [load_item(name) for name in made]
