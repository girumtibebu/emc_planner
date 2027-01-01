"""Event schedule on the project: title, location, the On switch, the activities and a note in Markdown.

An activity is done by one of our departments (Internal), by a vendor, or by an external company typed as text.
Without a from and to it is not scheduled yet: it is saved, but it is not in the message.

The rows live on Project.ep_time_schedule. The item schedule (Project.ep_equipment_schedule) is off for now: the page and
the message leave it out, and a save keeps the rows a project already has.
Sending posts the schedule to the team (Discord/Telegram via n8n). The project remembers what was last sent,
so the page can show Send the first time and Update after a change.
"""

import hashlib
import json
from datetime import datetime

import frappe
from frappe.utils import cint, get_datetime, now_datetime

from emc_planner.planner import activity_types, notify

TIME_TABLE = "ep_time_schedule"
EQUIP_TABLE = "ep_equipment_schedule"
TIME_FIELDS = ("event_activity", "from_datetime", "to_datetime", "person", "location", "tag", "remark")
# who does it: the field that names them, by "Done By"
PARTY_FIELD = {"Internal": "department", "Vendor": "vendor", "External": "company_name"}
WHO_FIELDS = ("activity_type", "done_by", *PARTY_FIELD.values(), "team", "contact")
EQUIP_FIELDS = ("equipment_bundle", "quantity", "uom", "status", "vendor", "cost", "remark")


@frappe.whitelist()
def get_schedule(project: str):
	frappe.has_permission("Project", "read", project, throw=True)
	doc = frappe.get_doc("Project", project)
	return _payload(doc)


@frappe.whitelist(methods=["POST"])
def save_schedule(project: str, time=None, note=None, title=None, location=None, on=None, layout=None):
	frappe.has_permission("Project", "write", project, throw=True)
	doc = frappe.get_doc("Project", project)
	doc.set(TIME_TABLE, [])
	for row in frappe.parse_json(time) or []:
		doc.append(TIME_TABLE, _time_row(row))
	doc.ep_additional_remarks = note or ""
	doc.ep_schedule_title = title or ""
	doc.ep_location = location or ""
	doc.ep_schedule_on = cint(on)
	if layout is not None:
		doc.ep_schedule_layout = json.dumps(_layout(layout))
	doc.save()
	doc.reload()  # values as the database gives them, or an unchanged schedule can look changed
	notify.refresh(project)
	return _payload(doc)


@frappe.whitelist()
def schedule_options(project: str):
	"""Who can do an activity: the departments, vendors and employees to choose from.

	Planners often have no right to read Employee or Supplier, so this gives only the names, to people who can edit the project."""
	frappe.has_permission("Project", "write", project, throw=True)
	company = frappe.db.get_value("Project", project, "company")
	departments = frappe.get_all(
		"Department", filters={"is_group": 0, "disabled": 0}, fields=["name", "department_name", "company"], order_by="department_name asc", limit=0
	)
	departments.sort(key=lambda row: row.company != company)  # the project's own company first
	return {
		# the same department name exists in more than one company: only our own goes without the company's suffix
		"departments": [{"value": row.name, "label": row.department_name if row.company == company else row.name} for row in departments],
		"vendors": [
			{"value": row.name, "label": row.supplier_name}
			for row in frappe.get_all("Supplier", filters={"disabled": 0}, fields=["name", "supplier_name"], order_by="supplier_name asc", limit=0)
		],
		"employees": frappe.get_all(
			"Employee", filters={"status": "Active"}, fields=["name as value", "employee_name as label", "department"], order_by="employee_name asc", limit=0
		),
	}


@frappe.whitelist(methods=["POST"])
def send_schedule(project: str):
	"""Send the schedule to the team, or update what they have after a change."""
	frappe.has_permission("Project", "write", project, throw=True)
	doc = frappe.get_doc("Project", project)
	if not doc.ep_schedule_on:
		frappe.throw("Turn the schedule on before sending it")
	_check_complete(doc)
	digest = _digest(doc)
	headline = "Project Schedule Update" if doc.get("ep_schedule_sent_at") else "New Project Schedule"
	text = notify.refresh(project, headline=headline)
	notify.send(project, "schedule", text)
	frappe.db.set_value("Project", project, {"ep_schedule_sent_at": now_datetime(), "ep_schedule_sent_hash": digest})
	return get_schedule(project)


def timeline_lines(doc, remarks=False):
	"""PROJECT TIMELINE entries: activity type, then from and to, and the remark in a schedule message."""
	return [
		f"•  {_label(row)}: {get_datetime(row.from_datetime):%d %b %Y, %H:%M} to {get_datetime(row.to_datetime):%d %b %Y, %H:%M}" + _remark(row, remarks)
		for row in _complete(_time_sorted(doc.get(TIME_TABLE) or []))
	]


def _label(row):
	"""Setup, Truss and lighting rig · Lighting"""
	kind = row.get("activity_type") and frappe.get_cached_value(activity_types.DOCTYPE, row.activity_type, "activity_name")
	what = ", ".join(filter(None, [kind, (row.event_activity or "").strip()]))
	return " · ".join(filter(None, [what, _party_name(row)]))


def _party_name(row):
	kind = row.get("done_by") or "Internal"
	party = row.get(PARTY_FIELD[kind])
	if not party or kind == "External":
		return party or ""
	doctype, field = ("Department", "department_name") if kind == "Internal" else ("Supplier", "supplier_name")
	return frappe.get_cached_value(doctype, party, field) or party


def _remark(row, shown):
	return f" ({row.remark.strip()})" if shown and (row.remark or "").strip() else ""


def _payload(doc):
	digest = _digest(doc)
	sent_at = doc.get("ep_schedule_sent_at")
	# what the team will get on the next Send or Update, built the same way as the message itself
	preview = notify.build_text(doc.name, headline="Project Schedule Update" if sent_at else "New Project Schedule")
	return {
		"title": doc.get("ep_schedule_title") or "",
		"location": doc.get("ep_location") or "",
		"on": bool(doc.get("ep_schedule_on")),
		"time": [{**row.as_dict(), "team": _team(row), "party_name": _party_name(row)} for row in _time_sorted(doc.get(TIME_TABLE) or [])],
		"people": _people(doc),
		"types": activity_types.list_types(doc.name),
		"layout": _layout(doc.get("ep_schedule_layout")),
		"project_days": [str(day) for day in (doc.expected_start_date, doc.expected_end_date) if day],
		"can_write": bool(frappe.has_permission("Project", "write", doc.name)),
		"note": doc.get("ep_additional_remarks") or "",
		"sent_at": str(sent_at) if sent_at else None,
		"changed": bool(sent_at) and digest != doc.get("ep_schedule_sent_hash"),
		"preview": preview,
		"preview_html": notify.build_html(preview),
	}


def read_only(doc):
	"""What a shared schedule shows: the scheduled activities, with names only and no record or employee IDs."""
	people = _people(doc)
	rows = _complete(_time_sorted(doc.get(TIME_TABLE) or []))
	fields = ("activity_type", "event_activity", "done_by", *PARTY_FIELD.values(), "contact", "remark")
	used = {row.activity_type for row in rows}
	layout = _layout(doc.get("ep_schedule_layout"))
	return {
		"title": doc.get("ep_schedule_title") or doc.project_name or "",
		"location": doc.get("ep_location") or "",
		"note": doc.get("ep_additional_remarks") or "",
		"time": [
			{
				**{key: row.get(key) or "" for key in fields},
				"from_datetime": str(row.from_datetime),
				"to_datetime": str(row.to_datetime),
				"team": [people.get(name, name) for name in _team(row)],
				"party_name": _party_name(row),
			}
			for row in rows
		],
		"people": {},
		"types": [{key: kind[key] for key in ("id", "label", "icon", "color", "duration", "skips")} for kind in activity_types.list_types(doc.name) if kind["id"] in used],
		"layout": {**layout, "lanes": [lane for lane in layout["lanes"] if not lane.get("hidden")]},
		"project_days": [],  # only the days with work get a tab
		"can_write": False,
	}


def _digest(doc):
	"""Fingerprint of everything the team sees; a change makes the schedule 'Update' again."""
	data = {
		"title": doc.get("ep_schedule_title") or "",
		"location": doc.get("ep_location") or "",
		"note": doc.get("ep_additional_remarks") or "",
		"time": [{key: str(row.get(key) or "") for key in TIME_FIELDS} | _who(row) for row in _time_sorted(doc.get(TIME_TABLE) or [])],
		# not in the message now, but without it every schedule already sent with items would turn to Update
		"equipment": [{key: str(row.get(key) or "") for key in EQUIP_FIELDS} for row in doc.get(EQUIP_TABLE) or []],
	}
	return hashlib.sha1(json.dumps(data, sort_keys=True).encode()).hexdigest()


def _who(row):
	"""Only what is filled in, so a schedule sent before these fields existed does not look changed."""
	return {key: row.get(key) for key in WHO_FIELDS if row.get(key) and row.get(key) not in ("Internal", "[]")}


def _team(row):
	team = frappe.parse_json(row.get("team") or "[]")
	return [name for name in team if isinstance(name, str)] if isinstance(team, list) else []


def _people(doc):
	"""The names of the assigned employees, for viewers who cannot read Employee."""
	ids = {name for row in doc.get(TIME_TABLE) or [] for name in _team(row)}
	return dict(frappe.get_all("Employee", filters={"name": ["in", list(ids)]}, fields=["name", "employee_name"], as_list=True)) if ids else {}


def _layout(value):
	"""The order of the columns, and the columns and days added by hand. The rest comes from the activities."""
	value = frappe.parse_json(value or "{}")
	value = value if isinstance(value, dict) else {}
	lanes = [lane for lane in value.get("lanes") or [] if isinstance(lane, dict) and lane.get("kind") in PARTY_FIELD and lane.get("party")]
	return {
		"lanes": [{key: lane.get(key) for key in ("kind", "party", "name", "manual", "hidden") if lane.get(key)} for lane in lanes],
		"days": sorted({str(day)[:10] for day in value.get("days") or []}),
	}


def _time_row(row):
	"""Saved as typed, so a half-filled row survives autosave. Sending checks every row (see _check_complete)."""
	data = {key: row.get(key) for key in TIME_FIELDS}
	data["from_datetime"] = _datetime(data.get("from_datetime"))
	data["to_datetime"] = _datetime(data.get("to_datetime"))
	data["activity_type"] = row.get("activity_type")
	kind = data["done_by"] = row.get("done_by") if row.get("done_by") in PARTY_FIELD else "Internal"
	data[PARTY_FIELD[kind]] = row.get(PARTY_FIELD[kind])  # the other two stay empty
	if kind == "Internal":
		data["team"] = json.dumps(_team(row))
	else:
		data["contact"] = row.get("contact")
	return data


def _check_complete(doc):
	"""Before sending: a scheduled activity needs a type or a text, a from and a to, and the end is not before the start.

	An activity with no from and no to is not scheduled yet, so it is left out and does not stop the message."""
	for row in doc.get(TIME_TABLE) or []:
		if not row.from_datetime and not row.to_datetime:
			continue
		if not _label(row) or not row.from_datetime or not row.to_datetime:
			frappe.throw("Fill in the activity, from and to of every scheduled activity before sending")
		if get_datetime(row.to_datetime) < get_datetime(row.from_datetime):
			frappe.throw(f"{_label(row)}: the end is before the start")


def _datetime(value):
	"""Accepts the browser's 'YYYY-MM-DDTHH:MM' or Frappe's 'YYYY-MM-DD HH:MM:SS'."""
	return get_datetime(str(value).replace("T", " ")[:19]) if value else None


def _time_sorted(rows):
	# rows still being filled in have no start yet; they sort first
	return sorted(rows, key=lambda row: get_datetime(row.from_datetime) if row.from_datetime else datetime.min)


def _complete(rows):
	return [row for row in rows if _label(row) and row.from_datetime and row.to_datetime]
