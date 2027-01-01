"""A view's calendar and Gantt chart, laid out for paper. The print formats draw them with plain HTML and CSS, so
any PDF engine works: positions are percentages and points, without scripts, SVG or CSS grid.

The rules mirror frontend/src/project/layouts: CalendarLayout.vue and GanttLayout.vue.
"""

import re
from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import cint, flt, formatdate, get_datetime, getdate, nowdate

from emc_planner.planner.view_table import load_view

DAY = timedelta(days=1)
GREY = "#8B95A1"
PRIORITY_COLOR = {"Urgent": "#EF4444", "High": "#F59E0B", "Medium": "#6B7280", "Low": "#9CA3AF"}
# Gantt: how many days one landscape page holds at each zoom, as wide as they are on screen
PAGE_DAYS = {"day": 14, "week": 28, "month": 56, "quarter": 126}
# rows that fit under a tall letterhead and the title
PAGE_ROWS = 17
# a letter's width in the timeline, in percent: enough to tell whether a title fits its bar
LETTER = 0.85
# the shortest event, in minutes, that still has room for its title
SHORTEST = 30


# ── both ─────────────────────────────────────────────────────────────────────
def _paint(items, by):
	"""item.color and item.tint: the "Colour by" choice. A tint is mixed here, since not every engine draws transparency."""
	by = by or "type"
	types = dict(frappe.get_all("Task Type", fields=["name", "ep_color"], as_list=True)) if by == "type" else {}
	categories = dict(frappe.get_all("EMC Action Category", fields=["name", "color"], as_list=True)) if by == "group" else {}
	pick = {
		"state": lambda i: i.state.get("color"),
		"group": lambda i: categories.get(i.ep_action_category),
		"type": lambda i: types.get(i.type),
		"priority": lambda i: PRIORITY_COLOR.get(i.priority),
	}.get(by, lambda i: None)
	for item in items:
		item.color, item.tint, item.fill = shades(pick(item))


def shades(color):
	"""(color, light tint, fuller tint). Colours are typed in by users and end up in a style attribute."""
	color = color if re.fullmatch(r"#[0-9a-fA-F]{6}", color or "") else GREY
	rgb = [int(color[n : n + 2], 16) for n in (1, 3, 5)]
	return color, *("#" + "".join(f"{round(255 - (255 - c) * share):02x}" for c in rgb) for share in (0.18, 0.42))


def _span(item):
	"""(start, end) as datetimes, from the one date it has when only one is set. None without dates."""
	start, end = item.exp_start_date or item.exp_end_date, item.exp_end_date or item.exp_start_date
	if not start:
		return None
	return tuple(sorted((get_datetime(start), get_datetime(end))))


def _undated(items):
	count = sum(1 for i in items if not _span(i))
	if not count:
		return ""
	return _("1 item has no date, so it is not shown here.") if count == 1 else _("{0} items have no date, so they are not shown here.").format(count)


# ── calendar ─────────────────────────────────────────────────────────────────
def calendar(project, view, on_screen=None):
	"""The month, week or day the calendar shows. A month has `weeks` of days; a week or day has `days` with an hour scale."""
	shown = load_view(project, view)
	items = shown.items_
	_paint(items, shown.display.get("bar_color"))
	mode = shown.display.get("cal_mode") if shown.display.get("cal_mode") in ("day", "week") else "month"
	at = _calendar_date(on_screen, items)
	if mode == "month":
		first = at.replace(day=1)
		last = (first + 31 * DAY).replace(day=1) - DAY
		title = formatdate(first, "MMMM yyyy")
	else:
		first = last = at
		title = formatdate(at, "EEEE, d MMMM yyyy")
	if mode != "day":
		# weeks start on Sunday, as on screen
		first -= ((first.weekday() + 1) % 7) * DAY
		last += (6 - (last.weekday() + 1) % 7) * DAY
	if mode == "week":
		title = f"{formatdate(first, 'd MMMM')} – {formatdate(last, 'd MMMM yyyy')}"
	days = [first + n * DAY for n in range((last - first).days + 1)]
	events = _events(items, first, last)
	out = {"mode": mode, "title": title, "note": _undated(items)}
	cells = [
		{
			"number": day.day,
			"name": formatdate(day, "EEE"),
			"outside": mode == "month" and day.month != at.month,
			"weekend": day.weekday() > 4,
			"today": day == getdate(nowdate()),
			"events": events.get(day, []),
		}
		for day in days
	]
	if mode == "month":
		return {**out, "weeks": [cells[n : n + 7] for n in range(0, len(cells), 7)]}
	return {**out, "days": cells, **_hours(cells)}


def _calendar_date(on_screen, items):
	"""The date on screen. Without one, as the planner opens: this month if it has work, else the nearest item's."""
	if on_screen:
		return getdate(on_screen)
	today = getdate(nowdate())
	dates = [span[0].date() for span in map(_span, items) if span]
	if not dates or any((d.year, d.month) == (today.year, today.month) for d in dates):
		return today
	return min(dates, key=lambda d: abs(d - today))


def _events(items, first, last):
	"""{day: [event]}: a timed item is one event, any other is an all-day one on each day it covers."""
	found = {}
	for item in items:
		span = _span(item)
		if not span:
			continue
		start, end = span
		timed = start.date() == end.date() and (start.strftime("%H%M"), end.strftime("%H%M")) != ("0000", "0000")
		event = {"title": item.subject, "color": item.color, "tint": item.tint, "start": None, "end": None, "time": ""}
		if timed:
			end = end if end > start else start + timedelta(hours=1)
			minutes = [start.hour * 60 + start.minute, end.hour * 60 + end.minute if end.date() == start.date() else 24 * 60]
			event.update(start=minutes[0], end=minutes[1], time=start.strftime("%H:%M"))
		day = max(start.date(), first)
		while day <= min(end.date() if not timed else start.date(), last):
			found.setdefault(day, []).append(event)
			day += DAY
	for events in found.values():
		events.sort(key=lambda e: (e["start"] is not None, e["start"] or 0))
	return found


def _hours(cells):
	"""The hour scale of a week or day, and each timed event's place on it. Only the hours in use, at least 08:00 to 18:00."""
	timed = [e for cell in cells for e in cell["events"] if e["start"] is not None]
	first = min([8, *(e["start"] // 60 for e in timed)])
	last = min(24, max([18, *(-(-max(e["end"], e["start"] + SHORTEST) // 60) for e in timed)]))
	total = (last - first) * 60
	for cell in cells:
		# the same event can be drawn on one day only, so its place is written on the event itself
		cell["all_day"] = [e for e in cell["events"] if e["start"] is None]
		cell["timed"] = [e for e in cell["events"] if e["start"] is not None]
		for event in cell["timed"]:
			event["until"] = max(event["end"], event["start"] + SHORTEST)
		for cluster in _clusters(cell["timed"]):
			lanes = []
			for event in cluster:
				lane = next((n for n, end in enumerate(lanes) if end <= event["start"]), len(lanes))
				lanes[lane:lane + 1] = [event["until"]]
				event["lane"] = lane
			for event in cluster:
				event["left"], event["width"] = round(100 * event["lane"] / len(lanes), 2), round(100 / len(lanes), 2)
				event["top"] = round(100 * (event["start"] - first * 60) / total, 2)
				event["height"] = round(100 * (event["until"] - event["start"]) / total, 2)
	return {"hours": [{"label": f"{h:02d}:00", "top": round(100 * (h - first) * 60 / total, 2)} for h in range(first, last)]}


def _clusters(events):
	"""Runs of events that overlap, which share the width of the day."""
	out, end = [], None
	for event in events:
		if end is None or event["start"] >= end:
			out.append([])
			end = event["until"]
		out[-1].append(event)
		end = max(end, event["until"])
	return out


# ── gantt ────────────────────────────────────────────────────────────────────
MAX_GANTT_PAGES = 100  # a typing error in a year would draw thousands


def gantt(project, view, collapsed=None):
	"""{pages: [{months, days, rows, links}], note}. The zoom sets the scale: a longer or taller chart takes more pages."""
	shown = load_view(project, view)
	_paint(shown.items_, shown.display.get("bar_color"))
	rows = _gantt_rows(shown, set(collapsed or []))
	spans = [row["span"] for row in rows if row.get("span")]
	if not spans:
		return {"pages": [], "note": _undated(shown.items_)}
	zoom = shown.display.get("zoom") if shown.display.get("zoom") in PAGE_DAYS else "week"
	first, last = min(s for s, _e in spans), max(e for _s, e in spans)
	fit = PAGE_DAYS[zoom]
	if (last - first).days > MAX_GANTT_PAGES * fit:
		frappe.throw(_("The dates run from {0} to {1}, too long to print. Correct the wrong date, or zoom out.").format(formatdate(first), formatdate(last)))
	# spare room is spread around the work, so a short plan is not pushed to one side
	spare = max(0, fit - (last - first).days - 1)
	first -= min(spare // 2, 2) * DAY
	dates = frappe.db.get_value("Project", project, ["expected_start_date", "expected_end_date"])
	pages = []
	while first <= last:
		until = first + (fit - 1) * DAY
		if any(s <= until and e >= first for s, e in spans):
			pages += [_gantt_page(part, first, fit, zoom, dates) for part in _by_page(rows)]
		first = until + DAY
	return {"pages": pages, "note": ""}


def _by_page(rows):
	"""The rows in page-sized parts. A lane that goes on repeats its heading, and no heading ends a page."""
	parts, lane = [[]], None
	for n, row in enumerate(rows):
		is_heading = "heading" in row
		alone = is_heading and n + 1 < len(rows) and "heading" not in rows[n + 1] and len(parts[-1]) == PAGE_ROWS - 1
		if len(parts[-1]) == PAGE_ROWS or alone:
			parts.append([] if is_heading or not lane else [lane])
		lane = row if is_heading else lane
		parts[-1].append(row)
	return parts


def _gantt_rows(shown, collapsed):
	rows = []
	for key, label, items in shown.groups:
		if shown.group_by != "none":
			rows.append({"heading": label, "count": len(items)})
			if key in collapsed:
				continue
		names, depth = {i.name for i in items}, {}
		parents = {i.parent_task for i in items}
		for item in items:
			depth[item.name] = depth.get(item.parent_task, -1) + 1 if item.parent_task in names else 0
			span = _span(item)
			rows.append(
				{
					"item": item.name,
					"parent_task": item.parent_task,
					"depends_on": item.depends_on,
					"title": item.subject,
					"id": item.printed["id"],
					"indent": 10 * min(depth[item.name], 5),
					"color": item.color,
					"tint": item.tint,
					"fill": item.fill,
					"progress": min(100, max(0, flt(item.progress))),
					"kind": "milestone" if cint(item.is_milestone) else "parent" if item.name in parents else "task",
					"span": (span[0].date(), span[1].date()) if span else None,
				}
			)
	return rows


def _gantt_page(rows, first, length, zoom, project_dates):
	last = first + (length - 1) * DAY
	share = 100 / length

	def left(day):
		return round((day - first).days * share, 3)

	days = [first + n * DAY for n in range(length)]
	months = []
	for day in days:
		if not months or months[-1]["month"] != day.month:
			months.append({"month": day.month, "label": formatdate(day, "MMMM yyyy"), "left": left(day), "days": 0})
		months[-1]["days"] += 1
	for month in months:
		month["width"] = round(month["days"] * share, 3)
		# a sliver of a month has no room for its name
		month["label"] = month["label"] if month["width"] > 9 else ""
	drawn = []
	for row in rows:
		bar = None
		if row.get("span") and row["span"][0] <= last and row["span"][1] >= first:
			start, end = max(row["span"][0], first), min(row["span"][1], last)
			width = round(((end - start).days + 1) * share, 3)
			# a title that does not fit goes beside its bar, on the side with room
			text = len(row["title"] or "") * LETTER + 2
			beside = "left" if left(start) + width + text > 100 else "right"
			bar = {"left": left(start), "width": width, "label": "inside" if width >= text and row["kind"] == "task" else beside}
			bar["right"] = round(100 - bar["left"], 3)
			bar["end"] = round(bar["left"] + width, 3)
			bar["middle"] = round(bar["end"] - share / 2, 3)
			bar["starts_here"], bar["ends_here"] = row["span"][0] >= first, row["span"][1] <= last
		drawn.append({**row, "bar": bar})
	today = getdate(nowdate())
	start, end = (getdate(d) if d else None for d in project_dates)
	return {
		"months": months,
		"days": [
			{
				"left": left(day),
				"width": round(share, 3),
				"weekend": day.weekday() > 4,
				"today": day == today,
				"label": (f"{formatdate(day, 'EEE')} {day.day}" if zoom == "day" else str(day.day)) if zoom in ("day", "week") or day.weekday() == 0 else "",
			}
			for day in days
		],
		"rows": drawn,
		# points kept free for the IDs
		"id_width": max([len(r["id"]) for r in rows if r.get("id")] or [0]) * 4.3 + 8,
		"links": _gantt_links(drawn, share),
		"starts": left(start) if start and first <= start <= last else None,
		"ends": left(end + DAY) if end and first <= end <= last else None,
	}


def _gantt_links(rows, share):
	"""Dependency lines between bars of this page: across, down, across. Row numbers; the format knows their height."""
	at = {}
	for n, row in enumerate(rows):
		if row.get("item"):
			at.setdefault(row["item"], n)
	links = []
	for n, row in enumerate(rows):
		for dep in row.get("depends_on") or []:
			source = rows[at[dep]] if dep in at else None
			# ERPNext lists a parent's own sub-items as its dependencies: the outline shows those already
			if not source or source["parent_task"] == row["item"]:
				continue
			if not (source["bar"] and row["bar"] and source["bar"]["ends_here"] and row["bar"]["starts_here"]):
				continue
			x1, x2 = source["bar"]["end"], row["bar"]["left"]
			# down right beside the bar it leaves, so it does not run through that bar's title
			middle = min(x1 + 0.7, 99.8)
			top, bottom = sorted((at[dep], n))
			links.append(
				{
					"across": [
						{"row": at[dep], "left": round(min(x1, middle), 3), "width": round(abs(middle - x1), 3)},
						{"row": n, "left": round(min(x2, middle), 3), "width": round(abs(x2 - middle), 3), "to": x2},
					],
					"down": {"row": top, "rows": bottom - top, "left": round(middle, 3)},
				}
			)
	return links
