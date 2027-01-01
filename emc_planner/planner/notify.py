"""Team notifications: the project alert sent to n8n, which posts it to Discord or Telegram.

The alert is kept in two read-only fields on Project:
- ep_notify_text: plain text (Discord and anything that reads text).
- ep_notify_html: the same message in Telegram-safe HTML (bold headings, and the formatting of the note).
A desk Webhook or the Telegram webhook can read either field.
It is sent when the project status changes, when the schedule is sent or updated, and when someone presses "Notify team".
n8n gets JSON: event, project, project_name, status, customer, url, note, text and html.
"""

import html
import re

import frappe
from frappe import _
from frappe.utils import get_datetime, get_url

from emc_planner.planner import schedule

SCHEDULE_HEADLINES = ("New Project Schedule", "Project Schedule Update")
HEADINGS = ("Project Update Alert!", "PROJECT TIMELINE:", "Note:", *SCHEDULE_HEADLINES)


def build_text(project, note=None, headline=None):
	doc = frappe.get_doc("Project", project)
	# a schedule message has one title: its headline. A status change keeps the alert title above its status line.
	title = [headline] if headline else ["Project Update Alert!", f"Status changed to: {doc.status}"]
	out = [*title, "", f"Project: {doc.project_name}"]
	if doc.get("ep_location"):
		out.append(f"Location: {doc.ep_location}")
	# the title, remarks and note belong to the schedule: a status alert leaves them out
	if headline and doc.get("ep_schedule_title"):
		out.append(f"Title: {doc.ep_schedule_title}")
	timeline = schedule.timeline_lines(doc, remarks=bool(headline))
	if timeline:
		out += ["", "PROJECT TIMELINE:", *timeline]
	note = note or (headline and doc.get("ep_additional_remarks"))
	# the note is Markdown, which Discord shows as it is. The editor writes < and > as entities.
	note = html.unescape(note or "").strip()
	if note:
		out += ["", f"Note:\n{note}" if "\n" in note or note[0] in "#-*" else f"Note: {note}"]
	out += ["", f"Open project: {project_url(project)}"]
	return "\n".join(out)


def build_html(text):
	"""Telegram HTML: the headings in bold, the Markdown of the note as tags, everything else escaped as plain text."""
	out, in_note = [], False
	for line in text.split("\n"):
		in_note = in_note or line.startswith("Note:")
		if line in HEADINGS:
			out.append(f"<b>{html.escape(line)}</b>")
		else:
			out.append(_markdown_line(line) if in_note else html.escape(line))
	return "\n".join(out)


def _markdown_line(line):
	"""One Markdown line with the few tags Telegram knows. It refuses the whole message when tags do not close in order."""
	line = html.escape(line.rstrip())
	line = re.sub(r"^(\s*)[-*] \[x\] ", r"\1☑ ", line)
	line = re.sub(r"^(\s*)[-*] \[ \] ", r"\1☐ ", line)
	line = re.sub(r"^(\s*)[-*] ", r"\1•  ", line)
	heading = re.match(r"#{1,6} (.*)", line)
	line = heading[1].replace("**", "") if heading else line
	line = re.sub(r"\[([^\[\]]+)\]\((https?://[^\s()*~]+)\)", r'<a href="\2">\1</a>', line)
	line = re.sub(r"(?<!\\)\*{3}([^*<>]+)\*{3}", r"<b><i>\1</i></b>", line)
	line = re.sub(r"(?<!\\)\*\*([^*]+)\*\*", r"<b>\1</b>", line)
	line = re.sub(r"(?<![\\*])\*([^*<>]+)\*", r"<i>\1</i>", line)
	line = re.sub(r"~~([^~<>]+)~~", r"<s>\1</s>", line)
	line = re.sub(r"\\([\\`*_{}\[\]()#+.!|~>-])", r"\1", line)
	return f"<b>{line}</b>" if heading else line


def project_url(project):
	return get_url(f"/project-planner/{project}")


def qty(value):
	return f"{value:g}" if value is not None else ""


def fmt_day(value):
	return f"{get_datetime(value):%a %d %b %Y}"


# ── sending ───────────────────────────────────────────────────────────────────


@frappe.whitelist(methods=["POST"])
def notify_team(project: str, note=None, preview=0):
	"""Refresh the alert and, unless previewing, send it to n8n."""
	from emc_planner.planner.api import check_project

	check_project(project, "write")
	text = refresh(project, note)
	if frappe.utils.cint(preview):
		return {"text": text, "sent": False}
	if not webhook_url():
		frappe.throw(_("Set the n8n webhook URL in Planner Settings first."))
	send(project, "manual", text, note)
	return {"text": text, "sent": True}


def on_project_update(doc, method=None):
	"""Project hook: tell the team when the status changes."""
	if doc.flags.in_insert or not doc.has_value_changed("status"):
		return
	text = refresh(doc.name)
	if webhook_url() and frappe.db.get_single_value("EMC Planner Settings", "notify_on_status_change"):
		send(doc.name, "status_change", text)


def refresh(project, note=None, headline=None):
	"""Store the alert in the Project fields and return the plain text."""
	text = build_text(project, note, headline)
	frappe.db.set_value(
		"Project",
		project,
		{"ep_notify_text": text, "ep_notify_html": build_html(text)},
		update_modified=False,
	)
	return text


def webhook_url():
	return frappe.db.get_single_value("EMC Planner Settings", "n8n_webhook_url")


def send(project, event, text, note=None):
	doc = frappe.db.get_value("Project", project, ["project_name", "status", "customer"], as_dict=True)
	html_text = frappe.db.get_value("Project", project, "ep_notify_html")
	payload = {"event": event, "project": project, **doc, "url": project_url(project), "note": note, "text": text, "html": html_text}
	frappe.enqueue(post, queue="short", url=webhook_url(), payload=payload, enqueue_after_commit=True)


def post(url, payload):
	import requests

	try:
		requests.post(url, json=payload, timeout=15).raise_for_status()
	except Exception:
		frappe.log_error(title="Planner: n8n notification failed", message=frappe.get_traceback())
