import frappe
from frappe import _

from emc_planner.commercial.services import permissions
from emc_planner.planner import access, share

no_cache = 1


def get_context(context):
	if token := _route_value("/shared-schedule/", "schedule_token"):  # a public link: no sign-in, and no boot data
		shared = share.get_shared(token)
		if not shared.get("error") and access.can_use_technical() and frappe.has_permission("Project", "read", shared["project"]):
			shared["open_url"] = f"/project-planner/{shared['project']}/schedule"
		context.boot = {"shared_schedule": shared}
		return context
	# one page for both planners: a user needs access to at least one of them
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=" + frappe.utils.quote(frappe.request.full_path.rstrip("?"))  # with ?view=, which names the view
		raise frappe.Redirect
	planners = {"technical": access.can_use_technical(), "commercial": permissions.can_view_plans(), "manager": access.is_manager()}
	if not (planners["technical"] or planners["commercial"]):
		frappe.throw(_("You do not have access to the planners"), frappe.PermissionError)
	if project := _route_value("/schedule-view/", "schedule_project"):
		context.boot = {"shared_schedule": share.schedule_view(project)}
		return context
	context.boot = frappe._dict(
		{
			"csrf_token": frappe.sessions.get_csrf_token(),
			"site_name": frappe.local.site,
			"socketio_port": frappe.conf.socketio_port,
			"frappe_version": frappe.__version__,
			"user": frappe.session.user,
			"user_fullname": frappe.utils.get_fullname(),
			"user_image": frappe.db.get_value("User", frappe.session.user, "user_image"),
			"desk_theme": frappe.db.get_value("User", frappe.session.user, "desk_theme") or "Light",
			"help_links": get_help_links(),
			"planner_access": planners,
		}
	)
	return context


def _route_value(path, key):
	"""The last part of the address, only on that route: a query cannot stand in for it."""
	return frappe.form_dict.get(key) if frappe.request.path.startswith(path) else None


def get_help_links():
	"""External links of the standard Help menu (Navbar Settings); Desk pages and actions are left out."""
	items = frappe.get_single("Navbar Settings").help_dropdown
	return [{"label": _(i.item_label), "route": i.route} for i in items if i.item_type == "Route" and (i.route or "").startswith("http") and not i.hidden]
