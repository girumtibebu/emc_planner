"""Copy plans and pages from the old Commercial Planning and Project Planner tables.

Run this before the old apps are uninstalled. Rows keep their names. Only columns that
both tables have are copied, so fields the new doctypes dropped are not copied. Rows that
already exist are skipped, so the patch is safe to run again. A pair is skipped when
either table is missing.
"""

import frappe

# old doctype -> new doctype. Child rows point at their parent by doctype name, so both change.
DOCTYPES = {
	"Commercial Planning": "Commercial Planner",
	"Commercial Planning Item": "Commercial Planner Item",
	"Commercial Planning Item Link": "Commercial Planner Item Link",
	"Commercial Planning Version": "Commercial Planner Version",
	"Planner Page": "EMC Planner Page",
	"Planner View": "EMC Planner View",
	"Planner List Line": "EMC Planner List Line",
	"Planner Property": "EMC Planner Property",
}


def execute():
	for old, new in DOCTYPES.items():
		if table_pair_exists(old, new):
			copy_rows(old, new)
	point_children_at_new_parents()
	frappe.db.commit()


def table_pair_exists(old, new):
	# uncached: the table list can be stale right after a migrate or a manual copy
	return frappe.db.table_exists(old, cached=False) and frappe.db.table_exists(new, cached=False)


def copy_rows(old, new):
	columns = shared_columns(old, new)
	names = ", ".join(f"`{column}`" for column in columns)
	# INSERT IGNORE skips rows whose name already exists in the new table
	frappe.db.sql(f"INSERT IGNORE INTO `tab{new}` ({names}) SELECT {names} FROM `tab{old}`")


def shared_columns(old, new):
	new_columns = set(frappe.db.get_table_columns(new))
	return [column for column in frappe.db.get_table_columns(old) if column in new_columns]


def point_children_at_new_parents():
	for old, new in DOCTYPES.items():
		for target in DOCTYPES.values():
			if has_parent_type(target):
				frappe.db.sql(
					f"UPDATE `tab{target}` SET parenttype = %s WHERE parenttype = %s",
					(new, old),
				)


def has_parent_type(doctype):
	return frappe.db.table_exists(doctype, cached=False) and "parenttype" in frappe.db.get_table_columns(doctype)
