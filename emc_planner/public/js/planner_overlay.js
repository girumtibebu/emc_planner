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
		const url = sessionStorage.getItem("planner-overlay");
		if (url && url.startsWith("/") && !document.getElementById("planner-overlay")) this.show(url);
	},
};

window.addEventListener("message", (e) => {
	if (e.origin === window.location.origin && e.data?.type === "cp:close") window.planner_overlay.close();
});

// after the desk has drawn its page, bring back the planner that was open before the reload
window.addEventListener("load", () => setTimeout(() => window.planner_overlay.restore(), 300));
