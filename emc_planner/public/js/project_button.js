frappe.ui.form.on("Project", {
	refresh(frm) {
		if (frm.is_new() || !frappe.user.has_role(["Technical Planner", "Planner Manager", "System Manager"])) return;
		frm.add_custom_button(__("Planner"), () => window.planner_overlay.show(`/project-planner/${encodeURIComponent(frm.doc.name)}/items`));
	},
});
