// The Project list's status badge: once the work is completed it says how far the money is, e.g. "Settling, 3 of 5".
(() => {
	const settings = (frappe.listview_settings["Project"] = frappe.listview_settings["Project"] || {});
	const status_indicator = settings.get_indicator;
	const colour = { Settling: "orange", "Ready to close": "blue", Closed: "green" };
	settings.add_fields = [...(settings.add_fields || []), "ep_closing_status", "ep_closing_progress"];
	settings.get_indicator = (doc) => {
		const stage = doc.ep_closing_status;
		if (!stage) return status_indicator && status_indicator(doc);
		const label = stage === "Settling" && doc.ep_closing_progress ? `${__(stage)}, ${doc.ep_closing_progress}` : __(stage);
		return [label, colour[stage], `ep_closing_status,=,${stage}`];
	};
})();
