# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate

from vertex_inventory.money import UGX, month_start


class InventoryExchangeRate(Document):
	def autoname(self):
		# one rate per currency per month: the name makes it unique
		self.month = month_start(self.month)
		self.name = f"{self.currency}-{getdate(self.month).strftime('%Y-%m')}"

	def validate(self):
		self.month = month_start(self.month)
		if self.currency == UGX:
			frappe.throw(_("UGX is the reporting currency; it needs no rate."))
		if flt(self.rate_to_ugx) <= 0:
			frappe.throw(_("The rate must be more than 0."))
		if frappe.db.exists("Inventory Exchange Rate",
				{"currency": self.currency, "month": self.month, "name": ["!=", self.name or ""]}):
			frappe.throw(_("There is already a {0} rate for that month.").format(self.currency), frappe.DuplicateEntryError)
