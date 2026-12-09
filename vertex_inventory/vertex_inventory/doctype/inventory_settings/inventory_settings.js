// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

// Schedule times are Kampala times. When the site's time zone is something else, show what each
// one is in site time (jobs convert; System Settings is left alone).
frappe.ui.form.on("Inventory Settings", {
	refresh(frm) {
		frappe.call("vertex_inventory.vertex_inventory.doctype.inventory_settings.inventory_settings.schedule_times").then((r) => {
			const d = r.message;
			if (!d) return;
			const rows = d.kampala ? "" : d.times.map((t) => `${frappe.utils.escape_html(t.label)}: ${t.kampala} Kampala = ${t.site} ${frappe.utils.escape_html(d.zone)}`).join("<br>");
			frm.set_intro(`${frappe.utils.escape_html(d.note)}${rows ? `<br>${rows}` : ""}`, d.kampala ? "blue" : "orange");
		});
	},
});
