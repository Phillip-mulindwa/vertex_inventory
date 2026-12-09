# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from vertex_inventory.custody import MESSAGE, MovementOnlyError, in_movement


class BulkItemStock(Document):
	def validate(self):
		# a stock row saved on its own (REST PUT on the row) skips Bulk Item's own check
		if not in_movement():
			frappe.throw(_(MESSAGE), MovementOnlyError, title=_("Read only: Stock"))
