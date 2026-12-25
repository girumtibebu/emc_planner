"""The planner's library: page categories, list types with their columns, list templates with their starter
lines, page templates and project templates. Edited in the app's Library screen, not in the desk.

Only Planner Managers and System Managers may change it. Changes apply to projects made afterwards;
a project keeps its own copies of what it was made from.
"""

import frappe
from frappe import _

from emc_planner.planner.item_templates import list_item_templates
from emc_planner.planner.access import MANAGERS


def _manager():
	frappe.only_for(MANAGERS)


def _data(data):
	return frappe.parse_json(data) or {}


# ── read ───────────────────────────────────────────────────────────────────────


@frappe.whitelist()
def get_library():
	_manager()
	types = frappe.get_all("EMC Planner List Type", fields=["name", "icon", "pickable", "description"], order_by="creation asc")
	for t in types:
		t.columns = frappe.get_all(
			"EMC Planner List Column",
			filters={"parent": t.name, "parenttype": "EMC Planner List Type"},
			fields=["key", "label", "field_type", "options", "filled_by"],
			order_by="idx asc",
		)
	templates = frappe.get_all("EMC Planner List Template", fields=["name", "list_type", "department", "show_for_company", "icon", "description", "tags", "content"], order_by="creation asc")
	for t in templates:
		t.lines = frappe.get_all(
			"EMC Planner List Template Line",
			filters={"parent": t.name, "parenttype": "EMC Planner List Template"},
			fields=["item", "qty", "unit", "sourcing", "note", "extra"],
			order_by="idx asc",
		)
		for line in t.lines:
			line.extra = frappe.parse_json(line.extra) if line.extra else {}
	return {
		"page_categories": frappe.get_all("EMC Planner Page Category", fields=["name", "icon", "sort_order", "description"], order_by="sort_order asc, name asc"),
		"list_types": types,
		"companies": frappe.get_all("Company", pluck="name", order_by="name asc"),
		"list_templates": templates,
		"tags": template_tags(),
		"page_templates": frappe.get_all(
			"EMC Page Template",
			fields=["name", "template_name", "kind", "category", "page_category", "tags", "icon", "is_active", "description", "content"],
			order_by="kind asc, template_name asc",
		),
		"project_templates": frappe.get_all("EMC Planner Template", fields=["name", "template_name", "project_type", "description", "tags", "icon"], order_by="template_name asc"),
		"item_templates": list_item_templates(),
		"project_types": frappe.get_all("Project Type", pluck="name", order_by="name asc"),
		"list_type_names": [t.name for t in types],
		"page_category_names": [c.name for c in frappe.get_all("EMC Planner Page Category", fields=["name"])],
	}


# ── page categories ───────────────────────────────────────────────────────────


@frappe.whitelist(methods=["POST"])
def save_page_category(data):
	_manager()
	d = _data(data)
	name = (d.get("name") or d.get("category_name") or "").strip()
	if not name:
		frappe.throw(_("Give the category a name."))
	if frappe.db.exists("EMC Planner Page Category", name):
		doc = frappe.get_doc("EMC Planner Page Category", name)
	else:
		doc = frappe.get_doc({"doctype": "EMC Planner Page Category", "category_name": name})
	doc.icon = (d.get("icon") or "").strip() or None
	doc.sort_order = int(d.get("sort_order") or 0)
	doc.description = (d.get("description") or "").strip() or None
	doc.save(ignore_permissions=True)
	return doc.name


@frappe.whitelist(methods=["POST"])
def delete_page_category(name: str):
	_manager()
	frappe.delete_doc("EMC Planner Page Category", name, ignore_permissions=True)


# ── list types (columns) ──────────────────────────────────────────────────────


@frappe.whitelist(methods=["POST"])
def save_list_type(data):
	_manager()
	d = _data(data)
	name = (d.get("name") or "").strip()
	if not name:
		frappe.throw(_("Give the list type a name."))
	if frappe.db.exists("EMC Planner List Type", name):
		doc = frappe.get_doc("EMC Planner List Type", name)
		doc.columns = []  # rebuilt from the form; column keys are kept by the form so values stay with their column
	else:
		doc = frappe.get_doc({"doctype": "EMC Planner List Type", "type_name": name})
	doc.icon = (d.get("icon") or "").strip() or None
	doc.pickable = 1 if d.get("pickable") else 0
	doc.description = (d.get("description") or "").strip() or None
	for col in d.get("columns") or []:
		if not (col.get("label") or "").strip():
			continue
		doc.append(
			"columns",
			{
				"key": col.get("key") or None,
				"label": col["label"].strip(),
				"field_type": col.get("field_type") or "Text",
				"options": (col.get("options") or "").strip() or None,
				"filled_by": col.get("filled_by") or "Tech team",
			},
		)
	doc.save(ignore_permissions=True)
	return doc.name


@frappe.whitelist(methods=["POST"])
def delete_list_type(name: str):
	_manager()
	frappe.delete_doc("EMC Planner List Type", name, ignore_permissions=True)


# ── list templates (starter lines) ────────────────────────────────────────────


@frappe.whitelist(methods=["POST"])
def save_list_template(data):
	_manager()
	d = _data(data)
	name = (d.get("name") or "").strip()
	if not name or not d.get("list_type"):
		frappe.throw(_("A list template needs a name and a list type."))
	if frappe.db.exists("EMC Planner List Template", name):
		doc = frappe.get_doc("EMC Planner List Template", name)
		if doc.list_type != d["list_type"]:
			frappe.throw(_("A template stays with its list type."))
	else:
		doc = frappe.get_doc({"doctype": "EMC Planner List Template", "template_name": name, "list_type": d["list_type"]})
	doc.department = (d.get("department") or "").strip() or None
	doc.show_for_company = (d.get("show_for_company") or "").strip() or None
	if "icon" in d:
		doc.icon = clean_icon(d.get("icon"))
	doc.description = (d.get("description") or "").strip() or None
	if "tags" in d:
		doc.tags = clean_tags(d.get("tags"))
	doc.content = d.get("content") or None
	doc.lines = []
	for line in d.get("lines") or []:
		if not (line.get("item") or "").strip():
			continue
		doc.append(
			"lines",
			{
				"item": line["item"].strip(),
				"qty": line.get("qty") or None,
				"unit": line.get("unit") or None,
				"sourcing": line.get("sourcing") or "Internal",
				"note": (line.get("note") or "").strip() or None,
				"extra": frappe.as_json(line.get("extra") or {}, indent=None),
			},
		)
	for line in doc.lines:
		if doc.show_for_company and not frappe.db.exists("Item Default", {"parent": line.item, "company": doc.show_for_company}):
			frappe.throw(_("{0} is not an item of {1}.").format(line.item, doc.show_for_company))
	doc.save(ignore_permissions=True)
	remember_tags(doc.tags)
	return doc.name


@frappe.whitelist(methods=["POST"])
def delete_list_template(name: str):
	_manager()
	frappe.delete_doc("EMC Planner List Template", name, ignore_permissions=True)


# ── page templates ────────────────────────────────────────────────────────────


def template_tags():
	"""The tags templates can use, from the planner settings."""
	raw = frappe.db.get_single_value("EMC Planner Settings", "template_tags") or ""
	return [t.strip() for t in raw.splitlines() if t.strip()]


TAG_DOCTYPES = ("EMC Page Template", "EMC Planner Item Template", "EMC Planner List Template", "EMC Planner Template")


@frappe.whitelist()
def template_tag_list():
	"""The tags to suggest when saving any template."""
	frappe.has_permission("Project", "read", throw=True)
	return template_tags()


def remember_tags(tags):
	"""Add a template's tags (one per line) to the known list."""
	known = template_tags()
	new = [t for t in (tags or "").splitlines() if t.strip() and t.strip() not in known]
	if new:
		frappe.db.set_single_value("EMC Planner Settings", "template_tags", "\n".join(known + [t.strip() for t in new]))


@frappe.whitelist(methods=["POST"])
def save_template_tags(tags):
	"""The tag list: removing a tag takes it off every template that has it."""
	_manager()
	chosen = [t.strip() for t in (frappe.parse_json(tags) if isinstance(tags, str) else tags) or [] if t and t.strip()]
	chosen = list(dict.fromkeys(chosen))
	gone = set(template_tags()) - set(chosen)
	if gone:
		for doctype in TAG_DOCTYPES:
			for row in frappe.get_all(doctype, filters={"tags": ["is", "set"]}, fields=["name", "tags"]):
				kept = [t for t in (row.tags or "").splitlines() if t.strip() and t.strip() not in gone]
				if kept != [t for t in (row.tags or "").splitlines() if t.strip()]:
					frappe.db.set_value(doctype, row.name, "tags", "\n".join(kept) or None)
	frappe.db.set_single_value("EMC Planner Settings", "template_tags", "\n".join(chosen))
	return chosen


TAG_KINDS = {"page": "EMC Page Template", "item": "EMC Planner Item Template", "list": "EMC Planner List Template", "project": "EMC Planner Template"}


@frappe.whitelist(methods=["POST"])
def set_template_props(kind, name: str, tags=None, icon=None):
	"""Set a template's tags and icon from the library: kind is page, item, list or project.
	A value left out stays; an empty icon clears it."""
	_manager()
	doctype = TAG_KINDS.get(kind)
	if not doctype:
		frappe.throw(_("Unknown kind of template: {0}").format(kind))
	if not isinstance(name, str) or not name or not frappe.db.exists(doctype, name):
		frappe.throw(_("Template {0} not found.").format(name))
	if tags is not None:
		value = clean_tags(frappe.parse_json(tags) if isinstance(tags, str) and tags.startswith("[") else tags)
		frappe.db.set_value(doctype, name, "tags", value)
		remember_tags(value)
	if icon is not None:
		frappe.db.set_value(doctype, name, "icon", clean_icon(icon))
	tags, icon = frappe.db.get_value(doctype, name, ["tags", "icon"])
	return {"tags": (tags or "").splitlines(), "icon": icon}


def clean_icon(value):
	"""A card's icon: a Lucide name (with "#colour") or an emoji, kept short."""
	return (value.strip()[:140] or None) if isinstance(value, str) else None


def clean_tags(value):
	"""Tags one per line: a list or a string both work."""
	items = value if isinstance(value, list) else str(value or "").splitlines()
	return "\n".join(dict.fromkeys(str(t).strip() for t in items if str(t).strip())) or None


@frappe.whitelist(methods=["POST"])
def save_page_template(data):
	_manager()
	d = _data(data)
	name = (d.get("name") or "").strip()
	if not name:
		frappe.throw(_("Give the page template a name."))
	if frappe.db.exists("EMC Page Template", name):
		doc = frappe.get_doc("EMC Page Template", name)
	else:
		doc = frappe.get_doc({"doctype": "EMC Page Template", "template_name": name})
	doc.kind = d.get("kind") or "brief"
	doc.category = d.get("category") or None
	doc.page_category = d.get("page_category") or None
	if "tags" in d:
		doc.tags = clean_tags(d.get("tags"))
	if "icon" in d:
		doc.icon = clean_icon(d.get("icon"))
	doc.is_active = 1 if d.get("is_active", 1) else 0
	doc.description = (d.get("description") or "").strip() or None
	doc.content = d.get("content") or ""
	doc.save(ignore_permissions=True)
	remember_tags(doc.tags)
	return doc.name


@frappe.whitelist(methods=["POST"])
def delete_page_template(name: str):
	_manager()
	if frappe.db.get_value("EMC Page Template", name, "seeded"):
		frappe.throw(_("The core templates stay. Make a copy of one instead."))
	frappe.delete_doc("EMC Page Template", name, ignore_permissions=True)


# ── project templates ─────────────────────────────────────────────────────────


@frappe.whitelist(methods=["POST"])
def delete_project_template(name: str):
	_manager()
	frappe.delete_doc("EMC Planner Template", name, ignore_permissions=True)
