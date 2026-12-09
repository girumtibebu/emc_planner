// Opens the Commercial Planning workspace (a Vue SPA served by this app) as a full-viewport overlay.
window.commercial_planning = window.commercial_planning || {};

(function (cp) {
	const ROLES = ["Commercial Planner", "Commercial Management", "Projects Manager", "System Manager"];
	const CHANGED_LABELS = { qty: __("qty"), uom: __("unit"), selling: __("selling price") };

	cp.has_access = () => ROLES.some((role) => frappe.user.has_role(role));
	// Where the Projects app runs (emc_utils sets frappe.boot.project_flow), its "Open in Projects" button
	// replaces the Planner menu, and the plan opens in the project's Commercial tab.
	// The Projects app is on hold: planners open from the desk document, so the Planner menu stays.
	cp.in_projects_app = () => false;

	// the Planner button of a linked document: its plan, in the planner overlay
	cp.open_planner = function (frm) {
		frappe.call({ method: "emc_planner.commercial.api.planning.plan_for", args: { doctype: frm.doctype, name: frm.doc.name } }).then((r) => {
			if (!r.message) return frappe.msgprint(__("No planner for this document yet."));
			cp.show_overlay(`/commercial-planning/plan/${encodeURIComponent(r.message)}/plan?from=${encodeURIComponent(frm.doctype)}&name=${encodeURIComponent(frm.doc.name)}`);
		});
	};

	cp.add_button = function (frm) {
		if (frm.is_new() || !cp.has_access() || cp.in_projects_app()) return;
		frm.add_custom_button(__("Planner"), () => cp.open_planner(frm));
	};

	// Documents that reference a plan's Quotation, Sales Order or Project (directly or through an RFQ, PO, invoice...)
	// show the button only when such a plan exists; they never create one.
	cp.LINKED_DOCTYPES = [
		"Request for Quotation", "Supplier Quotation", "Purchase Order", "Purchase Receipt", "Purchase Invoice",
		"Material Request", "Delivery Note", "Sales Invoice", "Payment Entry", "Journal Entry", "Task", "Timesheet",
		"Expense Claim",
	];
	cp.add_linked_button = function (frm) {
		if (frm.is_new() || !cp.has_access() || cp.in_projects_app()) return;
		frappe
			.call({ method: "emc_planner.commercial.api.planning.plan_for", args: { doctype: frm.doctype, name: frm.doc.name } })
			.then((r) => {
				if (r.message && frm.doc.name) frm.add_custom_button(__("Planner"), () => cp.open_planner(frm));
			});
	};
	cp.LINKED_DOCTYPES.forEach((doctype) => frappe.ui.form.on(doctype, { refresh: (frm) => cp.add_linked_button(frm) }));

	// Tell the user when the document has items the plan does not know about (or lost some).
	cp.show_sync_notice = function (frm) {
		if (frm.is_new() || !cp.has_access()) return;
		frappe
			.call({
				method: "emc_planner.commercial.api.planning.sync_summary",
				args: { doctype: frm.doctype, name: frm.doc.name },
			})
			.then((r) => {
				const status = r.message;
				frm._cp_sync = status;
				if (!status || status.in_sync || dismissed_value(frm) === JSON.stringify(status)) return;
				const parts = [];
				if (status.new_items?.length) {
					const names = status.new_items.map((i) => frappe.utils.escape_html(i.label)).join(", ");
					parts.push(__("{0} new item(s) not in Commercial Planner: {1}", [status.new_items.length, names]));
				}
				if (status.removed_items?.length) {
					parts.push(__("{0} planned item(s) no longer on this document", [status.removed_items.length]));
				}
				if (status.changes?.length) {
					parts.push(__("qty, unit or selling price changed on {0} planned item(s)", [status.changes.length]));
				}
				frm.dashboard.add_comment(
					`${parts.join(" · ")} — <a href="#" data-cp-differences>${__("Show differences")}</a> · <a href="#" data-cp-dismiss>${__("Dismiss")}</a>`,
					"orange",
					true
				);
			});
	};

	// One listener for every banner link (the banner's HTML is rebuilt on each refresh).
	document.addEventListener("click", (event) => {
		if (event.target.closest?.("[data-cp-dismiss]")) {
			event.preventDefault();
			remember_dismissed(cur_frm);
			return;
		}
		if (!event.target.closest?.("[data-cp-differences]")) return;
		event.preventDefault();
		if (cur_frm?._cp_sync) cp.show_differences(cur_frm);
	});

	// A dismissed notice stays hidden until the differences change (the stored value is the differences themselves).
	function dismissed_value(frm) {
		try {
			return window.localStorage.getItem(`cp-sync-dismissed:${frm.doc.name}`);
		} catch (e) {
			return null; // storage blocked: the notice shows again
		}
	}

	function remember_dismissed(frm) {
		try {
			window.localStorage.setItem(`cp-sync-dismissed:${frm.doc.name}`, JSON.stringify(frm._cp_sync));
		} catch (e) {
			// storage blocked: nothing to remember
		}
		frm.dashboard.clear_headline();
	}

	// The differences between the document and its plan, with Sync now when the planner can take them.
	cp.show_differences = function (frm) {
		const status = frm._cp_sync;
		const section = (title, rows) =>
			rows.length
				? `<h6>${title}</h6><ul>${rows.map((row) => `<li>${frappe.utils.escape_html(row)}</li>`).join("")}</ul>`
				: "";
		const html = [
			section(__("New on the document (not in the plan)"), status.new_items.map((i) => `${i.label} × ${i.qty}`)),
			section(__("Removed from the document (Sync removes them from the plan)"), status.removed_items.map((i) => i.label || i.name)),
			section(
				__("Changed on the document"),
				status.changes.map((c) => {
					const fields = Object.keys(CHANGED_LABELS).filter((key) => key in c).map((key) => CHANGED_LABELS[key]);
					return `${c.label}: ${fields.join(", ")}`;
				})
			),
		].join("");
		const dialog = new frappe.ui.Dialog({
			title: __("Differences from Commercial Planner"),
			fields: [{ fieldtype: "HTML", options: html }],
			secondary_action_label: __("Open Commercial Planner"),
			secondary_action: () => {
				dialog.hide();
				cp.open(frm);
			},
		});
		if (status.working) {
			dialog.set_primary_action(__("Sync now"), () => {
				frappe
					.call({
						method: "emc_planner.commercial.api.planning.sync_quotation",
						args: { version: status.revision },
						freeze: true,
					})
					.then(() => {
						dialog.hide();
						frm.reload_doc();
					});
			});
		} else {
			dialog.set_message(__("This plan version is locked. Open the Commercial Planner to see it."));
		}
		dialog.show();
	};

// Opens the planner as a full-screen overlay on the desk document; the planner loads this document's plan.
	cp.open = function (frm) {
		frappe
			.call({
				method: "emc_planner.commercial.api.planning.open_for",
				args: { doctype: frm.doctype, name: frm.doc.name },
				freeze: true,
				freeze_message: __("Opening Commercial Planner..."),
			})
			.then((r) => {
				const query = `?from=${encodeURIComponent(frm.doctype)}&name=${encodeURIComponent(frm.doc.name)}`;
				cp.show_overlay(`/commercial-planning/plan/${encodeURIComponent(r.message)}/plan${query}`);
			});
	};

	// one overlay for both planners: the shared helper keeps it across a reload
	cp.show_overlay = function (url) {
		window.planner_overlay.show(url);
	};

	// the planner's Back to desk posts this (see App.vue goToDesk)
	window.addEventListener("message", (e) => {
		if (e.origin === window.location.origin && e.data?.type === "cp:close") document.getElementById("cp-overlay")?.remove();
	});
})(window.commercial_planning);
