"""A view as a table of text, for print and public links. The Table layout keeps the columns, order and widths
arranged in the planner; the other layouts become a table of the fields they show.

The rules mirror frontend/src/project: TableLayout.vue (columns), cardFields.js (fields), grouping.js (groups)
and WorkItems.vue (hidden items).
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, format_datetime, format_time, formatdate, get_datetime, getdate

from emc_planner.planner.api import list_items, properties
from emc_planner.planner.work_items import project_states

STATE_GROUPS = ["Backlog", "Unstarted", "Started", "Completed", "Cancelled"]
PRIORITIES = ["Urgent", "High", "Medium", "Low"]
GROUP_LABELS = {
	"day": "Day",
	"state": "State",
	"state_group": "State group",
	"priority": "Priority",
	"assignee": "Assignee",
	"type": "Type",
	"group": "Category",
	"created_by": "Created by",
}
DEFAULT_FIELDS = {
	"List": ["id", "type", "state", "priority", "assignees", "due_date", "labels", "group"],
	# on screen the dates are the chart itself: a table has to write them out
	"Gantt": ["id", "state", "time", "assignees"],
	"Calendar": ["id", "state", "time", "assignees"],
}
OTHER_FIELDS = ["id", "type", "priority", "assignees", "due_date", "labels", "group"]


def view_table(project, view):
	"""{group_by, columns: [{key, label}], rows}. A row holds every field as text, its group's label in `_group`
	and the raw dates in `_sort`. An item with two assignees is in both groups, as on screen."""
	shown = load_view(project, view)
	if shown.group_by == "day" and view.layout == "Table":
		# the heading already has the date
		for item in shown.items_:
			item.printed["start"], item.printed["end"] = _day_times(item.exp_start_date, item.exp_end_date)
	rows = [{**item.printed, "_group": label} for _key, label, found in shown.groups for item in found]
	label = shown.grouping.label if shown.grouping else _(GROUP_LABELS.get(shown.group_by, ""))
	columns = _columns(view, shown.display, shown.one_type, shown.props, shown.group_by)
	return {"group_by": label, "columns": columns, "rows": rows}


def load_view(project, view):
	"""What the view shows now: its items with their fields as text, and its groups [(key, label, items)]."""
	display = {"show_completed": True, "show_sub": True, **(frappe.parse_json(view.display) or {})}
	items = _visible(list_items(project, view.filters, view.order_by), view, display, project)
	one_type = _single_type(view)
	props = [p for p in properties() if items and p.fieldname in items[0]]
	_describe(items, project, props)

	group_by = view.group_by or "state"
	grouping = next((p for p in props if p.fieldname == group_by and p.task_type == one_type), None)
	if group_by != "none" and group_by not in GROUP_LABELS and not grouping:
		group_by = "type"
	groups = _groups(items, group_by, grouping, project)
	return frappe._dict(display=display, items_=items, props=props, one_type=one_type, group_by=group_by, grouping=grouping, groups=groups)


def _single_type(view):
	for attribute, operator, value in frappe.parse_json(view.filters) or []:
		if attribute == "type" and operator in ("=", "in"):
			names = value if isinstance(value, list) else [value]
			return names[0] if len(names) == 1 else None


def _visible(items, view, display, project):
	states = {s["name"]: s for s in project_states(project)}
	fallback = next(iter(states.values()), {"name": "", "title": "", "state_group": ""})
	shown = []
	for item in items:
		item.state = states.get(item.ep_state) or states.get(f"status:{item.status}") or fallback
		if not display["show_completed"] and item.state["state_group"] in ("Completed", "Cancelled"):
			continue
		if not display["show_sub"] and item.parent_task:
			continue
		shown.append(item)
	if (view.order_by or "manual").startswith("manual"):
		shown.sort(key=lambda i: (cint(i.ep_sort_order), cint(i.ep_sequence)))
	return _tree_order(shown)


def _tree_order(items):
	"""Each sub-item right after its parent. A sub-item whose parent is not shown stays where it is."""
	names = {i.name for i in items}
	children = {}
	for item in items:
		if item.parent_task in names:
			children.setdefault(item.parent_task, []).append(item)
	out, seen = [], set()
	# the second pass lists items in a parent loop, which have no root
	for stack in ([i for i in reversed(items) if i.parent_task not in names], list(reversed(items))):
		while stack:
			item = stack.pop()
			if item.name in seen:
				continue
			seen.add(item.name)
			out.append(item)
			stack.extend(reversed(children.get(item.name, [])))
	return out


def _describe(items, project, props):
	"""Every field of each item as text, in item.printed."""
	key = frappe.db.get_value("Project", project, "ep_key")
	users = {u for i in items for u in [*i.assignees, i.owner]}
	users |= {i[p.fieldname] for i in items for p in props if p.property_type == "Member" and i.get(p.fieldname)}
	names = dict(frappe.get_all("User", filters={"name": ["in", list(users)]}, fields=["name", "full_name"], as_list=True)) if users else {}
	categories = {i.ep_action_category for i in items if i.ep_action_category}
	titles = (
		dict(frappe.get_all("EMC Action Category", filters={"name": ["in", list(categories)]}, fields=["name", "title"], as_list=True))
		if categories
		else {}
	)
	for item in items:
		item.people = {u: names.get(u) or u for u in [*item.assignees, item.owner]}
		values = {p.fieldname: _property_text(p, item.get(p.fieldname), names) for p in props if p.task_type == item.type}
		item.printed = {
			"id": f"{key}-{item.ep_sequence}" if key and item.ep_sequence else item.name,
			"subject": item.subject or "",
			"type": item.type or "",
			"state": item.state["title"],
			"priority": item.priority or "",
			"category": titles.get(item.ep_action_category, ""),
			"assignees": ", ".join(item.people[u] for u in item.assignees),
			"labels": ", ".join(item.labels),
			"estimate": f"{flt(item.expected_time):g}" if item.expected_time else "",
			"sub_items": str(sum(1 for i in items if i.parent_task == item.name) or "") if item.is_group else "",
			"time": _time_text(item.exp_start_date, item.exp_end_date),
			"start": _date_text(item.exp_start_date),
			"end": _date_text(item.exp_end_date),
			**values,
			"_sort": {k: str(v or "") for k, v in (("time", item.exp_start_date), ("start", item.exp_start_date), ("end", item.exp_end_date))},
		}


def _property_text(prop, value, names):
	if not value:
		return ""
	if prop.property_type == "Checkbox":
		return _("Yes")
	if prop.property_type == "Member":
		return names.get(value) or value
	if prop.property_type == "Date":
		return formatdate(value)
	if prop.property_type == "Number":
		return f"{flt(value):g}"
	return ", ".join(part.strip() for part in str(value).replace("\n", ",").split(",") if part.strip()) if prop.property_type == "Tags" else str(value)


def _has_time(value):
	# midnight is how the planner stores a day without a time
	return bool(value) and get_datetime(value).strftime("%H:%M") != "00:00"


def _date_text(value):
	if not value:
		return ""
	return format_datetime(value, f"{frappe.utils.get_user_date_format().replace('mm', 'MM')} HH:mm") if _has_time(value) else formatdate(value)


def _time_text(start, end):
	return " – ".join(part for part in _day_times(start, end) if part)


def _day_times(start, end):
	"""("18:00", "18:20"), with the end's date when it is on another day."""
	first = format_time(get_datetime(start), "HH:mm") if _has_time(start) else ""
	if not end or (start and getdate(end) == getdate(start) and not _has_time(end)):
		return first, ""
	last = format_time(get_datetime(end), "HH:mm") if start and getdate(end) == getdate(start) else _date_text(end)
	return first, last


def _groups(items, by, prop, project):
	"""[(key, label, items)] in the planner's order, without the empty groups."""
	order, label = [], lambda key: key
	if prop:
		order = [*(prop.options or "").split("\n"), ""]
		keys = lambda i: [i.get(prop.fieldname) or ""]
		label = lambda key: key or _("No {0}").format(prop.label.lower())
	elif by == "day":
		keys = lambda i: [str(getdate(i.exp_start_date)) if i.exp_start_date else ""]
		label = lambda key: formatdate(key, "EEEE, d MMMM yyyy") if key else _("No date")
	elif by == "state":
		titles = {s["name"]: s["title"] for s in project_states(project)}
		order, label = list(titles), lambda key: titles.get(key, key)
		keys = lambda i: [i.state["name"]]
	elif by == "state_group":
		order, keys = STATE_GROUPS, lambda i: [i.state["state_group"]]
	elif by == "priority":
		order, keys = [*PRIORITIES, ""], lambda i: [i.priority or ""]
		label = lambda key: key or _("No priority")
	elif by == "assignee":
		people = {u: name for i in items for u, name in i.people.items()}
		keys = lambda i: i.assignees or [""]
		label = lambda key: people[key] if key else _("Unassigned")
	elif by == "created_by":
		people = {u: name for i in items for u, name in i.people.items()}
		keys, label = lambda i: [i.owner], people.get
	elif by == "type":
		order = [*sorted({i.type for i in items if i.type}), ""]
		keys = lambda i: [i.type or ""]
		label = lambda key: key or _("No type")
	elif by == "group":
		rows = frappe.get_all("EMC Action Category", filters={"project": project}, fields=["name", "title"], order_by="sort_order asc, creation asc")
		titles = {r.name: r.title for r in rows}
		order, label = [*titles, ""], lambda key: titles.get(key) or _("No category")
		keys = lambda i: [i.ep_action_category or ""]
	else:
		keys, label = lambda i: [""], lambda key: ""
	if by == "day":
		order = [*sorted({keys(i)[0] for i in items} - {""}), ""]
	found = {key: [] for key in order}
	for item in items:
		for key in keys(item):
			found.setdefault(key, []).append(item)
	return [(key, label(key), members) for key, members in found.items() if members]


def _columns(view, display, one_type, props, group_by):
	layout = view.layout or "List"
	chosen = (display.get("layout_fields") or {}).get(layout) or display.get("card_fields")
	fields = set(chosen or [*DEFAULT_FIELDS.get(layout, OTHER_FIELDS), "properties"])
	# only a view of one type shows that type's own properties
	own = [(p.fieldname, p.label) for p in props if one_type and p.task_type == one_type and "properties" in fields]
	if layout == "Table":
		return _table_columns(display, fields, own, {p.fieldname for p in props if p.property_type == "Number"})
	dates = [("start", "Start", {"time", "start_date"}), ("end", "End", {"time", "due_date"})]
	if group_by == "day":
		dates = [("time", "Time", {"time", "start_date", "due_date"})]
	columns = [
		*(dates if group_by == "day" else []),
		("id", "ID", {"id"}),
		("subject", "Task", None),
		("type", "Type", {"type"} if not one_type else set()),
		("state", "State", {"state"}),
		*(dates if group_by != "day" else []),
		("assignees", "Assignees", {"assignees"}),
		("priority", "Priority", {"priority"}),
		("category", "Category", {"group"}),
		("labels", "Labels", {"labels"}),
		("estimate", "Estimate", {"estimate"}),
		("sub_items", "Sub-items", {"sub_items"}),
	]
	# the field it is grouped by is in the heading
	heading = {"assignee": "assignees", "group": "category"}.get(group_by, group_by)
	shown = [(key, _(label)) for key, label, needs in columns if needs is None or (needs & fields and key != heading)]
	return [{"key": key, "label": label} for key, label in [*shown, *own] if key != group_by or key == "subject"]


def _table_columns(display, fields, own, numbers):
	"""TableLayout.vue's columns: (key here, key there, label, default width)."""
	columns = [
		("id", "id", "ID", 72, {"id"}),
		("subject", "subject", "Title", 300, None),
		("state", "state", "State", 140, {"state"}),
		("start", "exp_start_date", "Start", 140, {"time", "start_date"}),
		("end", "exp_end_date", "End", 140, {"time", "due_date"}),
		("assignees", "assignees", "People", 110, {"assignees"}),
		("priority", "priority", "Priority", 120, {"priority"}),
	]
	columns = [(key, there, _(label), width) for key, there, label, width, needs in columns if needs is None or needs & fields]
	columns += [(key, key, label, 100 if key in numbers else 160) for key, label in own]
	order, widths = display.get("col_order") or [], display.get("col_widths") or {}
	# the sort is stable: columns the view does not name keep their place after the ones it does
	columns.sort(key=lambda c: order.index(c[1]) if c[1] in order else len(order))
	return [{"key": key, "label": label, "width": flt(widths.get(there)) or width} for key, there, label, width in columns]
