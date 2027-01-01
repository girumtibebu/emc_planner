"""The schedule on paper: a table, a day by department, or a day as a Gantt chart.

Like view_charts.py, the charts are plain HTML and CSS with places in percent, so any PDF engine draws them.
"""

import frappe
from frappe import _
from frappe.utils import cint, formatdate, get_datetime, md_to_html, sanitize_html

from emc_planner.planner import activity_types, schedule
from emc_planner.planner.view_charts import DAY, _hours, shades

LAYOUTS = ("calendar", "gantt")  # as the page names them; anything else is the list
PAGE_LANES = 7  # departments side by side on one landscape page
PAGE_TRACKS = 9  # rows of bars that fit under a letterhead and the title
DAY_MINUTES = 24 * 60


def table(doc):
	"""{columns, rows} of the scheduled activities. A column nobody filled in is left out."""
	people = schedule._people(doc)
	rows = []
	for row in _scheduled(doc):
		start, end = get_datetime(row.from_datetime), get_datetime(row.to_datetime)
		team = [people.get(name, name) for name in schedule._team(row)] or ([row.contact] if row.contact else [])
		rows.append(
			{
				"activity": (row.event_activity or "").strip() or _type(row).activity_name,
				"type": _type(row).activity_name,
				"party": schedule._party_name(row),
				"team": ", ".join(team),
				"start": _moment(start),
				"end": _moment(end),
				"remark": (row.remark or "").strip(),
				"_sort": {"start": str(start), "end": str(end)},
			}
		)
	labels = {"start": _("From"), "end": _("To"), "activity": _("Activity"), "type": _("Type"), "party": _("Done by"), "team": _("Team"), "remark": _("Remark")}
	return {"columns": [{"key": key, "label": label} for key, label in labels.items() if any(row[key] for row in rows)], "rows": rows}


def planner_schedule(doc):
	"""For the print format "Planner Schedule": what it draws, in the layout that was on screen."""
	layout = doc.flags.planner_layout if doc.flags.planner_layout in LAYOUTS else "list"
	return {
		"title": doc.get("ep_schedule_title") or _("Schedule"),
		"location": doc.get("ep_location") or "",
		"note": note(doc),
		"layout": layout,
		"table": table(doc) if layout == "list" else None,
		"charts": _charts(doc, layout) if layout != "list" else [],
	}


def note(doc):
	"""The note as safe HTML. It is always Markdown."""
	return sanitize_html(md_to_html(doc.get("ep_additional_remarks") or "") or "", always_sanitize=True)


def _scheduled(doc):
	"""The activities with a from and a to, as in the message to the team."""
	return schedule._complete(schedule._time_sorted(doc.get(schedule.TIME_TABLE) or []))


def _type(row):
	values = row.activity_type and frappe.get_cached_value(activity_types.DOCTYPE, row.activity_type, ["activity_name", "color"], as_dict=True)
	return values or frappe._dict(activity_name="", color="")


def _moment(value):
	return f"{formatdate(value, 'EEE d MMM')}, {value:%H:%M}"


def _charts(doc, layout):
	"""One chart for each day with work. A day with more departments than a page holds takes more charts."""
	rows = _scheduled(doc)
	charts = []
	for day in _days(rows):
		lanes = [lane for lane in ({"name": name, "events": _events(own, day)} for name, own in _lanes(doc, rows)) if lane["events"]]
		if not lanes:
			continue
		hours = _hours(lanes)["hours"]
		for lane in lanes:
			# work at the same time is stacked: _hours gave each its share of the lane
			lane["tracks"] = max(round(100 / event["width"]) for event in lane["timed"])
		title = formatdate(day, "EEEE, d MMMM yyyy")
		charts += [{"title": title, "hours": hours, "lanes": part} for part in _by_page(lanes, layout)]
	return charts


def _days(rows):
	days = set()
	for row in rows:
		day, end = get_datetime(row.from_datetime).date(), get_datetime(row.to_datetime)
		while day <= end.date():
			days.add(day)
			day += DAY
	return sorted(days)


def _lanes(doc, rows):
	"""[(name, rows)] in the order of the columns on screen. Work with no department is "General"."""
	order = [(lane["kind"], lane["party"]) for lane in schedule._layout(doc.get("ep_schedule_layout"))["lanes"]]
	lanes = {}
	for row in rows:
		kind = row.done_by or "Internal"
		party = row.get(schedule.PARTY_FIELD[kind]) or ""
		lanes.setdefault((kind, party) if party else None, []).append(row)
	place = {key: n for n, key in enumerate(order)}
	keys = sorted(lanes, key=lambda key: place.get(key, len(order)))
	return [(schedule._party_name(lanes[key][0]) or _("General"), lanes[key]) for key in keys]


def _events(rows, day):
	"""The part of each activity that falls on this day, in minutes from midnight."""
	midnight = get_datetime(day)
	events = []
	for row in rows:
		start, end = get_datetime(row.from_datetime), get_datetime(row.to_datetime)
		first, last = (max(0, min(DAY_MINUTES, cint((at - midnight).total_seconds() // 60))) for at in (start, end))
		if last <= first:
			continue
		kind = _type(row)
		color, tint, _fill = shades(kind.color)
		events.append(
			{"title": (row.event_activity or "").strip() or kind.activity_name, "time": f"{start:%H:%M} – {end:%H:%M}", "start": first, "end": last, "color": color, "tint": tint}
		)
	return events


def _by_page(lanes, layout):
	size, limit = (lambda lane: 1, PAGE_LANES) if layout == "calendar" else (lambda lane: lane["tracks"], PAGE_TRACKS)
	parts, used = [[]], 0
	for lane in lanes:
		if parts[-1] and used + size(lane) > limit:
			parts.append([])
			used = 0
		parts[-1].append(lane)
		used += size(lane)
	return parts
