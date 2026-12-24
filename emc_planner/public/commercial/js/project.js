frappe.ui.form.on("Project", {
	refresh(frm) {
		// a Phase field means the project flow (emc_utils) owns closing, with its owner-only Close project
		if (frm.is_new() || frm.fields_dict.phase) return;
		frm.add_custom_button(__("Closing"), () => show_closing(frm));
	},
});

/** The closing panel, as in the planner: what is done, what remains, and close or reopen for an Accounts Manager. */
function show_closing(frm) {
	const call = (method, args) =>
		frappe
			.call({ method: `emc_planner.commercial.api.job.${method}`, type: "POST", args: { project: frm.doc.name, ...args }, freeze: true })
			.then(({ message }) => message);
	const dialog = new frappe.ui.Dialog({ title: __("Closing"), fields: [{ fieldtype: "HTML", fieldname: "state" }] });
	const act = (method, args) =>
		call(method, args).then(() => {
			dialog.hide();
			frm.reload_doc();
		});
	const ask = (title, label, method) =>
		frappe.prompt({ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 }, ({ reason }) => act(method, { reason }), title, label);

	call("closing_state").then((state) => {
		dialog.fields_dict.state.$wrapper.html(closing_html(state));
		const unfinished = state.checks.some((check) => check.key === "work" && !check.done);
		if (state.can_close && state.stage === "Closed") {
			dialog.set_primary_action(__("Reopen"), () => ask(__("Reopen this job"), __("Reopen"), "reopen"));
		} else if (state.can_close && state.stage !== "Cancelled" && !unfinished) {
			if (state.done === state.total) dialog.set_primary_action(__("Close project"), () => act("close"));
			else dialog.set_primary_action(__("Close with a reason"), () => ask(__("Close with money still open"), __("Close"), "close"));
		}
		dialog.show();
	});
}

function closing_html(state) {
	const esc = frappe.utils.escape_html;
	const row = (check, icon) => `
		<div class="flex justify-between py-2 border-top" style="gap: 12px">
			<div>${icon} ${esc(check.label)}
				<div class="small">${check.links.map((link) => `<a href="${esc(link.url)}" target="_blank" class="text-muted mr-2">${esc(link.name)}</a>`).join("")}</div>
			</div>
			<div class="text-right ${check.done ? "text-muted" : ""}">${esc(check.detail)}</div>
		</div>`;
	const required = [...state.checks].sort((a, b) => a.done - b.done).map((check) => row(check, check.done ? "✓" : "○")).join("");
	const reminders = state.reminders.map((check) => row(check, "·")).join("");
	return `
		<p><strong>${esc(__(state.stage))}</strong></p>
		${required ? `<div class="text-muted mb-1">${esc(__("Required, {0} of {1} done", [state.done, state.total]))}</div>${required}` : ""}
		${reminders ? `<div class="text-muted mt-4 mb-1">${esc(__("Reminders, these do not stop closing"))}</div>${reminders}` : ""}`;
}
