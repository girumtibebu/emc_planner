"""Keep today's technical planner users working after the planner got its own roles.

Projects Users and Projects Managers used the technical planner through ERPNext's Project permission: they get
Technical Planner. Projects Managers also changed the planner's settings: they get Planner Manager.
Projects Manager no longer opens the commercial planner; give Commercial Planner to those who need it.
"""

import frappe

from emc_planner.planner import access


def execute():
	access.ensure_roles()
	grants = {"Projects User": (access.TECHNICAL,), "Projects Manager": (access.TECHNICAL, access.MANAGER)}
	for source, roles in grants.items():
		users = frappe.get_all("Has Role", filters={"role": source, "parenttype": "User"}, pluck="parent", distinct=True)
		for user in users:
			if user in ("Administrator", "Guest") or not frappe.db.get_value("User", user, "enabled"):
				continue
			have = set(frappe.get_roles(user))
			for role in roles:
				if role not in have:
					frappe.get_doc({"doctype": "Has Role", "parent": user, "parenttype": "User", "parentfield": "roles", "role": role}).db_insert()
	frappe.clear_cache()
