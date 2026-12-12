"""One job from the first pitch to closing.

A Frappe CRM Deal that leaves its first (Open) status opens the job: a Bid Project (briefs, tasks and pages
for the technical inputs live there) and its plan (costing). The Quotation and Sales Order made from the
Deal join that same plan and Project, so nothing is typed twice. A lost Deal cancels both. The Project and
its plan keep one status: closing, cancelling or reopening either side does the same to the other."""

import frappe
from frappe import _
from frappe.utils import flt, get_link_to_form

from emc_planner.commercial.services import version as version_service

PLAN = "Commercial Planner"
DEAL = "CRM Deal"
BID_TYPE = "Bid"
WON_TYPE = "External"  # ERPNext's own project type for client work
PLAN_STATUS = {"Open": "Open", "Completed": "Closed", "Cancelled": "Cancelled"}  # Project -> plan
PROJECT_STATUS = {plan: project for project, plan in PLAN_STATUS.items()}  # plan "On Hold" has no Project twin
OPEN_RENTAL = ("Booked", "Checked out")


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
		project = new_project(quotation)
	if not frappe.db.get_value(PLAN, plan, "project"):
		frappe.db.set_value(PLAN, plan, "project", project, update_modified=False)
		version_service.refresh_stage(plan)
	return {"project": project, "plan": plan}


def new_project(quotation):
	"""A quotation with no CRM Deal: a Project for its customer. It joins the quotation's plan, not a new one."""
	frappe.flags.in_job_planner = True  # project_created skips linking, so no second plan is made
	try:
		doc = frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": f"{quotation.party_name or quotation.name} - {quotation.name}",
				"project_type": bid_type(),
				"company": quotation.company,
				"customer": quotation.party_name if quotation.quotation_to == "Customer" else None,
				"expected_end_date": quotation.valid_till,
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
		return project
	doc = frappe.get_doc(
		{
			"doctype": "Project",
			"project_name": f"{deal.organization_name or deal.organization or deal.lead_name or deal.name} - {deal.name}",
			"project_type": bid_type(),
			"company": job_company(),
			"customer": deal.get("erpnext_customer") or None,
			"crm_deal": deal.name,
			"expected_end_date": deal.expected_closure_date,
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


def adopt_bid_project(order):
	"""A won Sales Order runs on the bid's Project instead of a new one. True when it did."""
	plan = version_service.get_plan_for("Sales Order", order.name)
	project = plan and frappe.db.get_value(PLAN, plan, "project")
	if not project or frappe.db.get_value("Project", project, "sales_order"):
		return False
	doc = frappe.get_doc("Project", project)
	doc.sales_order = order.name
	doc.customer = doc.customer or order.customer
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
	"""Project on_update: its plan takes the same status."""
	target = PLAN_STATUS.get(project.status)
	if not target or not project.has_value_changed("status"):
		return
	plan = version_service.get_plan_for("Project", project.name)
	if plan and frappe.db.get_value(PLAN, plan, "status") != target:
		frappe.db.set_value(PLAN, plan, "status", target)
		version_service.refresh_stage(plan)
		frappe.get_doc(PLAN, plan).add_comment("Info", _("Project {0} set to {1}").format(project.name, project.status))


def plan_changed(plan, method=None):
	"""Commercial Planner on_update: its Project takes the same status."""
	target = PROJECT_STATUS.get(plan.status)
	if target and plan.project and plan.has_value_changed("status"):
		set_project_status(plan.project, target, _("Plan {0} set to {1}").format(plan.name, plan.status))


# --------------------------------------------------------------------- close job
def blockers(project):
	"""What still stops this job from closing, as readable lines (empty: ready to close)."""
	plan = version_service.get_plan_for("Project", project)
	problems = []
	orders = set(frappe.get_all("Sales Order", {"project": project, "docstatus": 1}, pluck="name"))
	if plan and frappe.db.get_value(PLAN, plan, "sales_order"):
		orders.add(frappe.db.get_value(PLAN, plan, "sales_order"))
	for order in sorted(orders):
		billed, status = frappe.db.get_value("Sales Order", order, ["per_billed", "status"])
		if flt(billed) < 100 and status not in ("Closed", "Completed"):
			problems.append(_("Sales Order {0} is {1}% invoiced").format(link("Sales Order", order), flt(billed, 0)))
	if plan:
		from emc_planner.commercial.services import actuals

		actuals.sync(plan)
		for row in frappe.get_all(
			"Commercial Planner Actual",
			{"planning": plan, "basis": "Committed", "amount": [">", 0]},
			["source_doctype", "source_name", "amount"],
		):
			problems.append(_("{0} {1} still has {2} not invoiced").format(_(row.source_doctype), link(row.source_doctype, row.source_name), flt(row.amount, 2)))
	for sheet in frappe.get_all("Timesheet", {"parent_project": project, "docstatus": 0}, pluck="name"):
		problems.append(_("Timesheet {0} is not submitted").format(link("Timesheet", sheet)))
	if frappe.db.exists("DocType", "EMC Planner Page"):
		for page in frappe.get_all("EMC Planner Page", {"project": project, "list_status": ["in", OPEN_RENTAL]}, ["name", "title", "list_status"]):
			problems.append(_("Equipment list {0} is {1}, not returned").format(page.title, page.list_status.lower()))
		if not frappe.db.exists("EMC Planner Page", {"project": project, "page_kind": "Debrief"}):
			problems.append(_("No debrief page yet"))
	return problems


def close_job(project):
	problems = blockers(project)
	if problems:
		frappe.throw("<br>".join(problems), title=_("This job cannot close yet"))
	set_project_status(project, "Completed", _("Job closed"))
	return version_service.get_plan_for("Project", project)


def link(doctype, name):
	return get_link_to_form(doctype, name)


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
	fields[DEAL] = [{"fieldname": "bid_project", "label": "Job Project", "fieldtype": "Link", "options": "Project", "read_only": 1, "insert_after": "organization"}]
	create_custom_fields(fields, update=True)
