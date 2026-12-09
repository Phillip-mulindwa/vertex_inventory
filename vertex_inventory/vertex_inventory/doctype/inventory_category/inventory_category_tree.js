frappe.treeview_settings["Inventory Category"] = {
	breadcrumb: "Vertex Inventory",
	title: __("Inventory Categories"),
	get_tree_root: false,
	root_label: "All Inventory Categories",
	get_tree_nodes: "frappe.desk.treeview.get_children",
	ignore_fields: ["parent_inventory_category"],
	fields: [
		{ fieldtype: "Data", fieldname: "category_name", label: __("Category name"), reqd: true },
		{ fieldtype: "Select", fieldname: "tracking", label: __("Tracking"), options: "Asset\nBulk", default: "Asset", reqd: true },
		{ fieldtype: "Data", fieldname: "tag_prefix", label: __("Tag prefix"), depends_on: "eval:doc.tracking=='Asset'" },
		{ fieldtype: "Check", fieldname: "is_group", label: __("Group node") },
	],
};
