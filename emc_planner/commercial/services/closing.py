"""How far a job is from closed. A job ends twice: its Project is Completed when the work is delivered (ERPNext
sets that from the tasks), and Closed when the money is finished too. Everything here is read from the documents;
only the stage and the count are stored on the Project, so that lists can show them. Closing itself is in job.py."""

import html

import frappe
from frappe import _
from frappe.utils import flt, fmt_money, get_url_to_form, strip_html

from emc_planner.commercial.services import permissions
from emc_planner.commercial.services import version as version_service

PLAN = "Commercial Planner"
SETTLING, READY, CLOSED = "Settling", "Ready to close", "Closed"
CLOSER_ROLES = ("Accounts Manager", "System Manager")
OPEN_RENTAL = ("Booked", "Checked out")
FULL = 99.99  # per cent billed: ERPNext rounds it
MAX_LINKS = 5


def can_close(user=None):
	return permissions.has_any_role(CLOSER_ROLES, user)


# ------------------------------------------------------------------ the state
def get_state(project):
	"""The stage, the required checks and the reminders. A check with nothing to check is left out."""
	status, closing, company = frappe.db.get_value("Project", project, ["status", "ep_closing_status", "company"])
	job = frappe._dict(project=project, status=status, currency=frappe.get_cached_value("Company", company, "default_currency"))
	job.plan = version_service.get_plan_for("Project", project)
	job.orders = sales_orders(job)
	job.purchase_orders = purchase_orders(job)
	checks = [check for check in (work(job), invoiced(job), collected(job), vendors(job), divisions(job)) if check]
	done = sum(check["done"] for check in checks)
	if closing == CLOSED:
		stage = CLOSED
	elif status == "Completed":
		stage = READY if done == len(checks) else SETTLING
	else:
		stage = "Cancelled" if status == "Cancelled" else "In progress"
	return {"project": project, "stage": stage, "done": done, "total": len(checks), "checks": checks, "reminders": reminders(job)}


def get_visible_state(project):
	"""The state for the user on screen: client and vendor amounts only for those who may see them."""
	state = get_state(project)
	if not (permissions.can_view_plans() or frappe.has_permission("Sales Invoice", "read")):
		for check in state["checks"]:
			if check["key"] != "work":
				check.update(detail=_("Done") if check["done"] else _("Open"), links=[])
	return {**state, "can_close": can_close()}


def open_lines(project):
	"""The required checks still open, as readable lines (empty: ready to close)."""
	return [line(check) for check in get_state(project)["checks"] if not check["done"]]


def line(check):
	links = ", ".join(f'<a href="{link["url"]}">{link["name"]}</a>' for link in check["links"])
	return f"{check['label']}: {check['detail']}" + (f" ({links})" if links else "")


def item(key, label, done, detail, links=()):
	"""`links`: (doctype, name) of what is still open."""
	return {
		"key": key, "label": label, "done": bool(done), "detail": detail,
		"links": [{"name": name, "url": get_url_to_form(doctype, name)} for doctype, name in list(links)[:MAX_LINKS]],
	}


def left(job, amount, *parts):
	money = _("{0} left").format(fmt_money(amount, 2, job.currency)) if amount else None
	return ", ".join(part for part in (money, *parts) if part)


def count(n, one, many):
	return (one if n == 1 else many).format(n) if n else None


# ------------------------------------------------------------ required checks
def work(job):
	tasks = frappe.get_all("Task", {"project": job.project}, pluck="status")
	if not tasks and job.status != "Completed":
		return None  # nothing tracked: closing the job says the work is done
	finished = sum(status in ("Completed", "Cancelled") for status in tasks)
	return item("work", _("Tasks done"), job.status == "Completed", _("Completed") if job.status == "Completed" else _("{0} of {1}").format(finished, len(tasks)))


def invoiced(job):
	drafts = [row.name for row in sales_invoices(job) if row.docstatus == 0]
	if not (job.orders or drafts):
		return None
	amounts = {order.name: to_invoice(order) for order in job.orders if order.status not in ("Closed", "Completed")}
	unbilled = [order for order in job.orders if amounts.get(order.name, 0) > flt(order.base_grand_total) * (100 - FULL) / 100]
	if not (unbilled or drafts):
		return item("invoiced", _("Orders fully invoiced"), True, _("Done"))
	amount = sum(amounts[order.name] for order in unbilled)
	detail = left(job, amount, count(len(drafts), _("{0} draft invoice"), _("{0} draft invoices"))) or _("Not invoiced")
	return item("invoiced", _("Orders fully invoiced"), False, detail, [("Sales Order", o.name) for o in unbilled] + [("Sales Invoice", n) for n in drafts])


def to_invoice(order):
	"""What the order has left to invoice. A payment term's invoice names the order but none of its lines, so ERPNext's
	per_billed misses it."""
	by_term = frappe.get_all("Sales Invoice Item", {"sales_order": order.name, "so_detail": ["is", "not set"], "docstatus": 1}, pluck="base_amount")
	return flt(order.base_grand_total) * (100 - flt(order.per_billed)) / 100 - sum(by_term)


def collected(job):
	invoices = [row for row in sales_invoices(job) if row.docstatus == 1]
	if not invoices:
		return None  # "Orders fully invoiced" holds the job until there is something to collect
	unpaid = [row for row in invoices if abs(flt(row.outstanding)) > 0.005]
	detail = left(job, sum(row.outstanding for row in unpaid), count(len(unpaid), _("{0} invoice"), _("{0} invoices")))
	return item("collected", _("Client has paid"), not unpaid, detail or _("Done"), [("Sales Invoice", row.name) for row in unpaid])


def vendors(job):
	orders = [po for po in job.purchase_orders if not po.division]
	bills = purchase_invoices(job)
	if not (orders or bills):
		return None
	waiting = [po for po in orders if po.docstatus == 0 or (po.status not in ("Closed", "Completed") and flt(po.per_billed) < FULL and flt(po.base_grand_total))]
	drafts = [bill for bill in bills if bill.docstatus == 0]
	unpaid = [bill for bill in bills if bill.docstatus == 1 and abs(flt(bill.outstanding)) > 0.005]
	detail = left(
		job, sum(bill.outstanding for bill in unpaid),
		count(len(unpaid), _("{0} unpaid bill"), _("{0} unpaid bills")),
		count(len(drafts), _("{0} draft bill"), _("{0} draft bills")),
		count(len(waiting), _("{0} order not billed"), _("{0} orders not billed")),
	)
	links = [("Purchase Invoice", bill.name) for bill in unpaid + drafts] + [("Purchase Order", po.name) for po in waiting]
	return item("vendors", _("Vendors billed and paid"), not links, detail or _("Done"), links)


def divisions(job):
	orders = [po for po in job.purchase_orders if po.division]
	if not orders:
		return None
	waiting = [po for po in orders if po.status != "Closed"]  # settling closes the order
	detail = left(job, sum(flt(po.base_net_total) for po in waiting), count(len(waiting), _("{0} order"), _("{0} orders")))
	return item("divisions", _("Division work settled"), not waiting, detail or _("Done"), [("Purchase Order", po.name) for po in waiting])


# ------------------------------------------------------------------ reminders
def reminders(job):
	"""Worth doing before closing, but they do not stop it."""
	out = frappe.get_all("EMC Planner Page", {"project": job.project, "list_status": ["in", OPEN_RENTAL]}, pluck="title")
	sheets = frappe.get_all("Timesheet", {"parent_project": job.project, "docstatus": 0}, pluck="name")
	found = [
		out and item("equipment", _("Equipment returned"), False, count(len(out), _("{0} list not returned"), _("{0} lists not returned"))),
		sheets and item("timesheets", _("Timesheets"), False, count(len(sheets), _("{0} draft"), _("{0} drafts")), [("Timesheet", name) for name in sheets]),
		not debrief_written(job.project) and item("debrief", _("Debrief"), False, _("Not written")),
	]
	if frappe.db.exists("DocType", "Expense Claim"):  # HRMS is optional
		claims = frappe.get_all("Expense Claim", {"project": job.project, "docstatus": ["<", 2], "status": ["not in", ("Paid", "Rejected")]}, pluck="name")
		found.append(claims and item("claims", _("Expense claims"), False, count(len(claims), _("{0} open"), _("{0} open")), [("Expense Claim", name) for name in claims]))
	return [row for row in found if row]


def debrief_written(project):
	"""A debrief page counts once it says more than the template it was made from."""
	from emc_planner.planner.api import to_html

	def words(content):
		return "".join(html.unescape(strip_html(to_html(content))).split())

	pages = frappe.get_all("EMC Planner Page", {"project": project, "page_kind": "Debrief"}, ["template", "content"])
	return any(words(page.content) not in ("", words(page.template and frappe.db.get_value("EMC Page Template", page.template, "content"))) for page in pages)


# --------------------------------------------------------------- the documents
def sales_orders(job):
	names = set(frappe.get_all("Sales Order", {"project": job.project, "docstatus": 1}, pluck="name"))
	planned = job.plan and frappe.db.get_value(PLAN, job.plan, "sales_order")
	if planned:
		names.add(planned)
	return frappe.get_all("Sales Order", {"name": ["in", names], "docstatus": 1}, ["name", "status", "per_billed", "base_grand_total"], order_by="name") if names else []


def sales_invoices(job):
	if job.sales_invoices is None:
		names = set(frappe.get_all("Sales Invoice Item", {"project": job.project}, pluck="parent"))
		if job.orders:
			names |= set(frappe.get_all("Sales Invoice Item", {"sales_order": ["in", [order.name for order in job.orders]]}, pluck="parent"))
		job.sales_invoices = invoices("Sales Invoice", job, names)
	return job.sales_invoices


def purchase_orders(job):
	names = set(frappe.get_all("Purchase Order Item", {"project": job.project}, pluck="parent"))
	names |= set(frappe.get_all("Purchase Order", {"project": job.project}, pluck="name"))
	if not names:
		return []
	from emc_planner.commercial.services import sourcing

	internal = sourcing.divisions()
	fields = ["name", "supplier", "status", "docstatus", "per_billed", "base_net_total", "base_grand_total"]
	orders = frappe.get_all("Purchase Order", {"name": ["in", names], "docstatus": ["<", 2]}, fields, order_by="name")
	for order in orders:
		order.division = order.supplier in internal
	return orders


def purchase_invoices(job):
	names = set(frappe.get_all("Purchase Invoice Item", {"project": job.project}, pluck="parent"))
	if job.purchase_orders:
		names |= set(frappe.get_all("Purchase Invoice Item", {"purchase_order": ["in", [po.name for po in job.purchase_orders]]}, pluck="parent"))
	return invoices("Purchase Invoice", job, names)


def invoices(doctype, job, names):
	"""The invoices named, and those made for the project, with what is outstanding in the company's currency."""
	names = names | set(frappe.get_all(doctype, {"project": job.project}, pluck="name"))
	if not names:
		return []
	rows = frappe.get_all(doctype, {"name": ["in", names], "docstatus": ["<", 2]}, ["name", "docstatus", "outstanding_amount", "party_account_currency", "conversion_rate"], order_by="name")
	for row in rows:
		row.outstanding = flt(row.outstanding_amount) * (1 if row.party_account_currency == job.currency else flt(row.conversion_rate) or 1)
	return rows


# ------------------------------------------------------- the stage on the Project
def follow(project):
	"""The work was finished or picked up again: start or stop settling. Projects completed before this existed join
	when someone opens their closing panel."""
	status, closing = frappe.db.get_value("Project", project, ["status", "ep_closing_status"]) or (None, None)
	if status == "Completed" and not closing:
		refresh(project)
	elif status != "Completed" and closing in (SETTLING, READY):
		store(project, None, None)


def keep_stage(project, method=None):
	"""Project validate: only the closing panel changes these fields, not an older copy of the form or the API."""
	stored = None if project.is_new() else frappe.db.get_value("Project", project.name, ["ep_closing_status", "ep_closing_progress"])
	project.ep_closing_status, project.ep_closing_progress = stored or (None, None)


def refresh(project):
	state = get_state(project)
	if state["stage"] in (SETTLING, READY):
		store(project, state["stage"], _("{0} of {1}").format(state["done"], state["total"]))


def store(project, status, progress):
	frappe.db.set_value("Project", project, {"ep_closing_status": status, "ep_closing_progress": progress}, update_modified=False)


def refresh_all():
	"""Daily: invoices and payments move the count without touching the Project.
	shortcut: lists can be a day behind (the panel is always live), hook the documents if that is not enough."""
	for project in frappe.get_all("Project", {"ep_closing_status": ["in", (SETTLING, READY)]}, pluck="name"):
		refresh(project)
