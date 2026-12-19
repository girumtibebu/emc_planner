import frappe

NAME = "Division RFQ sent"  # editable in Desk: Notification list
FIELD = "division_rfq"


def execute():
	"""A Check on the RFQ marks requests that ask only internal divisions (set by the planner).
	Frappe Notification: on submit of such an RFQ, email each supplier's address (the division's Supplier record).
	Created as a normal (not standard) notification, so the team can change the text, recipients and condition in Desk."""
	if not frappe.db.exists("Custom Field", {"dt": "Request for Quotation", "fieldname": FIELD}):
		frappe.get_doc({
			"doctype": "Custom Field",
			"dt": "Request for Quotation",
			"fieldname": FIELD,
			"fieldtype": "Check",
			"label": "Division RFQ",
			"insert_after": "transaction_date",
			"read_only": 1,
		}).insert()
	values = {
		"subject": "Quote requested: {{ doc.name }}",
		"document_type": "Request for Quotation",
		"event": "Submit",
		"enabled": 1,
		"condition": f"doc.{FIELD}",
		"message_type": "HTML",
		"message": "<p>Please quote the items on <b>{{ doc.name }}</b>, due {{ doc.schedule_date }}.</p><p>Open it in Desk and fill in your rates.</p>",
		"recipients": [{"receiver_by_document_field": "email_id,suppliers"}],
	}
	if frappe.db.exists("Notification", NAME):
		doc = frappe.get_doc("Notification", NAME)
		doc.update(values)
		doc.save()
	else:
		doc = frappe.get_doc({"doctype": "Notification", **values})
		doc.name = NAME
		doc.flags.name_set = True
		doc.insert()
