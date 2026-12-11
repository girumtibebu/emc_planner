import frappe
from frappe import _

from emc_planner.commercial.services import permissions
from emc_planner.planner import access

no_cache = 1


def get_context(context):
	# one page for both planners: a user needs access to at least one of them
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=" + frappe.utils.quote(frappe.request.path)
		raise frappe.Redirect
	planners = {"technical": access.can_use_technical(), "commercial": permissions.can_view_plans(), "manager": access.is_manager()}
	if not (planners["technical"] or planners["commercial"]):
		frappe.throw(_("You do not have access to the planners"), frappe.PermissionError)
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


def get_help_links():
	"""External links of the standard Help menu (Navbar Settings); Desk pages and actions are left out."""
	items = frappe.get_single("Navbar Settings").help_dropdown
	return [{"label": _(i.item_label), "route": i.route} for i in items if i.item_type == "Route" and (i.route or "").startswith("http") and not i.hidden]
