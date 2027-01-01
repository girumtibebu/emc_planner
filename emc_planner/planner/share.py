"""Share a project's pages: a public link that expires, a PDF for clients, and the team link.

Anyone who can use a project can make links for now. A public link shows its pages read-only,
without signing in, until its expiry date or until it is revoked.
"""

import re
from contextlib import contextmanager
from io import BytesIO
from itertools import groupby

import frappe
from frappe import _
from frappe.utils import add_days, cint, escape_html, getdate, md_to_html, nowdate, sanitize_html

from emc_planner.planner import job_access, schedule
from emc_planner.planner.api import check_project
from emc_planner.planner.datasheets import ASSIGNEE_COLUMN, datasheet_rows
from emc_planner.planner.filters import validate_filters, validate_group_by, validate_order_by
from emc_planner.planner.view_table import view_table
from emc_planner.planner.work_items import project_type_of

HEADING = re.compile(r"<h([1-3])([^>]*)>(.*?)</h\1>", re.S | re.I)


def _pages(project, pages, all_pages):
	every = frappe.get_all(
		"EMC Planner Page",
		filters={"project": project},
		fields=["name", "title", "icon", "content", "page_kind"],
		order_by="sort_order asc, creation asc",
	)
	if cint(all_pages):
		return every
	wanted = set(frappe.parse_json(pages) or [])
	return [p for p in every if p.name in wanted]


def _body(content):
	"""Stored content is HTML from the editor, or Markdown from a template: both become sanitised HTML."""
	text = content or ""
	if not re.search(r"<[a-zA-Z][^>]*>", text):
		text = md_to_html(text) or ""
	return sanitize_html(text, always_sanitize=True)  # by default a text that is valid JSON passes as it is


def _structure(pages):
	"""Each page as a section with ids on its headings, and the table of contents that points at them."""
	nav, sections = [], []
	for n, page in enumerate(pages):
		pid = f"p{n}"
		headings = []

		def anchor(m, pid=pid, headings=headings):
			hid = f"{pid}-h{len(headings)}"
			text = re.sub(r"<[^>]+>", "", m.group(3)).strip()
			if text:
				headings.append({"id": hid, "level": int(m.group(1)), "text": escape_html(text)})
			return f'<h{m.group(1)} id="{hid}">{m.group(3)}</h{m.group(1)}>'

		body = HEADING.sub(anchor, _body(page.content))
		body = body.replace("<table", '<div class="table-wrap"><table').replace("</table>", "</table></div>")
		title = escape_html(page.title or "")
		# a Lucide icon needs the planner's styles, which the public page does not load: emoji only
		icon = "" if (page.icon or "").startswith("lucide-") else escape_html(page.icon or "")
		nav.append({"id": pid, "title": title, "icon": icon, "headings": headings})
		sections.append({"id": pid, "title": title, "icon": icon, "body": body})
	return nav, sections


def share_url(token, source="Page"):
	return f"/shared-schedule/{token}" if source == "Schedule" else f"/shared?t={token}"


SOURCE_TYPES = {"View": "EMC Planner View", "Datasheet": "EMC Planner Datasheet", "Schedule": "Project"}  # a schedule is named by its project


@contextmanager
def _as_user(user):
	"""Read as this user, so a public link shows only what its maker can see."""
	# set_user empties the session, which Frappe then saves: keep the visitor's own (its CSRF token and audit marks)
	previous, form = dict(frappe.local.session), frappe.local.form_dict
	frappe.set_user(user)
	try:
		yield
	finally:
		frappe.set_user(previous["user"])
		frappe.local.session.update(previous)
		frappe.local.form_dict = form


def _source_data(project, source, source_name):
	"""A view, datasheet or the schedule of the project as it is now: title, columns, rows (read as the current user)."""
	return _doc_data(project, frappe.get_doc(SOURCE_TYPES[source], source_name))


def _doc_data(project, doc):
	if doc.doctype == "Project":
		if doc.name != project:
			frappe.throw(_("That schedule belongs to another project."))
		frappe.has_permission("Project", "read", doc, throw=True)
		return schedule.read_only(doc)
	if doc.doctype == "EMC Planner View":
		if doc.project and doc.project != project:
			frappe.throw(_("That view belongs to another project."))
		if not doc.project and doc.project_type != project_type_of(project):
			frappe.throw(_("That view belongs to another project type."))
		table = view_table(project, doc)
		# a public link carries only what the view shows
		keys = [*(c["key"] for c in table["columns"]), "_group", "_sort"]
		rows = [{key: row.get(key, "") for key in keys} for row in table["rows"]]
		return {"title": doc.title or "", "layout": doc.layout or "List", **table, "rows": rows}
	if doc.project != project:
		frappe.throw(_("That datasheet belongs to another project."))
	found = datasheet_rows(doc.name)
	columns = [{"key": c, "label": c.replace("_", " ").capitalize()} for c in found["columns"]]
	rows = [{c["key"]: row.get(c["key"]) for c in columns} for row in found["rows"]]
	for row in rows:  # as on the screen: the person's name, never the login email
		if row.get(ASSIGNEE_COLUMN):
			row[ASSIGNEE_COLUMN] = frappe.utils.get_fullname(row[ASSIGNEE_COLUMN])
	return {"title": doc.title or "", "layout": "Table", "columns": columns, "rows": rows}


def _text(value):
	if isinstance(value, list):
		value = ", ".join(str(v) for v in value)
	return "" if value is None else str(value)


def can_share_pages(project, user):
	return job_access.can_open_job(project, user=user) and bool(frappe.has_permission("EMC Planner Page", "read", user=user))


@frappe.whitelist(methods=["POST"])
def create_share(project: str, kind, pages=None, all_pages=1, expires_days=None, source=None, source_name=None):
	"""A public link to some pages, or to one view, datasheet or schedule. It expires after expires_days."""
	check_project(project, "read")
	if kind == "Public link" and cint(expires_days) < 1:
		frappe.throw(_("Set how many days the public link lasts."))
	doc = frappe.get_doc(
		{
			"doctype": "EMC Planner Share",
			"project": project,
			"kind": kind,
			"source": source if source in SOURCE_TYPES else "Page",
			"source_name": source_name if source in SOURCE_TYPES else None,
			"all_pages": cint(all_pages),
			"pages": frappe.as_json(frappe.parse_json(pages) or []),
			"expires_on": add_days(nowdate(), cint(expires_days)) if kind == "Public link" else None,
		}
	).insert()
	return {"name": doc.name, "url": share_url(doc.token, doc.source), "expires_on": str(doc.expires_on) if doc.expires_on else None}


@frappe.whitelist()
def list_shares(project: str):
	check_project(project, "read")
	if not job_access.can_open_job(project):
		return []  # they see only their own tasks in this job
	rows = frappe.get_all(
		"EMC Planner Share",
		filters={"project": project, "kind": "Public link"},
		fields=["name", "token", "source", "source_name", "all_pages", "pages", "expires_on", "revoked", "owner", "creation"],
		order_by="creation desc",
		limit=100,
	)
	for row in rows:
		row["url"] = share_url(row.token, row.source)
	return rows


@frappe.whitelist(methods=["POST"])
def revoke_share(name: str):
	doc = frappe.get_doc("EMC Planner Share", name)
	check_project(doc.project, "read")
	doc.revoked = 1
	doc.save()
	return {"name": doc.name, "revoked": 1}


@frappe.whitelist(allow_guest=True)
def get_shared(t):
	"""What a public link shows: the project's name, a table of contents and the chosen pages, read-only."""
	# a JSON body can send a filter such as ["!=", ""] here, which would match any share
	if not isinstance(t, str) or not t:
		return {"error": _("This link is no longer active.")}
	share = frappe.db.get_value(
		"EMC Planner Share",
		{"token": t, "kind": "Public link"},
		["project", "pages", "all_pages", "expires_on", "revoked", "source", "source_name", "owner"],
		as_dict=True,
	)
	if not share or share.revoked or not frappe.db.get_value("User", share.owner, "enabled"):
		return {"error": _("This link is no longer active.")}
	if share.expires_on and str(share.expires_on) < nowdate():
		return {"error": _("This link has expired.")}
	project_name = escape_html(frappe.db.get_value("Project", share.project, "project_name") or share.project)
	expires_on = str(share.expires_on) if share.expires_on else None
	if share.source in SOURCE_TYPES:
		try:
			with _as_user(share.owner):
				part = _source_data(share.project, share.source, share.source_name)
		except (frappe.PermissionError, frappe.DoesNotExistError, frappe.ValidationError):
			return {"error": _("This link is no longer active.")}
		return {"project_name": project_name, "project": share.project, "source_name": share.source_name, "expires_on": expires_on, "kind": share.source, **part}
	if not can_share_pages(share.project, share.owner):  # as for a view: only while its maker may still read them
		return {"error": _("This link is no longer active.")}
	nav, sections = _structure(_pages(share.project, share.pages, share.all_pages))
	return {"project_name": project_name, "expires_on": expires_on, "kind": "Page", "nav": nav, "sections": sections}


def schedule_view(project):
	"""The schedule for a signed-in person who may open the project."""
	check_project(project, "read")
	return {**_source_data(project, "Schedule", project), "open_url": f"/project-planner/{project}/schedule"}


PRINT_DOCTYPES = {"Page": "EMC Planner Page", **SOURCE_TYPES}
# these layouts print as they look; the others print as a table
LAYOUT_FORMATS = {"Calendar": "Planner Calendar", "Gantt": "Planner Gantt"}
PRINT_BODY = re.compile(r"<body[^>]*>(.*)</body>", re.S | re.I)


def print_table(doc):
	"""What a view or datasheet prints: columns, and rows of text under their group's label ("" without groups).
	A type's view has no project of its own: the planner names it."""
	project = doc.flags.planner_project or doc.project
	if not project:
		return {"columns": [], "groups": []}
	part = _doc_data(project, doc)
	groups = [
		{"label": label, "rows": [[_text(row.get(c["key"])) for c in part["columns"]] for row in rows]}
		for label, rows in groupby(part["rows"], key=lambda row: row.get("_group", ""))
	]
	total = sum(c.get("width", 0) for c in part["columns"])
	columns = [{"label": c["label"], "width": round(100 * c["width"] / total, 1) if total else None} for c in part["columns"]]
	return {"columns": columns, "groups": groups}


def _on_screen(doc, view_config):
	"""The view as it is on the user's screen, saved or not. Only in memory."""
	config = frappe.parse_json(view_config)
	if not isinstance(config, dict) or not isinstance(config.get("display") or {}, dict):
		frappe.throw(_("The view's settings are not valid."))
	validate_filters(config.get("filters") or [])
	validate_group_by(config.get("group_by"))
	validate_order_by(config.get("order_by"))
	screen = config.get("screen") or {}
	if not isinstance(screen, dict) or not isinstance(screen.get("collapsed") or [], list):
		frappe.throw(_("The view's settings are not valid."))
	doc.update({key: config.get(key) for key in ("layout", "group_by", "order_by")})
	# JSON fields hold text: a letterhead reads the whole document and refuses a list
	doc.update({key: frappe.as_json(config.get(key) or empty) for key, empty in (("filters", []), ("display", {}))})
	doc.flags.planner_screen = {"date": getdate(screen["date"]) if screen.get("date") else None, "collapsed": screen.get("collapsed")}


def _print_docs(project, pages, all_pages, source, source_name, view_config=None):
	"""The documents to print, in page order. Refuses what belongs to another project."""
	check_project(project, "read")
	if source in SOURCE_TYPES:
		_source_data(project, source, source_name)
		names = [source_name]
	else:
		names = [p.name for p in _pages(project, pages, all_pages)]
		if not names:
			frappe.throw(_("Choose at least one page."))
	docs = [frappe.get_doc(PRINT_DOCTYPES.get(source, "EMC Planner Page"), name) for name in names]
	for doc in docs:
		doc.flags.planner_project = project
	if source == "View" and view_config:
		_on_screen(docs[0], view_config)
	elif source == "Schedule" and view_config:
		docs[0].flags.planner_layout = (frappe.parse_json(view_config) or {}).get("layout")
	return docs


def _render(doc, print_format, letterhead, as_pdf=False):
	# the engine is never named here: the format or the site's Print Settings choose it
	return frappe.get_print(
		doc.doctype,
		doc.name,
		print_format or None,
		doc=doc,
		as_pdf=as_pdf,
		letterhead=letterhead or None,
		no_letterhead=0 if letterhead else 1,
	)


@frappe.whitelist()
def print_options(project: str, source="Page", layout=None):
	"""The print formats and letterheads the preview offers, with the ones to start on."""
	check_project(project, "read")
	doctype = PRINT_DOCTYPES.get(source, "EMC Planner Page")
	company = frappe.db.get_value("Project", project, "company")
	letterheads = frappe.get_all("Letter Head", filters={"disabled": 0}, fields=["name", "is_default"], order_by="name asc")
	names = [row.name for row in letterheads]
	of_company = company and frappe.db.get_value("Company", company, "default_letter_head")
	default = next((row.name for row in letterheads if row.is_default), "")
	formats = frappe.get_all("Print Format", filters={"doc_type": doctype, "disabled": 0, "raw_printing": 0}, pluck="name", order_by="name asc")
	drawn = {"View": LAYOUT_FORMATS.get(layout), "Schedule": "Planner Schedule"}.get(source)
	return {
		# the standard format of a Project prints the whole project, not its schedule
		"formats": formats if source == "Schedule" else [*formats, "Standard"],
		"format": drawn if drawn in formats else frappe.get_meta(doctype).default_print_format or "Standard",
		"letterheads": names,
		"letterhead": of_company if of_company in names else default,
		"doctype": doctype,
		"can_design": bool(frappe.has_permission("Print Format", "write")),
	}


@frappe.whitelist(methods=["POST"])
def print_preview(project: str, pages=None, all_pages=0, source=None, source_name=None, print_format=None, letterhead=None, view_config=None):
	"""One HTML document with every chosen page, to show in the planner or print from the browser. Needs no PDF engine."""
	docs = _print_docs(project, pages, all_pages, source, source_name, view_config)
	first, *rest = [_render(doc, print_format, letterhead) for doc in docs]
	# every page uses the same format, so the first one's styles cover them all
	bodies = "".join(
		f'<div style="break-before: page">{found.group(1) if (found := PRINT_BODY.search(html)) else html}</div>' for html in rest
	)
	head, end, tail = first.rpartition("</body>")
	return head + bodies + end + tail if end else first + bodies


@frappe.whitelist(methods=["POST"])
def export_pdf(project: str, pages=None, all_pages=0, source=None, source_name=None, print_format=None, letterhead=None, view_config=None):
	"""A PDF of the chosen pages, or of one view, datasheet or schedule as it is now, for clients. Recorded as a share, without an expiry."""
	docs = _print_docs(project, pages, all_pages, source, source_name, view_config)
	try:
		files = [_render(doc, print_format, letterhead, as_pdf=True) for doc in docs]
	except (frappe.PermissionError, frappe.DoesNotExistError):
		raise
	except Exception:
		# a missing engine or library differs per server: keep the detail for the admin, tell the user what still works
		frappe.log_error("Planner PDF export failed", defer_insert=True)
		frappe.clear_messages()
		frappe.throw(
			_("This site could not make the PDF. Use Print and choose Save as PDF instead. The details are in the Error Log."),
			title=_("PDF not available"),
		)
	record = (
		{"source": source, "source_name": source_name, "pages": "[]", "all_pages": 0}
		if source in SOURCE_TYPES
		else {"source": "Page", "pages": frappe.as_json([doc.name for doc in docs]), "all_pages": cint(all_pages)}
	)
	frappe.get_doc({"doctype": "EMC Planner Share", "project": project, "kind": "PDF", **record}).insert()
	project_name = frappe.db.get_value("Project", project, "project_name") or project
	frappe.local.response.filename = f"{frappe.scrub(project_name) or 'pages'}.pdf"
	frappe.local.response.filecontent = _merge_pdfs(files)
	frappe.local.response.type = "download"


def _merge_pdfs(files):
	if len(files) == 1:
		return files[0]
	from pypdf import PdfWriter  # comes with Frappe

	writer, out = PdfWriter(), BytesIO()
	for content in files:
		writer.append(BytesIO(content))
	writer.write(out)
	return out.getvalue()
