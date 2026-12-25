"""Work item templates: work items kept as a pattern and made again in any project.

Saved from a work item (it and its sub-items) or from a view (the view's setup and every work item it shows, with
their sub-items). Using a template saved from a view adds that view to the project too.

A template keeps what project templates keep of an item (boards.py): title, type, description, priority, category
(by its title, since categories belong to a project), milestone and the type's properties. No dates, people or
comments. Technical Planners save and use templates; a template is changed or deleted by its owner or a manager.
"""

import frappe
from frappe import _
from frappe.query_builder.functions import Max
from frappe.utils import cint

from emc_planner.planner import access
from emc_planner.planner.api import check_project, list_items, load_item, property_fieldnames

DOCTYPE = "EMC Planner Item Template"
KEPT = ["subject", "type", "description", "priority", "is_group", "is_milestone"]
DEFAULTS = ("type", "ep_state", "priority", "ep_action_category")  # what the view gives the items it makes
MAX_ITEMS = 300
VIEW_KEPT = ("title", "icon", "layout", "filters", "group_by", "order_by", "display")


@frappe.whitelist()
def list_item_templates():
	rows = frappe.get_all(DOCTYPE, fields=["name", "description", "tags", "icon", "items", "view", "owner"], order_by="name asc")
	out = []
	for r in rows:
		view = frappe.parse_json(r.view) if r.view else None
		out.append(
			{
				"name": r.name,
				"description": r.description,
				"icon": r.icon,
				"tags": [t.strip() for t in (r.tags or "").splitlines() if t.strip()],
				"count": len(frappe.parse_json(r["items"]) or []),
				"view": (view or {}).get("title") if view else None,
				"layout": (view or {}).get("layout") if view else None,
				"owner": r.owner,
			}
		)
	return out


def take(*roots):
	"""The items and their sub-items, parents first, as template rows (key and parent stand for the tree)."""
	if not roots:
		return []
	from emc_planner.planner.job_access import task_or_filters

	project = frappe.db.get_value("Task", roots[0], "project")
	task = frappe.qb.DocType("Task")
	spans = frappe.get_all("Task", filters={"name": ["in", roots], "project": project}, fields=["lft", "rgt"])
	within = None
	for span in spans:
		this = (task.lft >= span.lft) & (task.rgt <= span.rgt)
		within = this if within is None else within | this
	props = property_fieldnames()
	names = [r[0] for r in frappe.qb.from_(task).select(task.name).where((task.project == project) & (task.status != "Cancelled") & within).run()]
	rows = frappe.get_all(
		"Task",
		filters={"name": ["in", names or [""]]},
		or_filters=task_or_filters(project),  # a department user keeps only the sub-items that are theirs
		fields=["name", "parent_task", "ep_action_category", *KEPT, *props],
		order_by="lft asc",
	)
	keys = {row.name for row in rows}
	tops = set(roots)
	titles = dict(frappe.get_all("EMC Action Category", filters={"project": project}, fields=["name", "title"], as_list=True))
	out = []
	for row in rows:
		values = {k: row[k] for k in [*KEPT, *props] if row.get(k) not in (None, "", 0)}
		values["key"] = row.name
		if row.name not in tops and row.parent_task in keys:
			values["parent"] = row.parent_task
		if titles.get(row.ep_action_category):
			values["category"] = titles[row.ep_action_category]
		out.append(values)
	return out


@frappe.whitelist(methods=["POST"])
def save_item_template(item, title, description=None, replace=0, tags=None, icon=None):
	"""Keep a work item and its sub-items as a template. replace: write over a template of the same name."""
	doc = frappe.get_doc("Task", item)
	doc.check_permission("read")
	title = (title or "").strip()
	if not title:
		frappe.throw(_("Give the template a name."))
	return store(title, description, take(item), None, replace, tags, icon)


@frappe.whitelist(methods=["POST"])
def save_view_template(project: str, config, title, description=None, replace=0, tags=None, icon=None):
	"""Keep a view as a template: its setup (config: title, layout, filters, grouping, fields) and every work item
	it shows, with their sub-items. The items are found again here with the view's filters."""
	check_project(project)
	config = frappe.parse_json(config) or {}
	title = (title or "").strip()
	if not title:
		frappe.throw(_("Give the template a name."))
	shown = {row.name: row for row in list_items(project, frappe.as_json(config.get("filters") or []))}
	roots = [name for name, row in shown.items() if row.get("parent_task") not in shown]
	view = {k: config.get(k) for k in VIEW_KEPT if config.get(k) not in (None, "")}
	view["title"] = (config.get("title") or "").strip() or title
	return store(title, description, take(*roots), view, replace, tags, icon)


def store(title, description, rows, view, replace, tags=None, icon=None):
	from emc_planner.planner.library import clean_icon, clean_tags, remember_tags  # library imports this module
	title = (title or "").strip()
	if not title:
		frappe.throw(_("Give the template a name."))
	if len(rows) > MAX_ITEMS:
		frappe.throw(_("A template holds at most {0} work items; this one has {1}.").format(MAX_ITEMS, len(rows)))
	values = {
		"description": (description or "").strip(),
		"items": frappe.as_json(rows, indent=None),
		"view": frappe.as_json(view, indent=None) if view else None,
	}
	if tags is not None:
		values["tags"] = clean_tags(frappe.parse_json(tags) if isinstance(tags, str) and tags.startswith("[") else tags)
		remember_tags(values["tags"])
	if icon is not None:
		values["icon"] = clean_icon(icon)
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
def delete_item_template(name: str):
	"""Work items made from it stay as they are."""
	doc = frappe.get_doc(DOCTYPE, name)
	check_owner(doc)
	frappe.delete_doc(DOCTYPE, name, ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def apply_item_template(project: str, template, defaults=None):
	"""Make the template's work items in the project, and its view when it was saved from one.

	defaults: what the view on screen gives a new item (its type, state, priority, category). It fills what the
	template leaves empty, so a sub-item of another type keeps it. A template with its own view ignores them: its
	items go to that view. Returns {"items": the new items in template order, "view": the new view or None}."""
	check_project(project, "read")
	frappe.has_permission("Task", "create", throw=True)
	saved = frappe.db.get_value(DOCTYPE, template, ["items", "view"], as_dict=True)
	if not saved:
		frappe.throw(_("Work item template {0} not found.").format(frappe.bold(template)), frappe.DoesNotExistError)
	rows = frappe.parse_json(saved["items"]) or []
	view = frappe.parse_json(saved.view) if saved.view else None
	defaults = {} if view else {k: v for k, v in (frappe.parse_json(defaults) or {}).items() if k in DEFAULTS and v}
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
	return {"items": [load_item(name) for name in made], "view": add_view(project, view) if view else None}


def add_view(project, view):
	"""The template's view as a view of the project; a title already in use gets a number."""
	check_project(project, "write")
	taken = set(frappe.get_all("EMC Planner View", filters={"project": project}, pluck="title"))
	title, n = view.get("title") or "View", 2
	base = title
	while title in taken:
		title, n = f"{base} {n}", n + 1
	values = {k: view.get(k) for k in VIEW_KEPT if view.get(k) not in (None, "")}
	for field in ("filters", "display"):
		if field in values and not isinstance(values[field], str):
			values[field] = frappe.as_json(values[field], indent=None)
	return frappe.get_doc({"doctype": "EMC Planner View", "project": project, **values, "title": title}).insert().name
