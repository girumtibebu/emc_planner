"""One job from the first pitch to closing.

A Frappe CRM Deal that leaves its first (Open) status opens the job: a Bid Project (briefs, tasks and pages
for the technical inputs live there) and its plan (costing). The Quotation and Sales Order made from the
Deal join that same plan and Project, so nothing is typed twice. A lost Deal cancels both, and cancelling either
side cancels the other. A Completed Project is delivered work; its plan stays open until the job is closed (closing.py)."""

import frappe
from frappe import _

from emc_planner.commercial.events import guarded
from emc_planner.commercial.services import closing
from emc_planner.commercial.services import version as version_service

PLAN = "Commercial Planner"
DEAL = "CRM Deal"
BID_TYPE = "Bid"
WON_TYPE = "External"  # ERPNext's own project type for client work


# ------------------------------------------------------------------ the Deal side
def deal_changed(deal, method=None):
	"""CRM Deal on_update: a job is opened by its quotation (create_planner), so a Deal only cancels or reopens one."""
	if not deal.has_value_changed("status"):
		return
	kind = frappe.db.get_value("CRM Deal Status", deal.status, "type")
	if kind == "Lost":
		cancel_job(deal)
	elif kind in ("Ongoing", "Won") and job_project(deal.name):
		open_job(deal)  # reopens a job that a lost Deal cancelled


def project_flow():
	"""Deal -> Quotation -> Project flow (docs/project-home-design.md): on for sites with `project_flow` in site config.
	shortcut: site switch so division keeps the old flow while this is tested, remove it when all sites move."""
	return bool(frappe.conf.get("project_flow"))


def create_planner(quotation):
	"""A quotation starts the job: its Project and plan are made together and linked to the quotation."""
	existing = version_service.get_plan_for("Quotation", quotation.name) or quotation.get("cp_plan")
	if existing:  # a second press changes nothing
		return {"project": frappe.db.get_value(PLAN, existing, "project"), "plan": existing}
	deal = quotation.get("crm_deal")
	if deal:
		project = open_job(frappe.get_doc(DEAL, deal))  # its plan is the bid plan the quotation joins
		quoted = deal_plan_quotation(deal)
		if quoted:  # one plan for each Deal: another quotation is its next round
			plan = version_service.follow_amendment(quotation.name, quoted)
		else:
			plan = version_service.create_plan_from_quotation(quotation.name)
	else:
		plan = version_service.create_plan_from_quotation(quotation.name)
		project = new_project(quotation, plan)
	if not frappe.db.get_value(PLAN, plan, "project"):
		frappe.db.set_value(PLAN, plan, "project", project, update_modified=False)
		version_service.refresh_stage(plan)
	return {"project": project, "plan": plan}


def new_project(quotation, plan):
	"""A quotation with no CRM Deal: a Project for its customer. It joins the quotation's plan, not a new one."""
	frappe.flags.in_job_planner = True  # project_created skips linking, so no second plan is made
	try:
		doc = frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": version_service.new_project_name(plan, quotation, quotation.party_name),
				"project_type": bid_type(),
				"company": quotation.company,
				"customer": quotation.party_name if quotation.quotation_to == "Customer" else None,
			}
		).insert(ignore_permissions=True)
	finally:
		frappe.flags.in_job_planner = False
	return doc.name


def deal_plan_quotation(deal_name):
	"""The quotation the Deal's open plan already follows (None while the plan has none)."""
	return frappe.db.get_value(PLAN, {"crm_deal": deal_name, "status": ["!=", "Cancelled"]}, "quotation")


def job_project(deal_name):
	return frappe.db.get_value("Project", {"crm_deal": deal_name}, "name")


def open_job(deal):
	project = job_project(deal.name)
	if project:
		if frappe.db.get_value("Project", project, "status") == "Cancelled":  # a lost Deal is back in play
			set_project_status(project, "Open", _("Deal {0} reopened").format(deal.name))
			reopen_quotations(deal)
		return project
	doc = frappe.get_doc(
		{
			"doctype": "Project",
			"project_name": f"{deal.organization_name or deal.organization or deal.lead_name or deal.name} - {deal.name}",
			"project_type": bid_type(),
			"company": job_company(),
			"customer": deal.get("erpnext_customer") or None,
			"crm_deal": deal.name,
		}
	).insert(ignore_permissions=True)  # its after_insert starts the plan (version.link_project)
	plan = version_service.get_plan_for("Project", doc.name)
	if plan:
		frappe.db.set_value(PLAN, plan, {"crm_deal": deal.name, "created_from": "CRM Deal"}, update_modified=False)
		version_service.refresh_stage(plan)
		if deal.get("deal_owner") and not frappe.db.get_value(PLAN, plan, "plan_owner"):
			owned = frappe.get_doc(PLAN, plan)
			owned.plan_owner = deal.deal_owner
			owned.save(ignore_permissions=True)
	deal.db_set("bid_project", doc.name, update_modified=False)  # the deal's link to its job
	deal.add_comment("Comment", _("Bid job opened: Project {0}, plan {1}").format(doc.name, plan or "-"))
	return doc.name


def cancel_job(deal):
	project = job_project(deal.name)
	if not project:
		return
	plan = version_service.get_plan_for("Project", project)
	if plan and frappe.db.get_value(PLAN, plan, "sales_order"):
		deal.add_comment("Comment", _("Deal marked lost, but plan {0} already has a Sales Order: job left open").format(plan))
		return
	reason = ": ".join(filter(None, [_("Deal {0} lost").format(deal.name), deal.lost_reason]))
	set_project_status(project, "Cancelled", reason)
	if project_flow():  # the client said no: its open quotations are lost too
		for name in frappe.get_all("Quotation", {"crm_deal": deal.name, "docstatus": 1, "status": ["in", ("Open", "Replied")]}, pluck="name"):
			frappe.db.set_value("Quotation", name, "status", "Lost")


def reopen_quotations(deal):
	"""The quotations cancel_job marked Lost. One lost in ERPNext has its own reasons and stays lost."""
	for name in frappe.get_all("Quotation", {"crm_deal": deal.name, "docstatus": 1, "status": "Lost"}, pluck="name") if project_flow() else []:
		quotation = frappe.get_doc("Quotation", name)
		if not quotation.lost_reasons:
			quotation.set_status(update=True, status="Open")


def deal_won(order):
	"""A submitted Sales Order wins its Deal (project flow only)."""
	plan = version_service.get_plan_for("Sales Order", order.name)
	deal = project_flow() and plan and frappe.db.get_value(PLAN, plan, "crm_deal")
	if not deal:
		return
	doc = frappe.get_doc(DEAL, deal)
	won = frappe.get_all("CRM Deal Status", {"type": "Won"}, pluck="name", order_by="position asc", limit=1)
	if won and frappe.db.get_value("CRM Deal Status", doc.status, "type") != "Won":
		doc.status = won[0]
		doc.save(ignore_permissions=True)
		doc.add_comment("Comment", _("Won: Sales Order {0} submitted").format(order.name))


def bid_type():
	return project_type(BID_TYPE)


def project_type(name):
	if not frappe.db.exists("Project Type", name):
		frappe.get_doc({"doctype": "Project Type", "project_type": name}).insert(ignore_permissions=True)
	return name


def job_company():
	company = None
	if frappe.db.exists("DocType", "ERPNext CRM Settings"):
		company = frappe.db.get_single_value("ERPNext CRM Settings", "erpnext_company")
	company = company or frappe.defaults.get_user_default("Company") or frappe.db.get_single_value("Global Defaults", "default_company")
	if not company:
		frappe.throw(_("Set a default Company (or the Company in ERPNext CRM Settings) to open bid jobs"))
	return company


# ------------------------------------------------------- Quotation and Sales Order
def give_plan_to(plan, user):
	"""The owner works on the plan, as Frappe CRM does for a Deal Owner: assigned it, and shared it to edit when
	their role alone would not let them."""
	from frappe import share
	from frappe.desk.form import assign_to

	if not frappe.has_permission(PLAN, "write", doc=plan, user=user):
		share.add_docshare(PLAN, plan.name, user, read=1, write=1, flags={"ignore_share_permission": True})
	if not frappe.db.exists("ToDo", {"reference_type": PLAN, "reference_name": plan.name, "allocated_to": user, "status": "Open"}):
		assign_to._add({"assign_to": [user], "doctype": PLAN, "name": plan.name, "description": _("Own commercial plan {0}").format(plan.name)}, ignore_permissions=True)


def bid_plan(quotation):
	"""The plan this quotation joins while that plan has no quotation of its own yet: the one it was made for
	from the planner (cp_plan), else the plan of its Deal."""
	waiting = {"quotation": ["is", "not set"], "status": ["!=", "Cancelled"]}
	own = quotation.get("cp_plan") and frappe.db.get_value(PLAN, {"name": quotation.cp_plan, **waiting}, "name")
	if own:
		return own
	deal = quotation.get("crm_deal")
	if not deal:
		return None
	return frappe.db.get_value(PLAN, {"crm_deal": deal, **waiting}, "name")


def new_quotation_values(plan):
	"""The values a new Desk Quotation starts with, so it joins this plan, which has none yet."""
	doc = frappe.get_doc(PLAN, plan)
	doc.check_permission("write")
	if doc.quotation:
		frappe.throw(_("Plan {0} already has Quotation {1}.").format(plan, doc.quotation))
	values = {"cp_plan": doc.name, "company": doc.company, "currency": doc.currency, "crm_deal": doc.get("crm_deal")}
	if doc.customer:
		values.update(quotation_to="Customer", party_name=doc.customer)
	return {key: value for key, value in values.items() if value}


def order_cost_center(order):
	"""The cost center a won order's Project starts with: its department's Payroll Cost Center. None when the
	department has none, or has one its company cannot post to; the Project then keeps ERPNext's default."""
	department = order.get("department")  # a site field, as payroll_cost_center is HRMS's: neither is on every site
	if not department or not frappe.get_meta("Department").has_field("payroll_cost_center"):
		return None
	center = frappe.db.get_value("Department", department, "payroll_cost_center")
	return center and frappe.db.get_value("Cost Center", {"name": center, "company": order.company, "is_group": 0, "disabled": 0}, "name")


def adopt_bid_project(order):
	"""A won Sales Order runs on the bid's Project instead of a new one. True when it did."""
	plan = version_service.get_plan_for("Sales Order", order.name)
	project = plan and frappe.db.get_value(PLAN, plan, "project")
	if not project or frappe.db.get_value("Project", project, "sales_order"):
		return False
	doc = frappe.get_doc("Project", project)
	doc.sales_order = order.name
	doc.customer = doc.customer or order.customer
	doc.cost_center = doc.cost_center or order_cost_center(order)  # never over a user's choice
	if doc.project_type == BID_TYPE:
		doc.project_type = project_type(WON_TYPE)
	doc.save(ignore_permissions=True)
	order.db_set("project", project, update_modified=False)
	version_service.refresh_stage(plan)
	return True


# ------------------------------------------------------------ one status, two sides
def set_project_status(project, status, note):
	doc = frappe.get_doc("Project", project)
	if doc.status != status:
		doc.status = status
		doc.save(ignore_permissions=True)  # project_changed moves the plan with it
		doc.add_comment("Info", note)


def project_changed(project, method=None):
	"""Project on_update: its plan is cancelled and reopened with it, and completed work starts settling."""
	if not project.has_value_changed("status"):
		return
	plan = version_service.get_plan_for("Project", project.name)
	if plan:
		was = frappe.db.get_value(PLAN, plan, "status")
		stopped = ("Cancelled",) if project.get("ep_closing_status") == closing.CLOSED else ("Cancelled", "Closed")
		if project.status != was and (project.status == "Cancelled" or (project.status == "Open" and was in stopped)):
			frappe.db.set_value(PLAN, plan, "status", project.status)
			frappe.get_doc(PLAN, plan).add_comment("Info", _("Project {0} set to {1}").format(project.name, project.status))
		version_service.refresh_stage(plan)
	guarded(lambda: closing.follow(project.name))


def plan_changed(plan, method=None):
	"""Commercial Planner on_update: its Project is cancelled and reopened with it. A job closes in one place only."""
	if not plan.project or not plan.has_value_changed("status"):
		return
	status, stage = frappe.db.get_value("Project", plan.project, ["status", "ep_closing_status"])
	if (plan.status == "Closed") != (stage == closing.CLOSED):
		frappe.throw(_("Close or reopen this job from the closing panel of Project {0}").format(plan.project))
	if plan.status == "Cancelled" or (plan.status == "Open" and status == "Cancelled"):
		set_project_status(plan.project, plan.status, _("Plan {0} set to {1}").format(plan.name, plan.status))


# --------------------------------------------------------------------- close job
def blockers(project):
	"""What still stops this job from closing, as readable lines (empty: ready to close)."""
	return closing.open_lines(project)


def close_job(project, reason=None):
	"""Close the Project and its plan. With a reason, money still open does not stop it; unfinished work always does."""
	require_closer()
	reason = (reason or "").strip()
	frappe.db.get_value("Project", project, "name", for_update=True)  # one close at a time
	state = closing.get_state(project)
	if state["stage"] in (closing.CLOSED, "Cancelled"):
		frappe.throw(_("Project {0} is already {1}").format(project, _(state["stage"]).lower()))
	problems = [closing.line(check) for check in state["checks"] if not check["done"]]
	unfinished = any(check["key"] == "work" and not check["done"] for check in state["checks"])
	if problems and (unfinished or not reason):
		frappe.throw("<br>".join(problems), title=_("This job cannot close yet"))
	set_project_status(project, "Completed", _("Work completed"))  # a project without tasks is completed by closing it
	closing.store(project, closing.CLOSED, _("{0} of {1}").format(state["done"], state["total"]))
	note = [_("Job closed")] + ([_("Reason: {0}").format(frappe.utils.escape_html(reason))] if reason else [])
	# every project user reads the Project: the open amounts go on the plan only
	still_open = [_("Still open: {0}").format(check["label"]) for check in state["checks"] if not check["done"]]
	frappe.get_doc("Project", project).add_comment("Info", "<br>".join(note + still_open))
	return set_plan_status(project, "Closed", "<br>".join(note + problems))


def reopen_job(project, reason):
	require_closer()
	reason = (reason or "").strip()
	if not reason:
		frappe.throw(_("A reason is required to reopen a job"))
	if frappe.db.get_value("Project", project, "ep_closing_status", for_update=True) != closing.CLOSED:
		frappe.throw(_("Project {0} is not closed").format(project))
	closing.store(project, None, None)
	closing.follow(project)
	note = _("Job reopened: {0}").format(frappe.utils.escape_html(reason))
	frappe.get_doc("Project", project).add_comment("Info", note)
	return set_plan_status(project, "Open", note)


def require_closer():
	if not closing.can_close():
		frappe.throw(_("Only an Accounts Manager can close or reopen a job"), frappe.PermissionError)


def set_plan_status(project, status, note):
	plan = version_service.get_plan_for("Project", project)
	if plan and frappe.db.get_value(PLAN, plan, "status") != status:
		frappe.db.set_value(PLAN, plan, "status", status)
		version_service.refresh_stage(plan)
		frappe.get_doc(PLAN, plan).add_comment("Info", note)
	return plan


# ------------------------------------------------------------------ setup
def ensure_custom_fields():
	"""Deal links on Project and plan, only on sites where Frappe CRM is installed."""
	if not frappe.db.exists("DocType", DEAL):
		return
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	field = {"fieldname": "crm_deal", "label": "CRM Deal", "fieldtype": "Link", "options": DEAL, "read_only": 1, "no_copy": 1}
	fields = {
		"Project": [{**field, "insert_after": "project_type", "search_index": 1}],
		PLAN: [{**field, "insert_after": "customer", "search_index": 1}],
	}
	if not frappe.db.exists("Custom Field", {"dt": "Quotation", "fieldname": "crm_deal"}):
		# the same field Frappe CRM adds when its ERPNext integration is switched on; quotations find their job by it
		fields["Quotation"] = [{"fieldname": "crm_deal", "label": "Frappe CRM Deal", "fieldtype": "Data", "read_only": 1, "insert_after": "party_name"}]
	# the deal's job, on the Deal itself, so the CRM deal page links to its Project
	fields[DEAL] = [{"fieldname": "bid_project", "label": "Job Project", "fieldtype": "Data", "read_only": 1, "insert_after": "organization"}]
	make_plain(DEAL, "bid_project")
	create_custom_fields(fields, update=True)


def make_plain(doctype, fieldname):
	"""A document that is pointed at must not point back with a Link: neither could be deleted first, and Desk's Delete
	All would take both. Link and Data have the same column, but Custom Field refuses the change."""
	field = frappe.db.get_value("Custom Field", {"dt": doctype, "fieldname": fieldname, "fieldtype": "Link"}, "name")
	if field:
		frappe.db.set_value("Custom Field", field, {"fieldtype": "Data", "options": None})
		frappe.clear_cache(doctype=doctype)
