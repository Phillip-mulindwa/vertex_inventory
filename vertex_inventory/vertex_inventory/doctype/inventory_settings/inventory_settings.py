# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class InventorySettings(Document):
	def validate(self):
		if (self.purchase_approval_threshold or 0) < 0:
			frappe.throw(_("The purchase approval threshold cannot be negative."))
		if (self.inactive_line_warning_days or 0) < 0:
			frappe.throw(_("Inactive line warning days cannot be negative."))


def default_currency() -> str | None:
	return frappe.db.get_single_value("Inventory Settings", "default_currency") or "UGX"
