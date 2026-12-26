"""Saved boards: a project's structure kept as a template, and laid onto new projects.

A board is the categories, the work items (as a checklist: no dates, people or comments),
the pages with their content, the item list lines (the warehouse columns start empty), the
project's own views, the lists it shows and the sidebar order. A template made before
boards existed holds only a list of parts.
"""

import frappe
from frappe import _

from emc_planner.planner import access
from emc_planner.planner import job_access
from emc_planner.planner import parts

PAGE_FIELDS = ["name", "title", "icon", "parent_page", "page_kind", "page_category", "list_type", "list_template", "list_section", "content", "sort_order", "is_locked"]
VIEW_FIELDS = ["name", "title", "layout", "filters", "group_by", "order_by", "display", "sort_order", "part", "is_locked"]
ITEM_FIELDS = ["name", "subject", "type", "description", "priority", "ep_action_category", "parent_task", "is_group", "is_milestone", "ep_sort_order"]
LINE_FIELDS = ["item", "qty", "unit", "sourcing", "note", "extra", "sort_order"]


def check_project(project, ptype="read"):
	from emc_planner.planner.api import check_project

	check_project(project, ptype)


def needs_setup(project):
	"""Made in the desk and still empty: no parts chosen, no pages, views or work items yet.
	A project that already has planner content is used as it is (a template would duplicate it)."""
	if frappe.db.get_value("Project", project, "ep_parts"):
		return False
	return not any(frappe.db.exists(dt, {"project": project}) for dt in ("EMC Planner Page", "EMC Planner View", "Task"))


def sidebar(project):
	return frappe.parse_json(frappe.db.get_value("Project", project, "ep_sidebar") or "{}") or {}


def set_sidebar(project, value):
	frappe.db.set_value("Project", project, "ep_sidebar", frappe.as_json(value, indent=None))


# ── API ───────────────────────────────────────────────────────────────────────


def require_manager():
	"""Groups and templates are set up by managers; everyone else uses the sidebar as it is."""
	access.require_manager()


@frappe.whitelist(methods=["POST"])
def save_as_template(project: str, title=None, description=None, replace=None, tags=None, icon=None):
	"""Keep this project's board as a template new projects can start from, or as the new
	content of an existing template (replace: its name; its title stays, the description too if none is given)."""
	require_manager()
	check_project(project)
	frappe.has_permission("Project", "create", throw=True)
	from emc_planner.planner.library import clean_icon, clean_tags, remember_tags

	tags = clean_tags(frappe.parse_json(tags) if isinstance(tags, str) and tags.startswith("[") else tags) if tags is not None else None
	remember_tags(tags)
	if replace:
		doc = frappe.get_doc("EMC Planner Template", replace)
		doc.check_permission("write")
		board = take(project)
		doc.update({"parts": frappe.as_json(board["parts"], indent=None), "snapshot": frappe.as_json(board, indent=None)})
		if (description or "").strip():
			doc.description = description.strip()
		if tags is not None:
			doc.tags = tags
		if icon is not None:
			doc.icon = clean_icon(icon)
		doc.save()
		frappe.db.set_value("Project", project, "ep_template", doc.name)
		return doc.name
	title = (title or "").strip()
	if not title:
		frappe.throw(_("Give the template a title."))
	if frappe.db.exists("EMC Planner Template", title):
		frappe.throw(_("A template called {0} already exists.").format(frappe.bold(title)))
	board = take(project)
	created = frappe.get_doc(
		{
			"doctype": "EMC Planner Template",
			"template_name": title,
			"description": (description or "").strip(),
			"tags": tags,
			"icon": clean_icon(icon),
			"project_type": frappe.db.get_value("Project", project, "project_type"),
			"parts": frappe.as_json(board["parts"], indent=None),
			"snapshot": frappe.as_json(board, indent=None),
		}
	).insert()
	frappe.db.set_value("Project", project, "ep_template", created.name)
	return created.name


@frappe.whitelist(methods=["POST"])
def delete_template(template):
	"""Projects made from the template keep everything they got from it."""
	frappe.has_permission("EMC Planner Template", "delete", doc=template, throw=True)
	# Unlink first: a project's link to a deleted template would block the delete.
	frappe.db.sql("update `tabProject` set ep_template = NULL where ep_template = %s", template)
	frappe.delete_doc("EMC Planner Template", template)


@frappe.whitelist(methods=["POST"])
def setup_project(project: str, template=None, blank=0):
	"""Set up a project made in the desk (e.g. from a Sales Order): from a template, blank, or as it is."""
	check_project(project, "write")
	# locks the project: a second setup waits here, then finds the parts of the first
	if frappe.db.get_value("Project", project, "ep_parts", for_update=True) or not needs_setup(project):
		frappe.throw(_("This project is already set up."))
	if template:
		apply(project, template_board(template))
		frappe.db.set_value("Project", project, "ep_template", template)
	elif frappe.utils.cint(blank):
		apply(project, {"parts": []})
	else:
		parts.add_views(project, parts.VIEW_PARTS)  # the usual views
		parts.add_type_views(project)


@frappe.whitelist(methods=["POST"])
def set_sidebar_groups(project: str, groups, placement):
    """The project's sidebar groups (their order, labels and which are custom) and where each item sits."""
    require_manager()
    check_project(project, "write")
    groups = frappe.parse_json(groups) or []
    placement = frappe.parse_json(placement) or {}
    value = sidebar(project)
    clean = [{"key": g["key"], "label": (g.get("label") or "").strip() or g["key"], "custom": bool(g.get("custom")), "icon": g.get("icon") or None, "hidden": bool(g.get("hidden"))} for g in groups]
    set_sidebar(project, {**value, "groups": clean, "placement": {k: v for k, v in placement.items() if v}})


@frappe.whitelist(methods=["POST"])
def set_sidebar_order(project: str, names):
	check_project(project, "write")
	set_sidebar(project, {**sidebar(project), "order": [str(n) for n in frappe.parse_json(names) or []][:500]})


# ── take and apply ────────────────────────────────────────────────────────────


def template_board(template):
	doc = frappe.get_doc("EMC Planner Template", template)
	doc.check_permission("read")
	return frappe.parse_json(doc.snapshot) if doc.snapshot else {"parts": frappe.parse_json(doc.parts) or []}


def take(project):
	from emc_planner.planner.api import property_fieldnames

	props = property_fieldnames()
	limited = job_access.task_only(project)
	pages = [] if limited else frappe.get_all("EMC Planner Page", filters={"project": project}, fields=PAGE_FIELDS, order_by="sort_order asc, creation asc")
	for page in pages:
		if page.page_kind == "List":
			page["lines"] = tech_lines(page)
	items = frappe.get_all(
		"Task",
		filters={"project": project, "status": ["!=", "Cancelled"]},
		or_filters=job_access.task_or_filters(project),
		fields=[*ITEM_FIELDS, *props],
		order_by="lft asc",  # parents before their sub-items
	)
	return {
		"parts": [] if limited else parts.view_parts(project),
		"categories": frappe.get_all("EMC Action Category", filters={"project": project}, fields=["name", "title", "color", "sort_order", "department"], order_by="sort_order asc, creation asc"),
		"pages": pages,
		"views": [] if limited else frappe.get_all("EMC Planner View", filters={"project": project, "is_personal": 0}, fields=VIEW_FIELDS, order_by="sort_order asc, creation asc"),
		"items": [{k: v for k, v in item.items() if v not in (None, "")} for item in items],
		"sidebar": sidebar(project),
		"states": frappe.get_all(  # only its own: a project on shared or standard states passes none on
			"EMC Planner State", filters={"project": project}, fields=["name", "title", "state_group", "color", "is_default", "is_review"], order_by="sort_order asc, creation asc"
		),
		"types": frappe.parse_json(frappe.db.get_value("Project", project, "ep_types") or "[]") or [],
	}


def tech_lines(page):
	"""The lines as the tech team wrote them: the warehouse's columns start empty in a new project."""
	from emc_planner.emc_planner.doctype.emc_planner_list_type.emc_planner_list_type import columns

	tech = {c.key for c in columns(page.list_type) if c.filled_by == "Tech team"}
	lines = frappe.get_all("EMC Planner List Line", filters={"page": page.name}, fields=LINE_FIELDS, order_by="sort_order asc, creation asc")
	for line in lines:
		values = {k: v for k, v in (frappe.parse_json(line.extra or "{}") or {}).items() if k in tech}
		line.extra = frappe.as_json(values, indent=None) if values else None
	return lines


def apply(project, board):
	"""Lay a board onto a project. Names in the board are the source project's; new ones are mapped."""
	# what the project already has is kept and reused, never added twice
	from emc_planner.planner.work_items import copy_states, has_own_states

	view_parts = [p for p in board.get("parts") or [] if p in parts.VIEW_PARTS]
	names = {}
	if board.get("states") and not has_own_states(project):
		names.update(copy_states(project, board["states"]))
	if board.get("types") and not frappe.db.get_value("Project", project, "ep_types"):
		known = [t for t in board["types"] if frappe.db.exists("Task Type", t)]
		frappe.db.set_value("Project", project, "ep_types", frappe.as_json(known, indent=None) if known else None)

	for cat in board.get("categories") or []:
		names[cat["name"]] = frappe.db.get_value("EMC Action Category", {"project": project, "title": cat["title"]}) or frappe.get_doc(
			{"doctype": "EMC Action Category", "project": project, "title": cat["title"], "color": cat.get("color"), "sort_order": cat.get("sort_order") or 0}
		).insert().name

	if "pages" in board:
		apply_pages(project, board["pages"], names)
	else:  # a template that only lists parts
		have = parts.enabled_parts(project)
		known = parts.by_key()
		for part in board.get("parts") or []:
			if part in known and known[part]["kind"] != "view" and part not in have:
				parts.add_page_part(project, part)

	for view in board.get("views") or []:
		values = {k: view.get(k) for k in VIEW_FIELDS if k != "name"}
		for field in ("filters", "display"):  # filters name the template's states: use the project's copies
			for old, new in names.items():
				if isinstance(values.get(field), str):
					values[field] = values[field].replace(f'"{old}"', f'"{new}"')
		names[view["name"]] = frappe.db.get_value("EMC Planner View", {"project": project, "title": view["title"]}) or frappe.get_doc(
			{"doctype": "EMC Planner View", "project": project, **values}
		).insert().name

	parts.add_views(project, view_parts)  # after the board's own views: a board's copy of a part wins over its template
	if board.get("parts") or board.get("views") or "pages" in board:  # a blank project gets no template views
		parts.add_type_views(project)
	apply_items(project, board.get("items") or [], names)
	apply_datasheets(project, board.get("datasheets") or [])

	value = board.get("sidebar") or {}

	if value:

		set_sidebar(project, sidebar_for(value, names))


def apply_pages(project, pages, names):
	for page in pages:
		same = {"project": project, "page_kind": page.get("page_kind"), "list_type": page.get("list_type"), "list_section": page.get("list_section"), "title": page.get("title")}
		if existing := frappe.db.get_value("EMC Planner Page", same):
			names[page["name"]] = existing
			continue
		values = {k: page.get(k) for k in PAGE_FIELDS if k not in ("name", "parent_page")}
		doc = frappe.get_doc({"doctype": "EMC Planner Page", "project": project, **values, "list_status": "Draft"}).insert()
		names[page["name"]] = doc.name
		for line in page.get("lines") or []:
			frappe.get_doc({"doctype": "EMC Planner List Line", "page": doc.name, **{k: line.get(k) for k in LINE_FIELDS}}).insert()
	for page in pages:  # parents may come after their children in sort order
		if page.get("parent_page") in names:
			frappe.db.set_value("EMC Planner Page", names[page["name"]], "parent_page", names[page["parent_page"]])


def apply_items(project, items, names):
	from emc_planner.planner.api import property_fieldnames

	allowed = set(ITEM_FIELDS) | set(property_fieldnames())
	types = set(frappe.get_all("Task Type", pluck="name"))
	for item in items:
		values = {k: v for k, v in item.items() if k in allowed and k not in ("name", "parent_task", "ep_action_category", "type")}
		doc = frappe.get_doc(
			{
				"doctype": "Task",
				"project": project,
				**values,
				"type": item.get("type") if item.get("type") in types else None,
				"ep_action_category": names.get(item.get("ep_action_category")),
				"parent_task": names.get(item.get("parent_task")),
			}
		).insert()
		names[item["name"]] = doc.name


def apply_datasheets(project, datasheets):
	"""Each entry names a list template; the project gets a datasheet made from it, with its starter rows."""
	from emc_planner.planner.datasheets import datasheet_from_template

	for i, entry in enumerate(datasheets):
		datasheet_from_template(project, entry["template"], entry.get("sort_order", i))


def sidebar_for(value, names):
	"""A saved sidebar on the project's own names: the order and where each item sits."""
	return {
		**value,
		"order": [names.get(n, n) for n in value.get("order", [])],
		"placement": {names.get(k, k): v for k, v in (value.get("placement") or {}).items()},
	}


@frappe.whitelist(methods=["POST"])
def reset_groups(project: str):
	"""Back to the layout of the project's template, or to the core groups when it was not made from one."""
	require_manager()
	check_project(project, "write")
	template = frappe.db.get_value("Project", project, "ep_template")
	if not template or not frappe.db.exists("EMC Planner Template", template):
		set_sidebar(project, {**sidebar(project), "groups": [], "placement": {}})
		return
	board = template_board(template)
	# the template's pages and views are the project's own now, found by title
	names = {}
	for page in board.get("pages") or []:
		if found := frappe.db.get_value("EMC Planner Page", {"project": project, "title": page.get("title")}):
			names[page["name"]] = found
	for view in board.get("views") or []:
		if found := frappe.db.get_value("EMC Planner View", {"project": project, "title": view.get("title")}):
			names[view["name"]] = found
	value = board.get("sidebar") or {}
	if value:
		set_sidebar(project, sidebar_for(value, names))
