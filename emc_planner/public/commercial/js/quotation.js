frappe.ui.form.on("Quotation", {
	refresh(frm) {
		commercial_planning.show_sync_notice(frm);
		link_plan(frm);
		add_planner_button(frm);
		keep_plan_in_template(frm);
		if (!frm._cp_plan_focus) {
			frm._cp_plan_focus = true;
			window.addEventListener("focus", () => link_plan(frm));
		}
	},
});

/** Planner: the one button on a quotation. With no planner yet it creates this quotation's Project and commercial
 *  plan together, then opens the plan in the planner overlay. */
function add_planner_button(frm) {
	if (frm.is_new() || frm.doc.docstatus === 2) return;
	const openPlan = (plan) =>
		window.planner_overlay.show(`/commercial-planning/plan/${encodeURIComponent(plan)}/plan?from=Quotation&name=${encodeURIComponent(frm.doc.name)}`);
	const planFor = () => frappe.call({ method: "emc_planner.commercial.api.planning.plan_for", args: { doctype: "Quotation", name: frm.doc.name } });
	planFor().then((r) => {
		frm.add_custom_button(__("Planner"), () => {
			if (r.message) return openPlan(r.message);
			frappe.call({
				method: "emc_planner.commercial.api.job.create_planner",
				args: { quotation: frm.doc.name },
				freeze: true,
				callback: () =>
					planFor().then((again) => {
						if (!again.message) return frappe.msgprint(__("The planner could not be created."));
						frappe.show_alert({ message: __("Planner created"), indicator: "green" });
						frm.reload_doc();
						openPlan(again.message);
					}),
			});
		});
	});
}

/** A plan opened on this quotation after the form loaded: keep the form's link current, so Save as Template captures it. */
function link_plan(frm) {
	if (frm.is_new()) return;
	frappe.call({
		method: "emc_planner.commercial.api.planning.plan_for",
		args: { doctype: "Quotation", name: frm.doc.name },
		callback: (r) => {
			if (r.message && frm.doc.cp_plan !== r.message) frm.doc.cp_plan = r.message;
		},
	});
}

/** Save as Template copies only the fields the form's doctype metadata lists; add the plan link explicitly. */
function keep_plan_in_template(frm) {
	const manager = frm.toolbar && frm.toolbar.template_manager;
	if (!manager || manager._cp_plan_kept) return;
	manager._cp_plan_kept = true;
	const capture = manager._capture_template_data;
	manager._capture_template_data = function () {
		const data = capture.call(this);
		if (data && frm.doc.cp_plan) data.cp_plan = frm.doc.cp_plan;
		return data;
	};
}
