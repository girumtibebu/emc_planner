import frappe

from emc_planner.planner.share import get_shared, share_url


def _script_json(data):
	"""JSON that cannot close its <script> tag or start markup."""
	return frappe.as_json(data).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def _open_url(data):
	"""Signed-in users open the planner itself, which checks their desk access and project permission."""
	if frappe.session.user == "Guest":
		return None
	if data.get("kind") == "Datasheet":
		return f"/project-planner/{data['project']}/datasheets/{data['source_name']}"
	return f"/project-planner/{data['project']}/items"


def get_context(context):
	context.no_cache = 1
	context.show_sidebar = False
	context.shared = get_shared(frappe.form_dict.get("t"))
	if context.shared.get("kind") == "Schedule":
		frappe.local.flags.redirect_location = share_url(frappe.form_dict.t, "Schedule")
		raise frappe.Redirect
	if context.shared.get("kind", "Page") != "Page" and not context.shared.get("error"):
		context.shared["viewer_json"] = _script_json(context.shared)
		context.shared["open_url"] = _open_url(context.shared)
