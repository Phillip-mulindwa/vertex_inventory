// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

frappe.ui.form.on("Stock Count", {
	refresh(frm) {
		if (frm.doc.docstatus !== 0 || frm.is_new()) return;
		frm.add_custom_button(__("Scan"), () => scan_loop(frm)).addClass("btn-primary");
	},
});

function scan_loop(frm) {
	const d = new frappe.ui.Dialog({
		title: __("Scan tag, IMEI or line number"),
		fields: [{ fieldname: "code", fieldtype: "Data", label: __("Code"), reqd: 1 },
			{ fieldname: "last", fieldtype: "HTML" }],
		primary_action_label: __("Add"),
		primary_action({ code }) {
			frappe.call("vertex_inventory.vertex_inventory.doctype.stock_count.stock_count.scan",
				{ count: frm.doc.name, code }).then(({ message: m }) => {
				d.fields_dict.last.$wrapper.html(`<p class="text-muted">${frappe.utils.escape_html(m.item)}: ${
					m.already ? __("already scanned") : __(m.result)}</p>`);
				d.set_value("code", "");
				frm.reload_doc();
			});
		},
	});
	d.show();
}
