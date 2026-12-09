# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class KitTemplate(Document):
	def validate(self):
		for row in self.lines:
			if (row.qty or 0) < 1:
				frappe.throw(_("Row {0}: quantity must be at least 1.").format(row.idx))
