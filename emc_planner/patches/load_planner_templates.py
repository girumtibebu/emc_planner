"""Load the planner templates, datasheets and page categories shipped with the app.

These were made on production under the old project_planner doctypes. The names map to the
EMC Planner doctypes, which keep the same fields. A record that already exists is left alone,
so editing a template on a site is not overwritten when the patch runs again.
"""

import json
from pathlib import Path

import frappe

DATA = Path(__file__).with_name("planner_templates.json")
RENAMES = {
	"Planner Template": "EMC Planner Template",
	"Planner List Template": "EMC Planner List Template",
	"Planner Datasheet": "EMC Planner Datasheet",
	"Planner List Type": "EMC Planner List Type",
	"Planner Page Category": "EMC Planner Page Category",
}


def execute():
	rows_by_type = json.loads(DATA.read_text(encoding="utf-8"))
	for old, rows in rows_by_type.items():
		doctype = RENAMES[old]
		columns = set(frappe.db.get_table_columns(doctype))
		for row in rows:
			if frappe.db.exists(doctype, row["name"]):
				continue
			values = {key: value for key, value in row.items() if key in columns}
			values["doctype"] = doctype
			# keep the name, owner and dates from production
			frappe.get_doc(values).db_insert()
		frappe.db.commit()
