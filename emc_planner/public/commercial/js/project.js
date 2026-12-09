frappe.ui.form.on("Project", {
	refresh(frm) {
		add_close_job_button(frm);
	},
});

/** Close job: checks what is still open, then closes the Project and its plan together. */
function add_close_job_button(frm) {
	// a Phase field means the project flow (emc_utils) owns closing, with its owner-only Close project
	if (frm.is_new() || frm.doc.status !== "Open" || !frm.perm[0]?.write || frm.fields_dict.phase) return;
	frm.add_custom_button(__("Close job"), () => {
		frappe
			.call("emc_planner.commercial.api.job.close_check", { project: frm.doc.name })
			.then(({ message: blockers }) => {
				if (blockers?.length) {
					frappe.msgprint({
						title: __("This job cannot close yet"),
						message: blockers.map((line) => `• ${line}`).join("<br>"),
						indicator: "orange",
					});
					return;
				}
				frappe.confirm(__("Close this job? The Project is completed and its commercial plan closed."), () =>
					frappe
						.call({ method: "emc_planner.commercial.api.job.close", args: { project: frm.doc.name }, freeze: true })
						.then(() => frm.reload_doc())
				);
			});
	});
}
