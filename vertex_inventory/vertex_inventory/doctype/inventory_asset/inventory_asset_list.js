// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

frappe.listview_settings["Inventory Asset"] = {
	onload(listview) {
		if (!frappe.user.has_role(["Inventory Clerk", "Inventory Manager"])) return;
		listview.page.add_actions_menu_item(__("Print labels"), () => {
			const names = listview.get_checked_items(true);
			if (!names.length) return frappe.msgprint(__("Tick the assets to print labels for."));
			vertex_inventory.labels.open({ names: JSON.stringify(names) });
		}, false);
	},
};
