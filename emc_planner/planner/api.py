"""Whitelisted API for the planner SPA. Every call checks the user's permission on the Project or Task."""

import json

import frappe
from frappe import _
from frappe.desk.form.assign_to import add as add_assignment
from frappe.desk.form.assign_to import remove as remove_assignment
from frappe.query_builder.functions import Max
from frappe.utils import cint

from emc_planner.planner import access
from emc_planner.planner import boards, department_tasks, job_access, parts
from emc_planner.planner.filters import sort_rows, to_list_filters, to_order_by, validate_order_by
from emc_planner.planner.work_items import ensure_key, get_states, project_states, has_own_states

ITEM_FIELDS = [
	"name",
	"subject",
	"status",
	"ep_state",
	"ep_sequence",
	"priority",
	"type",
	"ep_action_category",
	"department",
	"parent_task",
	"is_group",
	"is_milestone",
	"exp_start_date",
	"exp_end_date",
	"progress",
	"expected_time",
	"color",
	"_assign",
	"_user_tags",
	"ep_sort_order",
	"owner",
	"creation",
	"modified",
]
# fields the SPA may set on a work item (properties are added per type)
EDITABLE = {
	"subject",
	"ep_state",
	"status",
	"priority",
	"type",
	"ep_action_category",
	"department",
	"parent_task",
	"is_group",
	"is_milestone",
	"exp_start_date",
	"exp_end_date",
	"progress",
	"expected_time",
	"description",
	"ep_sort_order",
}
MAX_ITEMS = 2000


def check_project(project, ptype="read"):
	if not project or not isinstance(project, str) or not frappe.db.exists("Project", project):
		frappe.throw(_("Project {0} not found").format(project), frappe.DoesNotExistError)
	frappe.has_permission("Project", ptype, project, throw=True)


def properties():
	return frappe.get_all(
		"EMC Planner Property",
		fields=["name", "label", "task_type", "property_type", "options", "is_required", "fieldname", "sort_order"],
		order_by="sort_order asc, creation asc",
	)


def property_fieldnames():
	meta = frappe.get_meta("Task")
	return [p.fieldname for p in properties() if meta.has_field(p.fieldname)]


@frappe.whitelist()
def get_project(project: str):
	"""Everything the planner needs to draw one project."""
	check_project(project)
	can_write = bool(frappe.has_permission("Project", "write", project))
	if can_write:
		ensure_key(project)
	doc = frappe.get_doc("Project", project)
	return {
		"project": {
			"name": doc.name,
			"project_name": doc.project_name,
			"status": doc.status,
			"project_type": doc.project_type,
			"key": doc.ep_key,
			"template": doc.get("ep_template"),
			"template_title": frappe.db.get_value("EMC Planner Template", doc.get("ep_template"), "template_name") if doc.get("ep_template") else None,
			"customer": doc.customer,
			"sales_order": doc.sales_order,
			"cost_center": doc.cost_center,
			"company": doc.company,
			"expected_start_date": doc.expected_start_date,
			"expected_end_date": doc.expected_end_date,
			"percent_complete": doc.percent_complete,
			"priority": doc.priority,
			"location": doc.get("ep_location"),
		},
		"states": project_states(project),
		"own_states": bool(has_own_states(project)),
		"types": project_types(doc),
		"type_choice": frappe.parse_json(doc.get("ep_types") or "[]") or [],
		"properties": properties(),
		"groups": frappe.get_all(
			"EMC Action Category",
			filters={"project": project},
			fields=["name", "title", "icon", "color", "description", "sort_order", "department"],
			order_by="sort_order asc, creation asc",
		),
		"departments": frappe.get_all("Department", filters={"is_group": 0, "disabled": 0}, pluck="name", order_by="name asc"),
		"members": frappe.get_all(
			"User",
			filters={"enabled": 1, "user_type": "System User", "name": ["not in", ["Administrator", "Guest"]]},
			fields=["name", "full_name", "user_image"],
			order_by="full_name asc",
			limit=500,
		),
		"views": get_views(project, doc.project_type),
		# the work item types that have pages of their own (Show Its Own Page on the type)
		"task_types": frappe.get_all("Task Type", filters={"ep_page": 1}, fields=["name", "ep_icon", "ep_color", "description"], order_by="name asc"),
		"pages": [] if job_access.task_only(project) else frappe.get_all(
			"EMC Planner Page",
			filters={"project": project},
			fields=["name", "title", "icon", "parent_page", "page_kind", "page_category", "list_type", "list_section", "list_status", "sort_order", "is_locked", "owner", "modified"],
			order_by="sort_order asc, creation asc",
		),
		"parts": parts.enabled_parts(project),
		"part_options": parts.all_parts(parts.project_company(project)),
		"sidebar": frappe.parse_json(doc.get("ep_sidebar") or "{}") or {},
		# made in the desk (e.g. from a Sales Order) and never opened in the planner
		"needs_setup": boards.needs_setup(project),
		"can": {
			"write": can_write,
			"manage": access.is_manager(),
		},
		"user": frappe.session.user,
	}


def project_types(doc):
	"""The work item types this project offers: those it chose (all when none), and any its items already have."""
	fields = ["name", "ep_icon", "ep_color", "description"]
	chosen = frappe.parse_json(doc.get("ep_types") or "[]") or []
	if not chosen:
		return frappe.get_all("Task Type", fields=fields, order_by="name asc")
	used = frappe.get_all("Task", filters={"project": doc.name, "type": ["is", "set"]}, pluck="type", distinct=True)
	return frappe.get_all("Task Type", filters={"name": ["in", list({*chosen, *used})]}, fields=fields, order_by="name asc")


@frappe.whitelist(methods=["POST"])
def set_project_types(project: str, types=None):
	"""Which shared work item types this project offers. None or empty: all of them."""
	check_project(project, "write")
	chosen = [t for t in (frappe.parse_json(types) or []) if frappe.db.exists("Task Type", t)]
	frappe.db.set_value("Project", project, "ep_types", frappe.as_json(chosen, indent=None) if chosen else None)
	return chosen


def get_views(project, project_type=None):
	"""The project's own views (copied from templates or saved here). Templates themselves don't show."""
	return frappe.get_list(
		"EMC Planner View",
		filters={"project": project},
		fields=["name", "title", "icon", "project", "project_type", "layout", "filters", "group_by", "order_by", "display", "is_personal", "owner", "sort_order", "part", "is_work_list", "is_locked"],
		order_by="sort_order asc, creation asc",
	)


def states_by_group(project):
	groups = {}
	for state in project_states(project):
		groups.setdefault(state["state_group"], []).append(state["name"])
	return groups


@frappe.whitelist()
def list_items(project: str, filters=None, order_by=None):
	"""Work items of one project, filtered by a view."""
	check_project(project)
	filters = frappe.parse_json(filters) or []
	validate_order_by(order_by)
	extra = property_fieldnames()
	rows = frappe.get_list(
		"Task",
		filters=to_list_filters(project, filters, states_by_group(project)),
		fields=ITEM_FIELDS + extra,
		order_by=to_order_by(order_by),
		limit_page_length=MAX_ITEMS,
	)
	return describe(sort_rows(rows, order_by))


def describe(rows):
	names = [row.name for row in rows]
	depends = {}
	if names:
		for dep in frappe.get_all(
			"Task Depends On", filters={"parent": ["in", names], "parenttype": "Task"}, fields=["parent", "task"]
		):
			depends.setdefault(dep.parent, []).append(dep.task)
	parent_end, children_end = date_limits(rows)
	for row in rows:
		row["assignees"] = json.loads(row.pop("_assign") or "[]")
		row["labels"] = [tag for tag in (row.pop("_user_tags") or "").split(",") if tag]
		row["depends_on"] = depends.get(row.name, [])
		# ERPNext refuses a sub-item ending after its parent, and a parent ending before its sub-items
		row["parent_end"] = parent_end.get(row.parent_task)
		row["children_end"] = children_end.get(row.name)
	return rows


def date_limits(rows):
	"""End dates of the rows' parents, and the latest end date among each row's sub-items (two queries)."""
	names = [row.name for row in rows]
	parents = list({row.parent_task for row in rows if row.parent_task})
	parent_end = {}
	if parents:
		parent_end = dict(frappe.get_all("Task", filters={"name": ["in", parents]}, fields=["name", "exp_end_date"], as_list=True))
	children_end = {}
	if names:
		Task = frappe.qb.DocType("Task")
		children_end = dict(
			frappe.qb.from_(Task)
			.select(Task.parent_task, Max(Task.exp_end_date))
			.where(Task.parent_task.isin(names) & (Task.status != "Cancelled") & Task.exp_end_date.isnotnull())
			.groupby(Task.parent_task)
			.run()
		)
	return parent_end, children_end


def load_item(name):
	extra = property_fieldnames()
	row = frappe.db.get_value("Task", name, ITEM_FIELDS + extra, as_dict=True)
	return describe([row])[0]


def apply_changes(doc, data):
	# projects without planner states use ERPNext statuses, sent as "status:Open"
	if (data.get("ep_state") or "").startswith("status:"):
		data = {**data, "status": data["ep_state"].split(":", 1)[1], "ep_state": None}
	allowed = EDITABLE | set(property_fieldnames())
	for field, value in data.items():
		if field in allowed:
			doc.set(field, value)
		elif field not in ("assignees", "labels", "depends_on"):
			frappe.throw(_("Field {0} cannot be set from the planner").format(frappe.bold(field)))
	if "depends_on" in data:
		doc.set("depends_on", [{"task": task} for task in data["depends_on"] or []])
	if doc.parent_task:
		make_group(doc.parent_task)


def make_group(task):
	"""ERPNext only accepts a parent that is a group task."""
	if not frappe.db.get_value("Task", task, "is_group"):
		parent = frappe.get_doc("Task", task)
		parent.check_permission("write")
		parent.is_group = 1
		parent.save()


def sync_assignees(doc, users):
	current = set(json.loads(doc.get("_assign") or "[]"))
	wanted = set(users or [])
	for user in wanted - current:
		add_assignment({"assign_to": [user], "doctype": "Task", "name": doc.name})
	for user in current - wanted:
		remove_assignment("Task", doc.name, user)


def sync_labels(doc, labels):
	from frappe.desk.doctype.tag.tag import add_tag, remove_tag

	current = {tag for tag in (doc.get("_user_tags") or "").split(",") if tag}
	wanted = {label.strip() for label in labels or [] if label.strip()}
	for tag in wanted - current:
		add_tag(tag, "Task", doc.name)
	for tag in current - wanted:
		remove_tag(tag, "Task", doc.name)


@frappe.whitelist(methods=["POST"])
def create_item(project: str, data):
	check_project(project, "read")
	frappe.has_permission("Task", "create", throw=True)
	data = frappe.parse_json(data) or {}
	if not (data.get("subject") or "").strip():
		frappe.throw(_("Give the work item a title"))
	doc = frappe.new_doc("Task")
	doc.project = project
	apply_changes(doc, data)
	if not data.get("type"):
		doc.type = frappe.db.get_value("Task Type", {"ep_is_default": 1})
	if "ep_sort_order" not in data:  # a new item goes to the end of a hand-ordered list
		task = frappe.qb.DocType("Task")
		last = frappe.qb.from_(task).select(Max(task.ep_sort_order)).where(task.project == project).run()
		doc.ep_sort_order = cint(last[0][0] if last else 0) + 1
	doc.insert()
	if data.get("assignees"):
		sync_assignees(doc, data["assignees"])
	if data.get("labels"):
		sync_labels(doc, data["labels"])
	return load_item(doc.name)


@frappe.whitelist(methods=["POST"])
def update_item(name: str, data):
	doc = frappe.get_doc("Task", name)
	doc.check_permission("write")
	data = frappe.parse_json(data) or {}
	fields ={k: v for k, v in data.items() if k not in ("assignees", "labels")}
	if fields:
		apply_changes(doc, fields)
		doc.save()
	if "assignees" in data:
		doc.reload()
		# a department user on one team's tasks assigns only as its head, and only the team's members
		(department_tasks.set_assignees if job_access.task_only(doc.project) else sync_assignees)(doc, data["assignees"])
	if "labels" in data:
		sync_labels(doc.reload() or doc, data["labels"])
	return load_item(name)


@frappe.whitelist(methods=["POST"])
def bulk_update(names, data):
	names = frappe.parse_json(names) or []
	if len(names) > 200:
		frappe.throw(_("Update at most 200 work items at once"))
	done = {name: update_item(name, data) for name in sorted(names)}  # in one fixed order, so two edits wait instead of deadlock
	return [done[name] for name in names]


@frappe.whitelist(methods=["POST"])
def reorder(names):
	"""Manual order inside a list group or Kanban column."""
	places = {name: index for index, name in enumerate(frappe.parse_json(names) or [])}
	for name, index in sorted(places.items()):  # in one fixed order, so two reorders wait instead of deadlock
		frappe.has_permission("Task", "write", name, throw=True)
		frappe.db.set_value("Task", name, "ep_sort_order", index, update_modified=False)


@frappe.whitelist(methods=["POST"])
def delete_item(name: str):
	frappe.delete_doc("Task", name)


@frappe.whitelist()
def get_item(name: str):
	"""One work item with description, sub-items, attachments and activity."""
	doc = frappe.get_doc("Task", name)
	doc.check_permission("read")
	item = load_item(name)
	item["description"] = doc.description
	item["project"] = doc.project
	item["owner_name"] = frappe.utils.get_fullname(doc.owner)
	item["modified_by"] = doc.modified_by
	item["modified_by_name"] = frappe.utils.get_fullname(doc.modified_by)
	sub = frappe.get_list("Task", filters={"parent_task": name}, fields=ITEM_FIELDS, order_by="ep_sort_order asc, ep_sequence asc")  # as in the list
	return {
		"item": item,
		"sub_items": describe(sub),
		"attachments": frappe.get_all(
			"File",
			filters={"attached_to_doctype": "Task", "attached_to_name": name},
			fields=["name", "file_name", "file_url", "file_size", "creation"],
			order_by="creation asc",
		),
		"activity": activity(name),
		"can": {"write": bool(doc.has_permission("write")), "assign": department_tasks.assignable(doc) if job_access.task_only(doc.project) else None},
	}


TRACKED = {
	"subject": "title",
	"status": "status",
	"ep_state": "state",
	"priority": "priority",
	"type": "type",
	"exp_start_date": "start date",
	"exp_end_date": "due date",
	"parent_task": "parent",
	"ep_action_category": "group",
	"progress": "progress",
	"is_milestone": "milestone",
}


def activity(name):
	"""Comments and field changes, oldest first."""
	events = []
	for comment in frappe.get_all(
		"Comment",
		filters={"reference_doctype": "Task", "reference_name": name, "comment_type": ["in", ["Comment", "Assigned", "Assignment Completed", "Attachment"]]},
		fields=["name", "comment_type", "content", "owner", "comment_email", "creation"],
		order_by="creation asc",
		limit=200,
	):
		events.append(
			{
				"kind": "comment" if comment.comment_type == "Comment" else "event",
				"name": comment.name,
				"type": comment.comment_type,
				"content": comment.content,
				"user": comment.comment_email or comment.owner,
				"at": comment.creation,
			}
		)
	for version in frappe.get_all(
		"Version",
		filters={"ref_doctype": "Task", "docname": name},
		fields=["name", "data", "owner", "creation"],
		order_by="creation asc",
		limit=200,
	):
		data = frappe.parse_json(version.data) or {}
		changes = [
			{"field": TRACKED[row[0]], "from": row[1], "to": row[2]}
			for row in data.get("changed", [])
			if row[0] in TRACKED
		]
		# the state already says what the derived ERPNext status says
		if any(c["field"] == "state" for c in changes):
			changes = [c for c in changes if c["field"] != "status"]
		if changes:
			events.append({"kind": "change", "name": version.name, "changes": changes, "user": version.owner, "at": version.creation})
	events.sort(key=lambda event: str(event["at"]))
	return events


@frappe.whitelist(methods=["POST"])
def add_comment(name: str, content):
	doc = frappe.get_doc("Task", name)
	doc.check_permission("read")
	if not (content or "").strip():
		frappe.throw(_("Write a comment first"))
	comment = doc.add_comment("Comment", content)
	return {"name": comment.name}


@frappe.whitelist(methods=["POST"])
def delete_category(name: str):
	"""Delete a category of a project; its work items stay, without a category."""
	project = frappe.db.get_value("EMC Action Category", name, "project")
	check_project(project, "write")
	frappe.db.set_value("Task", {"ep_action_category": name, "project": project}, "ep_action_category", None)
	frappe.delete_doc("EMC Action Category", name)


@frappe.whitelist(methods=["POST"])
def save_view(data):
	"""Insert or update a saved view; the view's own validation checks filters and permissions."""
	data = frappe.parse_json(data) or {}
	for field in ("filters", "display"):
		if field in data and not isinstance(data[field], str):
			data[field] = json.dumps(data[field])
	allowed = {"title", "icon", "project", "project_type", "layout", "filters", "group_by", "order_by", "display", "is_personal", "sort_order", "part", "is_locked"}
	values = {k: v for k, v in data.items() if k in allowed}
	if data.get("name"):
		doc = frappe.get_doc("EMC Planner View", data["name"])
		doc.update(values)
		doc.save()
	else:
		doc = frappe.get_doc({"doctype": "EMC Planner View", **values})
		doc.insert()
	return doc.as_dict()


@frappe.whitelist(methods=["POST"])
def create_item_list(project: str, item_type=None):
	"""A work item list of a project: a view of one work item template (Crew call, Master timeline…), or a blank one of the default kind."""
	check_project(project, "write")
	if item_type:
		if not frappe.db.get_value("Task Type", item_type, "ep_page"):
			frappe.throw(_("{0} is not a work item template.").format(frappe.bold(item_type)))
	else:
		item_type = frappe.db.get_value("Task Type", {"ep_is_default": 1}) or frappe.throw(_("No default work item kind is set. In the Desk, open Task Type and mark one kind as the default, then try again."))
	view = frappe.get_doc(
		{
			"doctype": "EMC Planner View",
			"project": project,
			"title": item_type,
			"layout": "List",
			"filters": json.dumps([["type", "in", [item_type]]]),
			"group_by": "state",
			"order_by": "manual asc",
			"display": json.dumps({"card_fields": ["time", "assignees"], "show_completed": True, "show_sub": True}),
			"sort_order": cint(frappe.db.count("EMC Planner View", {"project": project})),
			"is_work_list": 1,
		}
	).insert()
	return {"view": view.name}


@frappe.whitelist(methods=["POST"])
def create_page(project: str, title=None, parent_page=None, template=None, page_kind="Notes"):
	check_project(project, "write")
	content, kind, category, icon = "", page_kind, None, None
	if template:
		tpl = frappe.get_doc("EMC Page Template", template)
		content = to_html(tpl.content)
		kind = "Debrief" if tpl.kind == "debrief" else "Brief"
		title = title or tpl.template_name
		category = tpl.page_category
		icon = tpl.icon  # the page starts with its template's icon
	doc = frappe.get_doc(
		{
			"doctype": "EMC Planner Page",
			"project": project,
			"title": (title or "").strip() or _("Untitled"),
			"parent_page": parent_page,
			"page_kind": kind,
			"template": template,
			"page_category": category,
			"icon": icon,
			"content": content,
			"sort_order": cint(frappe.db.count("EMC Planner Page", {"project": project})),
		}
	)
	doc.insert()
	return doc.as_dict()


def to_html(text):
	"""Old templates and briefs are Markdown; pages store HTML."""
	if not text or text.lstrip().startswith("<"):
		return text or ""
	from frappe.utils import md_to_html

	return md_to_html(text)


@frappe.whitelist()
def page_templates():
	frappe.has_permission("Project", "read", throw=True)
	return frappe.get_all(
		"EMC Page Template",
		filters={"is_active": 1},
		fields=["name", "template_name", "kind", "category", "page_category", "tags", "icon", "seeded", "description"],
		order_by="kind asc, template_name asc",
	)


# ── Home dashboard ─────────────────────────────────────────────────────────────

HOME_ITEM_FIELDS = [
	"name",
	"subject",
	"project",
	"status",
	"ep_state",
	"ep_sequence",
	"priority",
	"type",
	"exp_start_date",
	"exp_end_date",
	"is_milestone",
	"_assign",
	"_user_tags",
	"modified",
]


PROJECT_PAGE_SIZE = 6  # project cards per page on the home page: two rows of three
PROJECT_CARD_FIELDS = [
	"name",
	"project_name",
	"ep_key",
	"project_type",
	"status",
	"expected_start_date",
	"expected_end_date",
	"percent_complete",
	"customer",
	"modified",
	"creation",
	"owner",
]
PROJECT_SORTS = {"modified": "modified desc", "created": "creation desc", "start": "expected_start_date asc", "name": "project_name asc"}
OPEN_PROJECTS = ["Open", "On hold"]


@frappe.whitelist()
def get_home():
	"""The signed-in user's dashboard: their open work, counts and recent activity. Projects load a page at a time (list_projects)."""
	user = frappe.session.user
	mine = frappe.get_list(
		"Task",
		filters=[["_assign", "like", f'%"{user}"%'], ["status", "not in", ["Completed", "Cancelled", "Template"]], ["project", "is", "set"]],
		fields=HOME_ITEM_FIELDS,
		order_by="exp_end_date asc",
		limit_page_length=300,
	)
	mine = describe(mine)
	item_projects = frappe.get_all(
		"Project",
		filters={"name": ["in", list({i.project for i in mine}) or ["-"]]},
		fields=["name", "project_name", "ep_key", "project_type"],
	)
	states = {}
	for source in [project_states(p.name) for p in item_projects] + [get_states(None)]:
		for state in source:
			states[state["name"]] = {"title": state["title"], "state_group": state["state_group"], "color": state["color"]}

	week_ago = frappe.utils.add_days(frappe.utils.today(), -7)
	return {
		"user": user,
		"full_name": frappe.utils.get_fullname(user),
		"items": mine,
		"project_names": {p.name: p.project_name for p in item_projects},
		"keys": {p.name: p.ep_key for p in item_projects},
		"states": states,
		"completed_this_week": frappe.db.count(
			"Task", {"completed_by": user, "status": "Completed", "completed_on": [">=", week_ago]}
		),
		"activity": home_activity(user, [i.name for i in mine]),
		"can_create_project": bool(frappe.has_permission("Project", "create")),
	}


@frappe.whitelist()
def list_projects(tab="all", search=None, owner=None, sort="mine", page=1, page_size=PROJECT_PAGE_SIZE):
	"""One page of the open projects on the home page.

	tab "mine" shows only the user's projects; "all" lists theirs first, then the rest.
	Counts are computed for the rows on this page only.
	"""
	if not frappe.has_permission("Project", "read"):
		return {"rows": [], "total": 0, "has_more": False, "owners": [], "has_mine": False}
	user = frappe.session.user
	page, page_size = max(cint(page), 1), min(max(cint(page_size), 1), 50)
	mine_set = my_project_names(user)
	mine_list = list(mine_set) or ["-"]
	base = {"status": ["in", OPEN_PROJECTS]}
	if owner:
		base["owner"] = owner
	or_filters = None
	if search and str(search).strip():
		q = f"%{str(search).strip()}%"
		or_filters = [["Project", "project_name", "like", q], ["Project", "ep_key", "like", q], ["Project", "customer", "like", q]]
	in_mine, not_mine = {"name": ["in", mine_list]}, {"name": ["not in", mine_list]}

	def fetch(extra, offset, length, order):
		return frappe.get_list(
			"Project",
			filters={**base, **extra},
			or_filters=or_filters,
			fields=PROJECT_CARD_FIELDS,
			order_by=order,
			limit_start=offset,
			limit_page_length=length,
		)

	def count(extra):
		return len(frappe.get_list("Project", filters={**base, **extra}, or_filters=or_filters, pluck="name"))

	start = (page - 1) * page_size
	if sort == "mine":
		mine_total = count(in_mine)
		total = mine_total + (0 if tab == "mine" else count(not_mine))
		rows = fetch(in_mine, start, page_size, "modified desc") if start < mine_total else []
		if tab != "mine" and len(rows) < page_size:
			rows += fetch(not_mine, max(start - mine_total, 0), page_size - len(rows), "modified desc")
	else:
		extra = in_mine if tab == "mine" else {}
		total = count(extra)
		rows = fetch(extra, start, page_size, PROJECT_SORTS.get(sort, "modified desc"))

	counts = project_counts([r.name for r in rows], user)
	owners = {u.name: u.full_name for u in frappe.get_all("User", filters={"name": ["in", list({r.owner for r in rows}) or ["-"]]}, fields=["name", "full_name"])}
	result = {
		"rows": [project_card(r, counts, owners, mine_set) for r in rows],
		"total": total,
		"has_more": start + len(rows) < total,
	}
	if page == 1:
		owner_names = frappe.get_list("Project", filters={"status": ["in", OPEN_PROJECTS]}, pluck="owner", distinct=True)
		names = {u.name: u.full_name for u in frappe.get_all("User", filters={"name": ["in", owner_names or ["-"]]}, fields=["name", "full_name"])}
		result["owners"] = sorted(({"value": o, "label": names.get(o) or o} for o in owner_names), key=lambda o: o["label"])
		result["has_mine"] = bool(frappe.get_list("Project", filters={**base, **in_mine}, pluck="name", limit=1))
	return result


def my_project_names(user):
	"""Open projects the user is a member of, or has open work in."""
	member_of = frappe.get_all("Project User", filters={"user": user}, pluck="parent")
	with_work = frappe.get_all(
		"Task",
		filters=[["_assign", "like", f'%"{user}"%'], ["status", "not in", ["Completed", "Cancelled", "Template"]], ["project", "is", "set"]],
		pluck="project",
	)
	return set(member_of) | set(with_work)


def project_counts(names, user):
	counts = {}
	if names:
		for row in frappe.db.sql(
			"""
			select project,
				count(*) total,
				sum(status in ('Completed', 'Cancelled')) closed,
				sum(status not in ('Completed', 'Cancelled') and exp_end_date < curdate()) overdue,
				sum(status not in ('Completed', 'Cancelled') and _assign like %(me)s) mine
			from `tabTask` where project in %(names)s group by project
			""",
			{"names": names, "me": f'%"{user}"%'},
			as_dict=True,
		):
			counts[row.project] = row
	return counts


def project_card(r, counts, owners, mine_set):
	c = counts.get(r.name) or {}
	total = int(c.get("total") or 0)
	closed = int(c.get("closed") or 0)
	return {
		"name": r.name,
		"project_name": r.project_name,
		"key": r.ep_key,
		"project_type": r.project_type,
		"status": r.status,
		"start": r.expected_start_date,
		"end": r.expected_end_date,
		"customer": r.customer,
		"total": total,
		"done": closed,
		"progress": round(closed * 100 / total) if total else round(r.percent_complete or 0),
		"overdue": int(c.get("overdue") or 0),
		"mine": int(c.get("mine") or 0),
		"is_mine": r.name in mine_set,
		"modified": r.modified,
		"created": r.creation,
		"owner": r.owner,
		"owner_name": owners.get(r.owner) or r.owner,
	}


def home_activity(user, my_tasks):
	"""Recent comments and changes by others on the user's work items."""
	if not my_tasks:
		return []
	since = frappe.utils.add_days(frappe.utils.now_datetime(), -14)
	events = []
	for c in frappe.get_all(
		"Comment",
		filters={"reference_doctype": "Task", "reference_name": ["in", my_tasks], "comment_type": "Comment", "creation": [">=", since], "owner": ["!=", user]},
		fields=["reference_name", "content", "owner", "creation"],
		order_by="creation desc",
		limit=15,
	):
		events.append({"kind": "comment", "task": c.reference_name, "user": c.owner, "content": c.content, "at": c.creation})
	for v in frappe.get_all(
		"Version",
		filters={"ref_doctype": "Task", "docname": ["in", my_tasks], "creation": [">=", since], "owner": ["!=", user]},
		fields=["docname", "data", "owner", "creation"],
		order_by="creation desc",
		limit=15,
	):
		changed = [row[0] for row in (frappe.parse_json(v.data) or {}).get("changed", []) if row[0] in TRACKED]
		if changed:
			events.append({"kind": "change", "task": v.docname, "user": v.owner, "fields": [TRACKED[f] for f in changed if f != "status"] or ["status"], "at": v.creation})
	subjects = dict(frappe.get_all("Task", filters={"name": ["in", list({e["task"] for e in events}) or ["-"]]}, fields=["name", "subject"], as_list=True))
	projects = dict(frappe.get_all("Task", filters={"name": ["in", list({e["task"] for e in events}) or ["-"]]}, fields=["name", "project"], as_list=True))
	for e in events:
		e["subject"] = subjects.get(e["task"])
		e["project"] = projects.get(e["task"])
	events.sort(key=lambda e: str(e["at"]), reverse=True)
	return events[:20]


@frappe.whitelist(methods=["POST"])
def complete_item(name: str):
	"""Mark a work item done: the first Completed state of its project's type, or status Completed."""
	doc = frappe.get_doc("Task", name)
	doc.check_permission("write")
	states = project_states(doc.project)
	done = next((s for s in states if s["state_group"] == "Completed"), None)
	if done and not done["name"].startswith("status:"):
		doc.ep_state = done["name"]
	else:
		doc.status = "Completed"
	doc.save()
	return load_item(name)
