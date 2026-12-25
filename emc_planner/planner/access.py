"""Who may use which planner. Roles decide the planner; DocType and User Permissions still decide the records.

- Technical Planner: the technical (project) planner.
- Planner Manager: the technical planner and its settings (library, templates, sidebar groups, locked views).
- Commercial Planner, Commercial Management: the commercial planner (see commercial/services/permissions.py).

System Manager has all of them. A user with both a technical and a commercial role sees both planners.
"""

import frappe
from frappe import _
from frappe.auth import validate_auth

TECHNICAL = "Technical Planner"
MANAGER = "Planner Manager"
ROLES = (TECHNICAL, MANAGER)
MANAGERS = (MANAGER, "System Manager")
TECHNICAL_ROLES = (TECHNICAL, MANAGER, "System Manager")
# opt-in: a user with this role sees only the jobs their department or they are listed on (see job_access)
DEPARTMENT_ROLE = "Planner Department"

API_PREFIX = "emc_planner.planner."
# a public share link works for anyone who has it, signed in or not
OPEN_METHODS = {"emc_planner.planner.share.get_shared"}
METHOD_PATHS = ("/api/method/", "/api/v1/method/", "/api/v2/method/")


def _has_any(roles, user=None):
	return bool(set(roles) & set(frappe.get_roles(user)))


def can_use_technical(user=None):
	return _has_any(TECHNICAL_ROLES, user)


def is_manager(user=None):
	return _has_any(MANAGERS, user)


def require_manager():
	if not is_manager():
		frappe.throw(_("Only a Planner Manager can change the planner's settings."), frappe.PermissionError)


def requested_methods():
	"""What the request names: the method in its path, and `cmd`, which Frappe runs instead of the path when both are there."""
	path = frappe.request.path if getattr(frappe.local, "request", None) else ""
	found = [path[len(prefix) :] for prefix in METHOD_PATHS if path.startswith(prefix)]
	return [*found, frappe.form_dict.get("cmd")]


def gate_technical_api():
	"""before_request: every technical planner call needs a technical role.

	Guests are left to each method's own allow_guest, so a signed-out share link still works."""
	if not any(isinstance(m, str) and m.startswith(API_PREFIX) and m not in OPEN_METHODS for m in requested_methods()):
		return
	if frappe.session.user == "Guest" and frappe.get_request_header("Authorization"):
		validate_auth()  # Frappe signs an API key or token in only after this hook
	if frappe.session.user == "Guest" or can_use_technical():
		return
	frappe.throw(_("You do not have access to the technical planner."), frappe.PermissionError)


def ensure_roles():
	for role in (*ROLES, DEPARTMENT_ROLE):
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)
	ensure_department_permissions()
	ensure_manager_read()


def ensure_manager_read():
	"""Planner Manager reads every Project and Task. Its rights are plain Frappe role rights, so no app check is needed."""
	from frappe.permissions import add_permission, update_permission_property

	for doctype in ("Project", "Task"):
		if frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": MANAGER, "permlevel": 0, "if_owner": 0}):
			continue
		add_permission(doctype, MANAGER, 0)
		update_permission_property(doctype, MANAGER, 0, "read", 1, validate=False)
		frappe.clear_cache(doctype=doctype)


def ensure_department_permissions():
	"""Planner Department reads and edits Projects and Tasks. A controller can only deny, so the job check decides which ones."""
	from frappe.permissions import add_permission, update_permission_property

	for doctype in ("Project", "Task"):
		if frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": DEPARTMENT_ROLE, "permlevel": 0, "if_owner": 0}):
			continue
		add_permission(doctype, DEPARTMENT_ROLE, 0)
		for ptype in ("read", "write"):
			update_permission_property(doctype, DEPARTMENT_ROLE, 0, ptype, 1, validate=False)
		frappe.clear_cache(doctype=doctype)
