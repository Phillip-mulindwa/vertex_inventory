# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Phone Line / purchase unit network became a Link to Mobile Network. Seed the networks, then map
the old Select values that are not networks: "UK" -> EE (the UK default), "Other" -> empty. Each
changed line gets a comment saying what it was. Safe to run twice: mapped values are networks."""

import frappe

from vertex_inventory.install import make_networks, settle_settings

UK_DEFAULT = "EE"
MAP = {"UK": UK_DEFAULT, "Other": None}


def execute():
	make_networks()
	settle_settings()  # default_country_code
	for old, new in MAP.items():
		for name in frappe.get_all("Phone Line", filters={"network": old}, pluck="name"):
			frappe.db.set_value("Phone Line", name, "network", new, update_modified=False)
			frappe.get_doc({"doctype": "Comment", "comment_type": "Info", "reference_doctype": "Phone Line",
				"reference_name": name, "content": f"Network was \"{old}\"; set to {new or 'empty'} when networks became "
				"Mobile Network records. Correct it if needed."}).insert(ignore_permissions=True)
		frappe.db.sql("update `tabEquipment Purchase Unit` set network = %s where network = %s", (new, old))
