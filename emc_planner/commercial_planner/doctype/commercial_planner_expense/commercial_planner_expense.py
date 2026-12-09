from frappe.model.document import Document


class CommercialPlannerExpense(Document):
	"""Links a cost line to the Journal Entry drafted for an expense paid on it (see services/finance.py)."""
