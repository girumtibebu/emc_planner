frappe.ui.form.on("Project", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Planner"), () => window.planner_overlay.show(`/project-planner/${encodeURIComponent(frm.doc.name)}/items`));
	},
});
