// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

frappe.ui.form.on("Inventory Asset", {
	onload(frm) {
		if (frm.is_new()) {
			frappe.db.get_single_value("Inventory Settings", "default_currency").then((c) => {
				if (c) frm.set_value("currency", c);
			});
		}
	},
});

// "Numbers activated on this phone": read-only, filled from the server on load
frappe.ui.form.on("Inventory Asset", {
	refresh(frm) {
		const field = frm.fields_dict.activated_numbers_html;
		if (!field || frm.is_new()) return;
		const rows = (frm.doc.__onload || {}).activated_numbers || [];
		const esc = frappe.utils.escape_html;
		const link = (dt, name) => (name ? `<a href="/app/${frappe.router.slug(dt)}/${encodeURIComponent(name)}">${esc(name)}</a>` : "");
		field.$wrapper.html(rows.length
			? `<table class="table table-bordered table-sm"><thead><tr><th>${__("Number")}</th><th>${__("App")}</th>
				<th>${__("Status")}</th><th>${__("Running on")}</th><th>${__("SIM now")}</th></tr></thead><tbody>
				${rows.map((r) => `<tr><td>${link("Phone Line", r.line)}</td><td>${link("Line Account", r.name)} ${esc(__(r.app))}</td>
					<td>${esc(__(r.status))}</td><td>${link("Inventory Asset", r.running_on)}</td><td>${esc(r.sim_now)}</td></tr>`).join("")}
				</tbody></table>`
			: `<p class="text-muted">${__("No numbers were activated using this phone.")}</p>`);
	},
});
