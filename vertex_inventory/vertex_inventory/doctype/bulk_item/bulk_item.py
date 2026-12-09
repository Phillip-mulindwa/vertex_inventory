# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from vertex_inventory.custody import guard_rows


class BulkItem(Document):
	def validate(self):
		self.item_name = (self.item_name or "").strip()
		self.unit = (self.unit or "").strip() or "pcs"
		if frappe.db.get_value("Inventory Category", self.category, "tracking") != "Bulk":
			frappe.throw(_("{0} is an Asset category. Choose a Bulk category.").format(self.category))
		guard_rows(self, "stock", ("location", "qty"))
