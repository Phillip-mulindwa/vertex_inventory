// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

frappe.ui.form.on("Phone Line", {
	// header: registered under, SIM type, where the SIM/eSIM is, and per account running on / activated using
	refresh(frm) {
		if (frm.is_new()) return;
		frappe.call("vertex_inventory.screens.phone_line_summary", { name: frm.doc.name }).then(({ message: s }) => {
			if (!s) return;
			const esc = frappe.utils.escape_html;
			const accounts = s.accounts.map((a) => `<div>${esc(a.app)}${a.profile_name ? ` (${esc(a.profile_name)})` : ""}: ${esc(__(a.status))}
				· ${__("Running on")} ${esc(a.running_on_text || __("nothing recorded"))}
				· ${__("Activated using")} ${esc(a.activated_using || __("not recorded"))}</div>`).join("");
			frm.set_intro(`<div><b>${__("Used by")}</b> ${esc(s.used_by)} · <b>${__("Registered under")}</b> ${esc(s.registered_under || __("not recorded"))}
				· <b>${__("SIM type")}</b> ${esc(__(s.sim_type))}</div>
				<div><b>${__("Where")}</b> ${esc(s.sim_where)}</div>${accounts}`, "blue");
		});
	},
	onload(frm) {
		if (frm.is_new()) {
			frappe.db.get_single_value("Inventory Settings", "default_currency").then((c) => {
				if (c) frm.set_value("currency", c);
			});
		}
	},
});
