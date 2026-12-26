// Planner overlay: a planner opens full-screen on the desk document, keeping the desk underneath.
// The open planner's address is kept for this tab, so a reload (Ctrl+R) reopens it.
// A planner's Back to desk posts {type: "cp:close"} to the desk, which closes the overlay.
window.planner_overlay = {
	show(url) {
		this.close(false);
		const box = document.createElement("div");
		box.id = "planner-overlay";
		box.style.cssText = "position:fixed;inset:0;z-index:1050;background:var(--bg-color,#fff)";
		const frame = document.createElement("iframe");
		frame.src = url;
		frame.title = __("Planner");
		frame.style.cssText = "border:0;width:100%;height:100%";
		box.appendChild(frame);
		document.body.appendChild(box);
		this.remember(url);
	},
	close(forget = true) {
		document.getElementById("planner-overlay")?.remove();
		if (forget) this.remember(null);
	},
	remember(url) {
		try {
			if (url) sessionStorage.setItem("planner-overlay", url);
			else sessionStorage.removeItem("planner-overlay");
		} catch {
			// storage may be refused; the planner then just does not come back after a reload
		}
	},
	restore() {
		// a page that the planner opens in a new tab gets a copy of this tab's storage: that is no reload
		if (performance.getEntriesByType("navigation")[0]?.type === "navigate") return this.remember(null);
		const url = sessionStorage.getItem("planner-overlay");
		if (url && url.startsWith("/") && !document.getElementById("planner-overlay")) this.show(url);
	},
};

window.addEventListener("message", (e) => {
	if (e.origin !== window.location.origin) return;
	if (e.data?.type === "cp:close") window.planner_overlay.close();
	// a linked document: show it in the desk under the overlay
	const { doctype, name } = e.data?.type === "planner:open-doc" ? e.data : {};
	if (typeof doctype === "string" && typeof name === "string" && doctype && name) {
		window.planner_overlay.close();
		frappe.set_route("Form", doctype, name);
	}
	// a new document, filled in by the planner (a plan's first Quotation): show its form under the overlay
	if (e.data?.type === "planner:new-doc" && typeof e.data.doctype === "string" && e.data.doctype) {
		const values = e.data.values && typeof e.data.values === "object" ? e.data.values : {};
		window.planner_overlay.close();
		frappe.new_doc(e.data.doctype, values);
	}
});

// The planner moves between pages inside the frame (e.g. Commercial -> Technical) without telling the desk:
// on reload, keep the page it is on now, not the one it was opened with.
window.addEventListener("pagehide", () => {
	const frame = document.querySelector("#planner-overlay iframe");
	try {
		const at = frame?.contentWindow?.location;
		if (at && at.origin === window.location.origin) window.planner_overlay.remember(at.pathname + at.search);
	} catch {
		// a frame on another origin cannot be read; the opening address stays
	}
});

// after the desk has drawn its page, bring back the planner that was open before the reload
window.addEventListener("load", () => setTimeout(() => window.planner_overlay.restore(), 300));
