import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from emc_planner.planner import access
from emc_planner.planner.filters import validate_filters, validate_group_by, validate_order_by

KINDS = {"EMC Planner View": "view", "EMC Planner Page": "page", "EMC Planner Datasheet": "datasheet"}


class EMCPlannerView(Document):
	"""Saved filters, grouping and layout over the work items of one project (or of every project of a type)."""

	def validate(self):
		if bool(self.project) == bool(self.project_type):
			frappe.throw(_("Set either a Project or a Project Type."))
		validate_filters(frappe.parse_json(self.filters) or [])
		validate_group_by(self.group_by)
		validate_order_by(self.order_by)
		check_lock(self)

	def before_print(self, settings=None):
		from emc_planner.planner.share import print_table

		self.print_table = print_table(self)

	def print_calendar(self):
		"""For print formats: the view as a calendar, on the date that was on screen."""
		from emc_planner.planner.view_charts import calendar

		project = self.flags.planner_project or self.project
		return calendar(project, self, (self.flags.planner_screen or {}).get("date")) if project else None

	def print_gantt(self):
		"""For print formats: the view as a Gantt chart, with the lanes that were closed on screen closed."""
		from emc_planner.planner.view_charts import gantt

		project = self.flags.planner_project or self.project
		return gantt(project, self, (self.flags.planner_screen or {}).get("collapsed")) if project else None

	def on_trash(self):
		if self.get("is_locked") and not can_lock(self):
			frappe.throw(_("This view is locked. Only its owner can delete it."))


def can_lock(doc, user=None):
	"""The owner (or a Planner Manager) locks, unlocks and edits a locked view or page."""
	user = user or frappe.session.user
	return doc.owner == user or access.is_manager(user)


def check_lock(doc):
	"""For a view, page or datasheet: judged by the stored owner, which the caller cannot choose."""
	before = doc.get_doc_before_save()
	if not before or can_lock(before):
		return
	# get(): on a document, .is_locked is Frappe's own file lock, not this field
	if before.get("is_locked"):
		frappe.throw(_("This {0} is locked. Only its owner can change or unlock it.").format(KINDS[doc.doctype]))
	if cint(doc.get("is_locked")):
		frappe.throw(_("Only its owner can lock this {0}.").format(KINDS[doc.doctype]))


def has_permission(doc, ptype=None, user=None):
	from emc_planner.planner import job_access

	user = user or frappe.session.user
	for view in job_access.stored_and_new(doc, ["project", "is_personal", "owner"]):
		if view.is_personal and view.owner != user:
			return False
		# template views are shared configuration
		allowed = job_access.can_open_job(view.project, ptype, user) if view.project else ptype == "read" or access.is_manager(user)
		if not allowed:
			return False
	return True


def get_permission_query_conditions(user=None):
	from emc_planner.planner import job_access

	user = user or frappe.session.user
	conditions = f"(`tabEMC Planner View`.is_personal = 0 or `tabEMC Planner View`.owner = {frappe.db.escape(user)})"
	jobs = job_access.edit_jobs_sql("`tabEMC Planner View`.project", user)
	return f"{conditions} and (ifnull(`tabEMC Planner View`.project, '') = '' or {jobs})" if jobs else conditions
